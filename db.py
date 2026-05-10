import os
import json
from btree import BTree
from wal import WAL
from parser import parse
from constraints import check_constraints, describe_schema

DATA_DIR = "data"


class Database:
    def __init__(self):
        os.makedirs(DATA_DIR, exist_ok=True)
        self.wal = WAL(os.path.join(DATA_DIR, "wal.log"))
        self.tables = {}
        self.schemas = {}
        self.txn_id = None
        self.txn_buffer = []
        self._load_schemas()
        self._recover()

    def _load_schemas(self):
        schema_file = os.path.join(DATA_DIR, "schemas.json")
        if os.path.exists(schema_file):
            with open(schema_file) as f:
                self.schemas = json.load(f)
            for table in self.schemas:
                self._open_table(table)

    def _save_schemas(self):
        with open(os.path.join(DATA_DIR, "schemas.json"), "w") as f:
            json.dump(self.schemas, f)

    def _open_table(self, table):
        if table not in self.tables:
            path = os.path.join(DATA_DIR, f"{table}.btree")
            self.tables[table] = BTree(path)

    def _recover(self):
        committed = self.wal.get_committed()
        if committed:
            print(f"[Recovery] Replaying {len(committed)} committed WAL entries...")
            for entry in committed:
                self._apply_entry(entry)
            self.wal.clear()
            print("[Recovery] Done.")

    def _apply_entry(self, entry):
        table = entry["table"]
        if table and table not in self.tables:
            self._open_table(table)
        if entry["op"] == "INSERT":
            self.tables[table].insert(entry["key"], entry["value"])
        elif entry["op"] == "DELETE":
            self.tables[table].delete(entry["key"])

    def execute(self, sql):
        try:
            ast = parse(sql)
        except SyntaxError as e:
            return f"Syntax error: {e}"
        t = ast["type"]
        if t == "BEGIN":    return self._begin()
        if t == "COMMIT":   return self._commit()
        if t == "ROLLBACK": return self._rollback()
        if t == "CREATE":   return self._create(ast)
        if t == "DROP":     return self._drop(ast)
        if t == "INSERT":   return self._insert(ast)
        if t == "SELECT":   return self._select(ast)
        if t == "UPDATE":   return self._update(ast)
        if t == "DELETE":   return self._delete(ast)
        return f"Unknown command: {t}"

    # ── Transactions ──────────────────────────────────────────────────────────

    def _begin(self):
        if self.txn_id is not None:
            return "Error: transaction already active"
        import time
        self.txn_id = int(time.time() * 1000)
        self.txn_buffer = []
        return "Transaction started."

    def _commit(self):
        if self.txn_id is None:
            return "Error: no active transaction"
        for entry in self.txn_buffer:
            self.wal.log(self.txn_id, entry["op"], entry["table"], entry["key"], entry["value"])
        self.wal.log(self.txn_id, "COMMIT", None, None)
        for entry in self.txn_buffer:
            self._apply_entry(entry)
        self.txn_id = None
        self.txn_buffer = []
        return "Transaction committed."

    def _rollback(self):
        if self.txn_id is None:
            return "Error: no active transaction"
        self.wal.log(self.txn_id, "ROLLBACK", None, None)
        self.txn_id = None
        self.txn_buffer = []
        return "Transaction rolled back."

    def _stage(self, op, table, key, value=None):
        if self.txn_id is not None:
            self.txn_buffer.append({"op": op, "table": table, "key": key, "value": value})
        else:
            import time
            tid = int(time.time() * 1000)
            self.wal.log(tid, op, table, key, value)
            self.wal.log(tid, "COMMIT", None, None)
            self._apply_entry({"op": op, "table": table, "key": key, "value": value})

    # ── DDL ───────────────────────────────────────────────────────────────────

    def _create(self, ast):
        table = ast["table"]
        if table in self.schemas:
            return f"Error: table '{table}' already exists"

        # Validate: exactly one PRIMARY KEY
        schema = ast["columns"]
        pk_cols = [c for c, d in schema.items() if "PRIMARY KEY" in d.get("constraints", [])]
        if len(pk_cols) > 1:
            return f"Error: only one PRIMARY KEY allowed, got: {', '.join(pk_cols)}"

        self.schemas[table] = schema
        self._save_schemas()
        self._open_table(table)

        lines = []
        for col, col_def in schema.items():
            c = f"{col} {col_def['type']}"
            if col_def.get("constraints"):
                c += " " + " ".join(col_def["constraints"])
            lines.append(c)
        return f"Table '{table}' created.\nColumns: {', '.join(lines)}"

    def _drop(self, ast):
        table = ast["table"]
        if table not in self.schemas:
            return f"Error: table '{table}' does not exist"
        del self.schemas[table]
        self._save_schemas()
        path = os.path.join(DATA_DIR, f"{table}.btree")
        if os.path.exists(path):
            os.remove(path)
        if table in self.tables:
            del self.tables[table]
        return f"Table '{table}' dropped."

    # ── DML ───────────────────────────────────────────────────────────────────

    def _insert(self, ast):
        table = ast["table"]
        if table not in self.tables:
            return f"Error: table '{table}' does not exist"

        schema = self.schemas[table]
        row = dict(zip(ast["columns"], ast["values"]))

        # Check for unknown columns
        for col in row:
            if col not in schema:
                return f"Error: unknown column '{col}' in table '{table}'"

        # Run constraint checks
        existing = self.tables[table].scan_all()
        cast_row, err = check_constraints(table, row, schema, existing)
        if err:
            return err

        # Use PRIMARY KEY col as BTree key, fallback to first col
        key_col = self._primary_key(schema)
        if key_col not in cast_row or cast_row[key_col] is None:
            return f"Error: missing key column '{key_col}'"

        self._stage("INSERT", table, str(cast_row[key_col]), cast_row)
        return "1 row inserted."

    def _select(self, ast):
        table = ast["table"]
        if table not in self.tables:
            return f"Error: table '{table}' does not exist"

        left_rows = [
            {f"{table}.{k}": v for k, v in row.items()}
            for _, row in self.tables[table].scan_all()
        ]

        if ast.get("join"):
            left_rows = self._do_join(left_rows, table, ast["join"])
            if isinstance(left_rows, str):
                return left_rows

        if ast["where"]:
            left_rows = [r for r in left_rows if self._match(r, ast["where"])]

        if ast["columns"] != ["*"]:
            projected = []
            for row in left_rows:
                new_row = {}
                for col in ast["columns"]:
                    if col in row:
                        new_row[col] = row[col]
                    else:
                        matches = {k: v for k, v in row.items() if k.endswith(f".{col}") or k == col}
                        new_row.update(matches)
                projected.append(new_row)
            left_rows = projected

        if not left_rows:
            return "0 rows."
        return self._format_table(left_rows)

    def _do_join(self, left_rows, left_table, join_ast):
        right_table = join_ast["table"]
        join_type   = join_ast["join_type"]
        if right_table not in self.tables:
            return f"Error: table '{right_table}' does not exist"
        right_rows = [
            {f"{right_table}.{k}": v for k, v in row.items()}
            for _, row in self.tables[right_table].scan_all()
        ]
        def resolve(col_ref, default_table):
            return col_ref if "." in col_ref else f"{default_table}.{col_ref}"
        left_key  = resolve(join_ast["left_col"],  left_table)
        right_key = resolve(join_ast["right_col"], right_table)
        right_index = {}
        for row in right_rows:
            k = str(row.get(right_key, ""))
            right_index.setdefault(k, []).append(row)
        result = []
        if join_type in ("INNER", "LEFT"):
            for lrow in left_rows:
                lval = str(lrow.get(left_key, ""))
                matches = right_index.get(lval, [])
                if matches:
                    for rrow in matches:
                        result.append({**lrow, **rrow})
                elif join_type == "LEFT":
                    nulls = {k: None for k in (right_rows[0] if right_rows else {})}
                    result.append({**lrow, **nulls})
        elif join_type == "RIGHT":
            left_index = {}
            for row in left_rows:
                k = str(row.get(left_key, ""))
                left_index.setdefault(k, []).append(row)
            for rrow in right_rows:
                rval = str(rrow.get(right_key, ""))
                matches = left_index.get(rval, [])
                if matches:
                    for lrow in matches:
                        result.append({**lrow, **rrow})
                else:
                    nulls = {k: None for k in (left_rows[0] if left_rows else {})}
                    result.append({**nulls, **rrow})
        return result

    def _update(self, ast):
        table = ast["table"]
        if table not in self.tables:
            return f"Error: table '{table}' does not exist"
        schema = self.schemas[table]
        key_col = self._primary_key(schema)

        # Check for unknown columns in SET
        for col in ast["assignments"]:
            if col not in schema:
                return f"Error: unknown column '{col}' in table '{table}'"

        count = 0
        for key, row in self.tables[table].scan_all():
            qualified = {f"{table}.{k}": v for k, v in row.items()}
            if ast["where"] is None or self._match(qualified, ast["where"]):
                updated_raw = {**row, **ast["assignments"]}
                existing = self.tables[table].scan_all()
                cast_row, err = check_constraints(table, updated_raw, schema, existing, update_key=key)
                if err:
                    return err
                self._stage("INSERT", table, str(cast_row[key_col]), cast_row)
                count += 1
        return f"{count} row(s) updated."

    def _delete(self, ast):
        table = ast["table"]
        if table not in self.tables:
            return f"Error: table '{table}' does not exist"
        count = 0
        for key, row in self.tables[table].scan_all():
            qualified = {f"{table}.{k}": v for k, v in row.items()}
            if ast["where"] is None or self._match(qualified, ast["where"]):
                self._stage("DELETE", table, key)
                count += 1
        return f"{count} row(s) deleted."

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _primary_key(self, schema):
        """Return the PRIMARY KEY column, or the first column as fallback."""
        for col, col_def in schema.items():
            if "PRIMARY KEY" in col_def.get("constraints", []):
                return col
        return list(schema.keys())[0]

    def _match(self, row, condition):
        left_key = condition["left"]
        if left_key in row:
            left = row[left_key]
        else:
            candidates = [v for k, v in row.items() if k == left_key or k.endswith(f".{left_key}")]
            left = candidates[0] if candidates else None
        right = condition["right"]
        op = condition["op"]
        # Try numeric comparison
        try:
            l, r = float(str(left)), float(str(right))
        except (ValueError, TypeError):
            l, r = str(left) if left is not None else "", str(right)
        if op == "=":  return l == r
        if op == "!=": return l != r
        if op == ">":  return l > r
        if op == "<":  return l < r
        if op == ">=": return l >= r
        if op == "<=": return l <= r
        return False

    def _format_table(self, rows):
        if not rows:
            return "0 rows."
        cols = list(rows[0].keys())
        widths = {c: max(len(str(c)), max(len(str(r.get(c, "") or "")) for r in rows)) for c in cols}
        sep    = "+" + "+".join("-" * (widths[c] + 2) for c in cols) + "+"
        header = "|" + "|".join(f" {c:<{widths[c]}} " for c in cols) + "|"
        lines  = [sep, header, sep]
        for row in rows:
            line = "|" + "|".join(f" {str(row.get(c,'') or ''):<{widths[c]}} " for c in cols) + "|"
            lines.append(line)
        lines.append(sep)
        lines.append(f"{len(rows)} row(s).")
        return "\n".join(lines)
