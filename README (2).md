# TinyDB 🗄️

A relational database engine built from scratch in Python — no SQLite, no external database libraries. Just raw Python and a deep understanding of how databases actually work.

---

## What is this?

TinyDB is a fully functional relational database engine I built from the ground up. It includes every core component a real database has:

- **B-Tree storage** — data is stored on disk in a B-Tree structure, the same data structure used by PostgreSQL, MySQL, and SQLite
- **Write-Ahead Log (WAL)** — every write is logged before it hits the B-Tree, so the database survives crashes and power failures
- **ACID Transactions** — full BEGIN / COMMIT / ROLLBACK support
- **SQL Parser** — a hand-written tokenizer and parser that understands real SQL
- **JOINs** — INNER, LEFT, and RIGHT joins across multiple tables
- **Data Types** — INTEGER, TEXT, REAL with proper type enforcement
- **Constraints** — PRIMARY KEY, NOT NULL, UNIQUE enforced on every insert and update
- **Interactive REPL** — type SQL queries directly and see results

---

## Demo

```
$ python main.py
TinyDB Engine
Type SQL queries or EXIT to quit.

db> CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE)
Table 'users' created.

db> INSERT INTO users (id, name, email) VALUES (1, 'Alice', 'alice@example.com')
1 row inserted.

db> INSERT INTO users (id, name, email) VALUES (1, 'Bob', 'bob@example.com')
Error: PRIMARY KEY constraint failed — 'id' = '1' already exists

db> CREATE TABLE orders (order_id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, item TEXT NOT NULL)
Table 'orders' created.

db> INSERT INTO orders (order_id, user_id, item) VALUES (101, 1, 'Laptop')
1 row inserted.

db> SELECT * FROM users INNER JOIN orders ON users.id = orders.user_id
+----------+------------+-------------------+-----------------+----------------+-------------+
| users.id | users.name | users.email       | orders.order_id | orders.user_id | orders.item |
+----------+------------+-------------------+-----------------+----------------+-------------+
| 1        | Alice      | alice@example.com | 101             | 1              | Laptop      |
+----------+------------+-------------------+-----------------+----------------+-------------+
1 row(s).
```

---

## Crash Recovery Demo

This is the most impressive part. Kill the process mid-transaction — the database recovers perfectly.

```
db> BEGIN
Transaction started.

db> INSERT INTO users (id, name, email) VALUES (99, 'Ghost', 'ghost@x.com')
[close the terminal here without COMMIT]

$ python main.py
[Recovery] Replaying 0 committed WAL entries...

db> SELECT * FROM users
-- Ghost is NOT here. Uncommitted transaction was discarded. ✅
```

---

## Project Structure

```
minidb/
├── main.py          # REPL — interactive SQL shell
├── db.py            # Database engine — ties everything together
├── btree.py         # B-Tree implementation — disk-based storage
├── wal.py           # Write-Ahead Log — crash recovery
├── parser.py        # SQL tokenizer + parser — hand-written
├── constraints.py   # Type enforcement + constraint checking
├── test_all.py      # 35 automated tests
└── data/            # Where your database lives on disk
    ├── schemas.json  # Table schemas
    ├── wal.log       # Write-ahead log
    └── *.btree       # One B-Tree file per table
```

---

## How It Works

### B-Tree Storage (`btree.py`)
Every table is stored in its own B-Tree file on disk. The tree keeps keys sorted so lookups are O(log n). When a node fills up, it splits — this is the same algorithm used by real database engines. Data is persisted to disk as JSON pages after every write.

### Write-Ahead Log (`wal.py`)
Before any data hits the B-Tree, it's written to a log file first. On startup, TinyDB checks the log for committed transactions that never made it to the B-Tree (e.g. because the process crashed) and replays them. Uncommitted transactions are silently discarded. This gives you durability and atomicity for free.

### SQL Parser (`parser.py`)
A hand-written recursive descent parser. It tokenizes SQL strings into keywords, identifiers, operators, and literals — then builds an Abstract Syntax Tree (AST) representing the query. No regex magic, no libraries — just clean parsing logic.

### Constraint Engine (`constraints.py`)
Every INSERT and UPDATE runs through the constraint checker before touching the B-Tree. It enforces type casting (so `"hello"` can't go into an `INTEGER` column), NOT NULL, UNIQUE, and PRIMARY KEY uniqueness by scanning existing rows.

### Query Executor (`db.py`)
Takes the AST from the parser and executes it — scanning the B-Tree, applying WHERE filters, projecting columns, and executing JOINs using a hash-join algorithm.

---

## SQL Reference

### DDL
```sql
-- Create a table
CREATE TABLE users (
  id    INTEGER PRIMARY KEY,
  name  TEXT NOT NULL,
  score REAL,
  email TEXT UNIQUE
)

-- Delete a table
DROP TABLE users
```

### DML
```sql
-- Insert
INSERT INTO users (id, name, score, email) VALUES (1, 'Alice', 9.5, 'alice@x.com')

-- Select all
SELECT * FROM users

-- Select with filter
SELECT * FROM users WHERE score > 8.0

-- Select specific columns
SELECT name, email FROM users

-- Update
UPDATE users SET score = 10.0 WHERE id = 1

-- Delete
DELETE FROM users WHERE id = 1
```

### JOINs
```sql
-- Inner join (only matching rows)
SELECT * FROM users INNER JOIN orders ON users.id = orders.user_id

-- Left join (all users, even without orders)
SELECT * FROM users LEFT JOIN orders ON users.id = orders.user_id

-- Right join
SELECT * FROM orders RIGHT JOIN users ON orders.user_id = users.id

-- Join with filter
SELECT users.name, orders.item FROM users INNER JOIN orders ON users.id = orders.user_id WHERE users.id = 1
```

### Transactions
```sql
BEGIN
INSERT INTO users (id, name) VALUES (1, 'Alice')
INSERT INTO users (id, name) VALUES (2, 'Bob')
COMMIT

-- Or discard everything
BEGIN
INSERT INTO users (id, name) VALUES (99, 'Ghost')
ROLLBACK
```

---

## Running Tests

```bash
python test_all.py
```

```
=======================================================
  TinyDB Test Suite
=======================================================

── B-Tree Tests ──
  ✅ BTree: insert and search
  ✅ BTree: update existing key
  ✅ BTree: delete key
  ✅ BTree: 200 inserts and searches all correct
  ✅ BTree: data persists to disk and reloads correctly
  ...

── Crash Recovery Tests ──
  ✅ CRASH RECOVERY: uncommitted transaction correctly discarded on restart
  ✅ CRASH RECOVERY: committed WAL entry replayed into BTree on restart
  ✅ CRASH RECOVERY: multiple crashes — all committed data recovered

=======================================================
  Results: 35 passed, 0 failed
  🎉 ALL TESTS PASSED
=======================================================
```

---

## Getting Started

No dependencies. Just Python 3.7+.

```bash
git clone https://github.com/YOUR_USERNAME/tinydb
cd tinydb
python main.py
```

---

## Why I Built This

Most developers use databases every day but have no idea what happens when they type `INSERT`. I wanted to understand it at the deepest level — how data is physically stored on disk, how databases survive crashes, how SQL strings become actual operations on data.

Reading *Database Internals* by Alex Petrov was the inspiration. Building this was how I actually understood it.

---

## What's Next

- [ ] ORDER BY and LIMIT
- [ ] Aggregate functions (COUNT, SUM, AVG)
- [ ] Multi-column indexes
- [ ] Multiple JOINs in one query
- [ ] A proper wire protocol (like PostgreSQL's)

---

## License

MIT
