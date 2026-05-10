"""
Type enforcement and constraint checking for TinyDB.
Called on every INSERT and UPDATE before data hits the BTree.
"""


def cast_value(col_name, value, col_def):
    """
    Cast value to the correct Python type based on column definition.
    Raises TypeError if casting fails.
    """
    dtype = col_def["type"]

    if value is None or value == "NULL" or value == "":
        return None

    if dtype == "INTEGER":
        try:
            return int(float(value))
        except (ValueError, TypeError):
            raise TypeError(f"Column '{col_name}': expected INTEGER, got '{value}'")

    elif dtype == "REAL":
        try:
            return float(value)
        except (ValueError, TypeError):
            raise TypeError(f"Column '{col_name}': expected REAL, got '{value}'")

    elif dtype == "TEXT":
        return str(value)

    return value


def check_constraints(table_name, row, schema, existing_rows, update_key=None):
    """
    Check all constraints on a row before insert/update.

    Args:
        table_name:    name of the table (for error messages)
        row:           dict of {col: value} being inserted/updated
        schema:        dict of {col: {"type": ..., "constraints": [...]}}
        existing_rows: list of (key, row_dict) already in the table
        update_key:    if updating, the key of the row being replaced (exclude from UNIQUE check)

    Returns:
        (cast_row, None)  on success
        (None, error_str) on failure
    """
    cast_row = {}

    for col, col_def in schema.items():
        value = row.get(col)
        constraints = col_def.get("constraints", [])

        # ── NOT NULL ──────────────────────────────────────────────────────────
        if "NOT NULL" in constraints or "PRIMARY KEY" in constraints:
            if value is None or value == "" or value == "NULL":
                return None, f"Error: column '{col}' cannot be NULL"

        # ── Type casting ──────────────────────────────────────────────────────
        try:
            cast_row[col] = cast_value(col, value, col_def)
        except TypeError as e:
            return None, f"Error: {e}"

    # ── UNIQUE + PRIMARY KEY uniqueness ───────────────────────────────────────
    for col, col_def in schema.items():
        constraints = col_def.get("constraints", [])
        if "UNIQUE" in constraints or "PRIMARY KEY" in constraints:
            new_val = cast_row.get(col)
            for existing_key, existing_row in existing_rows:
                # Skip the row being updated
                if update_key and str(existing_key) == str(update_key):
                    continue
                if existing_row.get(col) == new_val:
                    kind = "PRIMARY KEY" if "PRIMARY KEY" in constraints else "UNIQUE"
                    return None, f"Error: {kind} constraint failed — '{col}' = '{new_val}' already exists"

    return cast_row, None


def describe_schema(schema):
    """Pretty-print a schema dict for DESCRIBE TABLE."""
    lines = []
    for col, col_def in schema.items():
        dtype = col_def["type"]
        constraints = " ".join(col_def.get("constraints", []))
        lines.append(f"  {col:<20} {dtype:<10} {constraints}")
    return "\n".join(lines)
