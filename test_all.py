"""
TinyDB Test Suite
Run with: python test_all.py
"""

import os
import sys
import json
import shutil
import unittest

# Make sure we can import our modules
sys.path.insert(0, os.path.dirname(__file__))

from btree import BTree
from wal import WAL
from parser import parse
from db import Database

TEST_DIR = "test_data"


def fresh_dir(path):
    if os.path.exists(path):
        shutil.rmtree(path)
    os.makedirs(path)


# ─────────────────────────────────────────────
# 1. B-TREE TESTS
# ─────────────────────────────────────────────

class TestBTree(unittest.TestCase):

    def setUp(self):
        fresh_dir(TEST_DIR)
        self.path = os.path.join(TEST_DIR, "test.btree")
        self.bt = BTree(self.path)

    def test_insert_and_search(self):
        self.bt.insert("1", {"name": "Alice"})
        result = self.bt.search("1")
        self.assertEqual(result["name"], "Alice")
        print("  ✅ BTree: insert and search")

    def test_search_missing_key(self):
        result = self.bt.search("999")
        self.assertIsNone(result)
        print("  ✅ BTree: search missing key returns None")

    def test_update_existing_key(self):
        self.bt.insert("1", {"name": "Alice"})
        self.bt.insert("1", {"name": "Alice Updated"})
        result = self.bt.search("1")
        self.assertEqual(result["name"], "Alice Updated")
        print("  ✅ BTree: update existing key")

    def test_delete(self):
        self.bt.insert("1", {"name": "Alice"})
        self.bt.delete("1")
        result = self.bt.search("1")
        self.assertIsNone(result)
        print("  ✅ BTree: delete key")

    def test_delete_nonexistent(self):
        result = self.bt.delete("999")
        self.assertFalse(result)
        print("  ✅ BTree: delete nonexistent key returns False")

    def test_many_inserts(self):
        for i in range(200):
            self.bt.insert(str(i), {"id": i, "val": f"item_{i}"})
        for i in range(200):
            r = self.bt.search(str(i))
            self.assertIsNotNone(r)
            self.assertEqual(r["id"], i)
        print("  ✅ BTree: 200 inserts and searches all correct")

    def test_scan_all(self):
        for i in range(5):
            self.bt.insert(str(i), {"id": i})
        rows = self.bt.scan_all()
        self.assertEqual(len(rows), 5)
        print("  ✅ BTree: scan_all returns all rows")

    def test_persists_to_disk(self):
        self.bt.insert("42", {"name": "Persistent"})
        # Create a new BTree pointing to same file — simulates restart
        bt2 = BTree(self.path)
        result = bt2.search("42")
        self.assertIsNotNone(result)
        self.assertEqual(result["name"], "Persistent")
        print("  ✅ BTree: data persists to disk and reloads correctly")


# ─────────────────────────────────────────────
# 2. WAL TESTS
# ─────────────────────────────────────────────

class TestWAL(unittest.TestCase):

    def setUp(self):
        fresh_dir(TEST_DIR)
        self.path = os.path.join(TEST_DIR, "test.wal")
        self.wal = WAL(self.path)

    def test_log_and_reload(self):
        self.wal.log(1, "INSERT", "users", "1", {"name": "Alice"})
        self.wal.log(1, "COMMIT", None, None)
        wal2 = WAL(self.path)
        committed = wal2.get_committed()
        self.assertEqual(len(committed), 1)
        self.assertEqual(committed[0]["key"], "1")
        print("  ✅ WAL: entries persist and reload correctly")

    def test_committed_vs_uncommitted(self):
        # txn 1: committed
        self.wal.log(1, "INSERT", "users", "1", {"name": "Alice"})
        self.wal.log(1, "COMMIT", None, None)
        # txn 2: NOT committed (simulates crash)
        self.wal.log(2, "INSERT", "users", "2", {"name": "Bob"})

        committed = self.wal.get_committed()
        uncommitted = self.wal.get_uncommitted()

        self.assertEqual(len(committed), 1)
        self.assertEqual(committed[0]["key"], "1")
        self.assertEqual(len(uncommitted), 1)
        self.assertEqual(uncommitted[0]["key"], "2")
        print("  ✅ WAL: correctly separates committed vs uncommitted transactions")

    def test_rollback_not_in_committed(self):
        self.wal.log(1, "INSERT", "users", "1", {"name": "Alice"})
        self.wal.log(1, "ROLLBACK", None, None)
        committed = self.wal.get_committed()
        self.assertEqual(len(committed), 0)
        print("  ✅ WAL: rolled-back transactions not in committed list")

    def test_clear(self):
        self.wal.log(1, "INSERT", "users", "1", {"name": "Alice"})
        self.wal.log(1, "COMMIT", None, None)
        self.wal.clear()
        self.assertFalse(os.path.exists(self.path))
        print("  ✅ WAL: clear removes log file")

    def test_multiple_transactions(self):
        for i in range(10):
            self.wal.log(i, "INSERT", "users", str(i), {"id": i})
            self.wal.log(i, "COMMIT", None, None)
        committed = self.wal.get_committed()
        self.assertEqual(len(committed), 10)
        print("  ✅ WAL: 10 separate transactions all committed correctly")


