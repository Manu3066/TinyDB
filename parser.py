import re

KEYWORDS = {"SELECT", "FROM", "WHERE", "INSERT", "INTO", "VALUES",
            "UPDATE", "SET", "DELETE", "CREATE", "DROP", "TABLE", "BEGIN",
            "COMMIT", "ROLLBACK", "AND", "OR", "NOT", "NULL",
            "INTEGER", "TEXT", "REAL", "JOIN", "INNER", "LEFT",
            "RIGHT", "ON", "PRIMARY", "KEY", "UNIQUE"}

TOKEN_PATTERNS = [
    ("NUMBER",   r"\d+(\.\d+)?"),
    ("STRING",   r"'[^']*'"),
    ("DOT",      r"\."),
    ("OP",       r"[<>!=]=?|[(),*;]"),
    ("IDENT",    r"[A-Za-z_][A-Za-z0-9_]*"),
    ("SKIP",     r"[ \t\r\n]+"),
]

MASTER_RE = re.compile("|".join(f"(?P<{name}>{pat})" for name, pat in TOKEN_PATTERNS))


def tokenize(sql):
    tokens = []
    for m in MASTER_RE.finditer(sql):
        kind = m.lastgroup
        value = m.group()
        if kind == "SKIP":
            continue
        if kind == "IDENT" and value.upper() in KEYWORDS:
            tokens.append(("KEYWORD", value.upper()))
        elif kind == "STRING":
            tokens.append(("STRING", value[1:-1]))
        elif kind == "NUMBER":
            tokens.append(("NUMBER", float(value) if "." in value else int(value)))
        else:
            tokens.append((kind, value))
    return tokens


class Parser:
    def __init__(self, sql):
        self.tokens = tokenize(sql)
        self.pos = 0

    def peek(self):
        if self.pos < len(self.tokens):
            return self.tokens[self.pos]
        return None

    def consume(self, expected=None):
        tok = self.tokens[self.pos]
        if expected and tok[1].upper() != expected.upper():
            raise SyntaxError(f"Expected '{expected}', got '{tok[1]}'")
        self.pos += 1
        return tok

    def parse(self):
        tok = self.peek()
        if tok is None:
            raise SyntaxError("Empty query")
        kw = tok[1].upper()
        if kw == "SELECT":   return self.parse_select()
        elif kw == "INSERT": return self.parse_insert()
        elif kw == "UPDATE": return self.parse_update()
        elif kw == "DELETE": return self.parse_delete()
        elif kw == "CREATE": return self.parse_create()
        elif kw == "DROP":   return self.parse_drop()
        elif kw == "BEGIN":
            self.consume(); return {"type": "BEGIN"}
        elif kw == "COMMIT":
            self.consume(); return {"type": "COMMIT"}
        elif kw == "ROLLBACK":
            self.consume(); return {"type": "ROLLBACK"}
        else:
            raise SyntaxError(f"Unknown statement: {tok[1]}")

    def parse_col_ref(self):
        name = self.consume()[1]
        if self.peek() and self.peek()[0] == "DOT":
            self.consume()
            col = self.consume()[1]
            return f"{name}.{col}"
        return name

    def parse_select(self):
        self.consume("SELECT")
        columns = self.parse_columns()
        self.consume("FROM")
        table = self.consume()[1]
        join = None
        where = None
        if self.peek() and self.peek()[1].upper() in ("JOIN", "INNER", "LEFT", "RIGHT"):
            join = self.parse_join()
        if self.peek() and self.peek()[1].upper() == "WHERE":
            self.consume("WHERE")
            where = self.parse_condition()
        return {"type": "SELECT", "table": table, "columns": columns, "where": where, "join": join}

    def parse_join(self):
        join_type = "INNER"
        if self.peek()[1].upper() in ("INNER", "LEFT", "RIGHT"):
            join_type = self.consume()[1].upper()
        self.consume("JOIN")
        other_table = self.consume()[1]
        self.consume("ON")
        left_col  = self.parse_col_ref()
        self.consume("=")
        right_col = self.parse_col_ref()
        return {"join_type": join_type, "table": other_table,
                "left_col": left_col, "right_col": right_col}

    def parse_columns(self):
        if self.peek() and self.peek()[1] == "*":
            self.consume(); return ["*"]
        cols = [self.parse_col_ref()]
        while self.peek() and self.peek()[1] == ",":
            self.consume()
            cols.append(self.parse_col_ref())
        return cols

    def parse_create(self):
        self.consume("CREATE"); self.consume("TABLE")
        table = self.consume()[1]
        self.consume("(")
        cols = {}
        self._parse_col_def(cols)
        while self.peek() and self.peek()[1] == ",":
            self.consume()
            self._parse_col_def(cols)
        self.consume(")")
        return {"type": "CREATE", "table": table, "columns": cols}

    def _parse_col_def(self, cols):
        """Parse: col_name TYPE [PRIMARY KEY] [NOT NULL] [UNIQUE]"""
        name  = self.consume()[1]
        dtype = self.consume()[1].upper()   # INTEGER | TEXT | REAL
        constraints = []
        while self.peek() and self.peek()[1].upper() in ("PRIMARY", "NOT", "UNIQUE"):
            kw = self.peek()[1].upper()
            if kw == "PRIMARY":
                self.consume(); self.consume("KEY")
                constraints.append("PRIMARY KEY")
            elif kw == "NOT":
                self.consume(); self.consume("NULL")
                constraints.append("NOT NULL")
            elif kw == "UNIQUE":
                self.consume()
                constraints.append("UNIQUE")
        cols[name] = {"type": dtype, "constraints": constraints}

    def parse_drop(self):
        self.consume("DROP"); self.consume("TABLE")
        table = self.consume()[1]
        return {"type": "DROP", "table": table}

    def parse_insert(self):
        self.consume("INSERT"); self.consume("INTO")
        table = self.consume()[1]
        self.consume("(")
        cols = [self.consume()[1]]
        while self.peek() and self.peek()[1] == ",":
            self.consume(); cols.append(self.consume()[1])
        self.consume(")")
        self.consume("VALUES"); self.consume("(")
        vals = [self.consume()[1]]
        while self.peek() and self.peek()[1] == ",":
            self.consume(); vals.append(self.consume()[1])
        self.consume(")")
        return {"type": "INSERT", "table": table, "columns": cols, "values": vals}

    def parse_update(self):
        self.consume("UPDATE")
        table = self.consume()[1]
        self.consume("SET")
        assignments = {}
        col = self.consume()[1]; self.consume("="); val = self.consume()[1]
        assignments[col] = val
        while self.peek() and self.peek()[1] == ",":
            self.consume()
            col = self.consume()[1]; self.consume("="); val = self.consume()[1]
            assignments[col] = val
        where = None
        if self.peek() and self.peek()[1].upper() == "WHERE":
            self.consume("WHERE"); where = self.parse_condition()
        return {"type": "UPDATE", "table": table, "assignments": assignments, "where": where}

    def parse_delete(self):
        self.consume("DELETE"); self.consume("FROM")
        table = self.consume()[1]
        where = None
        if self.peek() and self.peek()[1].upper() == "WHERE":
            self.consume("WHERE"); where = self.parse_condition()
        return {"type": "DELETE", "table": table, "where": where}

    def parse_condition(self):
        left = self.parse_col_ref()
        op   = self.consume()[1]
        right = self.consume()[1]
        return {"left": left, "op": op, "right": right}


def parse(sql):
    return Parser(sql.strip().rstrip(";")).parse()
