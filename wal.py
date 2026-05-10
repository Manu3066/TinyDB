import json
import os
import time


class WAL:
    """
    Write-Ahead Log — every change is written here FIRST.
    If the process crashes mid-write, we replay the log on startup.
    """

    def __init__(self, filepath):
        self.filepath = filepath
        self.entries = []
        if os.path.exists(filepath):
            self._load()

    def _load(self):
        with open(self.filepath, "r") as f:
            for line in f:
                line = line.strip()
                if line:
                    self.entries.append(json.loads(line))

    def log(self, txn_id, operation, table, key, value=None):
        entry = {
            "txn_id": txn_id,
            "op": operation,       # INSERT, UPDATE, DELETE, COMMIT, ROLLBACK
            "table": table,
            "key": key,
            "value": value,
            "ts": time.time(),
        }
        self.entries.append(entry)
        with open(self.filepath, "a") as f:
            f.write(json.dumps(entry) + "\n")

    def get_uncommitted(self):
        """Return all entries from transactions that were never committed."""
        committed = set()
        rolled_back = set()
        for e in self.entries:
            if e["op"] == "COMMIT":
                committed.add(e["txn_id"])
            elif e["op"] == "ROLLBACK":
                rolled_back.add(e["txn_id"])

        uncommitted = []
        for e in self.entries:
            txn = e["txn_id"]
            if e["op"] not in ("COMMIT", "ROLLBACK"):
                if txn not in committed and txn not in rolled_back:
                    uncommitted.append(e)
        return uncommitted

    def get_committed(self):
        """Return all entries from committed transactions (for replay)."""
        committed_txns = set()
        for e in self.entries:
            if e["op"] == "COMMIT":
                committed_txns.add(e["txn_id"])

        result = []
        for e in self.entries:
            if e["txn_id"] in committed_txns and e["op"] not in ("COMMIT", "ROLLBACK"):
                result.append(e)
        return result

    def clear(self):
        """Truncate the log after a checkpoint."""
        self.entries = []
        if os.path.exists(self.filepath):
            os.remove(self.filepath)