# ─────────────────────────────────────────────
# 3. PARSER TESTS
# ─────────────────────────────────────────────

class TestParser(unittest.TestCase):

    def test_select_star(self):
        ast = parse("SELECT * FROM users")
        self.assertEqual(ast["type"], "SELECT")
        self.assertEqual(ast["table"], "users")
        self.assertEqual(ast["columns"], ["*"])
        self.assertIsNone(ast["where"])
        print("  ✅ Parser: SELECT * FROM table")

    def test_select_columns(self):
        ast = parse("SELECT name, age FROM users")
        self.assertEqual(ast["columns"], ["name", "age"])
        print("  ✅ Parser: SELECT specific columns")

    def test_select_where(self):
        ast = parse("SELECT * FROM users WHERE id = 1")
        self.assertIsNotNone(ast["where"])
        self.assertEqual(ast["where"]["left"], "id")
        self.assertEqual(ast["where"]["op"], "=")
        self.assertEqual(ast["where"]["right"], 1)
        print("  ✅ Parser: SELECT with WHERE clause")

    def test_insert(self):
        ast = parse("INSERT INTO users (id, name) VALUES (1, 'Alice')")
        self.assertEqual(ast["type"], "INSERT")
        self.assertEqual(ast["table"], "users")
        self.assertEqual(ast["columns"], ["id", "name"])
        self.assertEqual(ast["values"], [1, "Alice"])
        print("  ✅ Parser: INSERT INTO")

    def test_update(self):
        ast = parse("UPDATE users SET name = 'Bob' WHERE id = 1")
        self.assertEqual(ast["type"], "UPDATE")
        self.assertEqual(ast["assignments"], {"name": "Bob"})
        print("  ✅ Parser: UPDATE SET WHERE")

    def test_delete(self):
        ast = parse("DELETE FROM users WHERE id = 1")
        self.assertEqual(ast["type"], "DELETE")
        self.assertEqual(ast["table"], "users")
        print("  ✅ Parser: DELETE FROM WHERE")

    def test_create_table(self):
        ast = parse("CREATE TABLE users (id INTEGER, name TEXT)")
        self.assertEqual(ast["type"], "CREATE")
        self.assertEqual(ast["table"], "users")
        self.assertIn("id", ast["columns"])
        self.assertIn("name", ast["columns"])
        print("  ✅ Parser: CREATE TABLE")

    def test_begin_commit_rollback(self):
        self.assertEqual(parse("BEGIN")["type"], "BEGIN")
        self.assertEqual(parse("COMMIT")["type"], "COMMIT")
        self.assertEqual(parse("ROLLBACK")["type"], "ROLLBACK")
        print("  ✅ Parser: BEGIN / COMMIT / ROLLBACK")

    def test_syntax_error(self):
        with self.assertRaises(SyntaxError):
            parse("BLAH blah blah")
        print("  ✅ Parser: bad SQL raises SyntaxError")

    def test_where_operators(self):
        for op in [">", "<", ">=", "<=", "!="]:
            ast = parse(f"SELECT * FROM t WHERE age {op} 25")
            self.assertEqual(ast["where"]["op"], op)
        print("  ✅ Parser: all WHERE operators (>, <, >=, <=, !=)")


# ─────────────────────────────────────────────
# 4. DATABASE INTEGRATION TESTS
# ─────────────────────────────────────────────

class TestDatabase(unittest.TestCase):

    def setUp(self):
        # Patch DATA_DIR to use test folder
        import db as db_module
        db_module.DATA_DIR = TEST_DIR
        fresh_dir(TEST_DIR)
        self.db = Database()

    def _exec(self, sql):
        return self.db.execute(sql)

    def test_create_and_insert(self):
        self._exec("CREATE TABLE users (id INTEGER, name TEXT, age INTEGER)")
        self._exec("INSERT INTO users (id, name, age) VALUES (1, 'Alice', 30)")
        result = self._exec("SELECT * FROM users")
        self.assertIn("Alice", result)
        print("  ✅ DB: CREATE TABLE + INSERT + SELECT")

    def test_select_where(self):
        self._exec("CREATE TABLE users (id INTEGER, name TEXT, age INTEGER)")
        self._exec("INSERT INTO users (id, name, age) VALUES (1, 'Alice', 30)")
        self._exec("INSERT INTO users (id, name, age) VALUES (2, 'Bob', 25)")
        result = self._exec("SELECT * FROM users WHERE id = 2")
        self.assertIn("Bob", result)
        self.assertNotIn("Alice", result)
        print("  ✅ DB: SELECT with WHERE filters correctly")

    def test_update(self):
        self._exec("CREATE TABLE users (id INTEGER, name TEXT, age INTEGER)")
        self._exec("INSERT INTO users (id, name, age) VALUES (1, 'Alice', 30)")
        self._exec("UPDATE users SET name = 'Alice Updated' WHERE id = 1")
        result = self._exec("SELECT * FROM users WHERE id = 1")
        self.assertIn("Alice Updated", result)
        print("  ✅ DB: UPDATE modifies row correctly")

    def test_delete(self):
        self._exec("CREATE TABLE users (id INTEGER, name TEXT, age INTEGER)")
        self._exec("INSERT INTO users (id, name, age) VALUES (1, 'Alice', 30)")
        self._exec("DELETE FROM users WHERE id = 1")
        result = self._exec("SELECT * FROM users")
        self.assertIn("0 rows", result)
        print("  ✅ DB: DELETE removes row correctly")

    def test_transaction_commit(self):
        self._exec("CREATE TABLE users (id INTEGER, name TEXT, age INTEGER)")
        self._exec("BEGIN")
        self._exec("INSERT INTO users (id, name, age) VALUES (1, 'Alice', 30)")
        self._exec("INSERT INTO users (id, name, age) VALUES (2, 'Bob', 25)")
        self._exec("COMMIT")
        result = self._exec("SELECT * FROM users")
        self.assertIn("Alice", result)
        self.assertIn("Bob", result)
        print("  ✅ DB: Transaction COMMIT persists all rows")

    def test_transaction_rollback(self):
        self._exec("CREATE TABLE users (id INTEGER, name TEXT, age INTEGER)")
        self._exec("INSERT INTO users (id, name, age) VALUES (1, 'Alice', 30)")
        self._exec("BEGIN")
        self._exec("INSERT INTO users (id, name, age) VALUES (2, 'Bob', 25)")
        self._exec("ROLLBACK")
        result = self._exec("SELECT * FROM users")
        self.assertIn("Alice", result)
        self.assertNotIn("Bob", result)
        print("  ✅ DB: Transaction ROLLBACK discards uncommitted rows")

    def test_duplicate_table_error(self):
        self._exec("CREATE TABLE users (id INTEGER, name TEXT)")
        result = self._exec("CREATE TABLE users (id INTEGER, name TEXT)")
        self.assertIn("Error", result)
        print("  ✅ DB: duplicate CREATE TABLE returns error")

    def test_insert_into_nonexistent_table(self):
        result = self._exec("INSERT INTO ghost (id, name) VALUES (1, 'Nobody')")
        self.assertIn("Error", result)
        print("  ✅ DB: INSERT into nonexistent table returns error")

    def test_select_specific_columns(self):
        self._exec("CREATE TABLE users (id INTEGER, name TEXT, age INTEGER)")
        self._exec("INSERT INTO users (id, name, age) VALUES (1, 'Alice', 30)")
        result = self._exec("SELECT name FROM users")
        self.assertIn("Alice", result)
        self.assertNotIn("30", result)
        print("  ✅ DB: SELECT specific columns excludes others")


# ─────────────────────────────────────────────
# 5. WAL CRASH RECOVERY TEST
# ─────────────────────────────────────────────

class TestCrashRecovery(unittest.TestCase):
    """
    This is the jaw-drop test.
    We simulate a crash by manually writing to the WAL without
    applying it to the BTree — then restart and prove recovery works.
    """

    def setUp(self):
        import db as db_module
        db_module.DATA_DIR = TEST_DIR
        fresh_dir(TEST_DIR)

    def test_crash_before_commit(self):
        """
        Simulate: process crashes BEFORE committing.
        On restart: those rows must NOT appear (uncommitted = lost).
        """
        import db as db_module
        db_module.DATA_DIR = TEST_DIR

        # Normal session: create table and insert one row properly
        db = Database()
        db.execute("CREATE TABLE users (id INTEGER, name TEXT)")
        db.execute("INSERT INTO users (id, name) VALUES (1, 'Alice')")

        # Simulate crash: write to WAL but never COMMIT
        wal = WAL(os.path.join(TEST_DIR, "wal.log"))
        wal.log(99999, "INSERT", "users", "2", {"id": 2, "name": "CrashedBob"})
        # ← no COMMIT logged — process "died" here

        # Restart database — recovery should ignore uncommitted txn 99999
        db2 = Database()
        result = db2.execute("SELECT * FROM users")
        self.assertIn("Alice", result)
        self.assertNotIn("CrashedBob", result)
        print("  ✅ CRASH RECOVERY: uncommitted transaction correctly discarded on restart")

    def test_crash_after_wal_before_btree(self):
        """
        Simulate: process commits to WAL but crashes before applying to BTree.
        On restart: those rows MUST appear (WAL replays them).
        """
        import db as db_module
        db_module.DATA_DIR = TEST_DIR

        # Create table normally
        db = Database()
        db.execute("CREATE TABLE users (id INTEGER, name TEXT)")
        db.execute("INSERT INTO users (id, name) VALUES (1, 'Alice')")

        # Simulate crash: write COMMIT to WAL but don't apply to BTree
        # (i.e., BTree on disk doesn't have Bob, but WAL says committed)
        wal = WAL(os.path.join(TEST_DIR, "wal.log"))
        wal.log(88888, "INSERT", "users", "2", {"id": 2, "name": "RecoveredBob"})
        wal.log(88888, "COMMIT", None, None)
        # ← WAL has COMMIT but BTree file was never updated

        # Restart — recovery replays WAL and Bob must appear
        db2 = Database()
        result = db2.execute("SELECT * FROM users")
        self.assertIn("Alice", result)
        self.assertIn("RecoveredBob", result)
        print("  ✅ CRASH RECOVERY: committed WAL entry replayed into BTree on restart")

    def test_multiple_crashes(self):
        """Crash twice in a row — system still recovers correctly."""
        import db as db_module
        db_module.DATA_DIR = TEST_DIR

        db = Database()
        db.execute("CREATE TABLE users (id INTEGER, name TEXT)")

        # Crash 1: committed to WAL, not applied
        wal = WAL(os.path.join(TEST_DIR, "wal.log"))
        wal.log(1, "INSERT", "users", "1", {"id": 1, "name": "First"})
        wal.log(1, "COMMIT", None, None)

        # Restart 1
        db2 = Database()

        # Crash 2: another committed entry not applied
        wal2 = WAL(os.path.join(TEST_DIR, "wal.log"))
        wal2.log(2, "INSERT", "users", "2", {"id": 2, "name": "Second"})
        wal2.log(2, "COMMIT", None, None)

        # Restart 2 — both must be there
        db3 = Database()
        result = db3.execute("SELECT * FROM users")
        self.assertIn("First", result)
        self.assertIn("Second", result)
        print("  ✅ CRASH RECOVERY: multiple crashes — all committed data recovered")


# ─────────────────────────────────────────────
# RUNNER
# ─────────────────────────────────────────────

if __name__ == "__main__":
    print("=" * 55)
    print("  TinyDB Test Suite")
    print("=" * 55)

    suites = [
        ("B-Tree", TestBTree),
        ("WAL", TestWAL),
        ("Parser", TestParser),
        ("Database", TestDatabase),
        ("Crash Recovery", TestCrashRecovery),
    ]

    total_pass = 0
    total_fail = 0

    for name, suite_class in suites:
        print(f"\n── {name} Tests ──")
        tests = unittest.TestLoader().loadTestsFromTestCase(suite_class)
        for test in tests:
            try:
                test.debug()
                total_pass += 1
            except Exception as e:
                print(f"  ❌ FAIL: {test._testMethodName} → {e}")
                total_fail += 1

    print("\n" + "=" * 55)
    print(f"  Results: {total_pass} passed, {total_fail} failed")
    if total_fail == 0:
        print("  🎉 ALL TESTS PASSED — your database engine works!")
    else:
        print("  ⚠️  Some tests failed — check the errors above.")
    print("=" * 55)

    # Cleanup
    if os.path.exists(TEST_DIR):
        shutil.rmtree(TEST_DIR)
