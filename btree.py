import os
import json
import struct

PAGE_SIZE = 4096
ORDER = 50  # max keys per node


class BTreeNode:
    def __init__(self, is_leaf=True):
        self.is_leaf = is_leaf
        self.keys = []
        self.values = []      # only used in leaf nodes
        self.children = []    # only used in internal nodes

    def to_dict(self):
        return {
            "is_leaf": self.is_leaf,
            "keys": self.keys,
            "values": self.values,
            "children": self.children,
        }

    @staticmethod
    def from_dict(d):
        node = BTreeNode(is_leaf=d["is_leaf"])
        node.keys = d["keys"]
        node.values = d["values"]
        node.children = d["children"]
        return node


class BTree:
    def __init__(self, filepath):
        self.filepath = filepath
        self.root = BTreeNode(is_leaf=True)
        if os.path.exists(filepath):
            self._load()

    def _load(self):
        with open(self.filepath, "r") as f:
            data = json.load(f)
        self.root = self._load_node(data)

    def _load_node(self, d):
        node = BTreeNode.from_dict(d)
        node.children = [self._load_node(c) for c in node.children]
        return node

    def _save(self):
        def node_to_dict(node):
            return {
                "is_leaf": node.is_leaf,
                "keys": node.keys,
                "values": node.values,
                "children": [node_to_dict(c) for c in node.children],
            }
        with open(self.filepath, "w") as f:
            json.dump(node_to_dict(self.root), f)

    def search(self, key):
        return self._search(self.root, key)

    def _search(self, node, key):
        i = 0
        while i < len(node.keys) and key > node.keys[i]:
            i += 1
        if node.is_leaf:
            if i < len(node.keys) and node.keys[i] == key:
                return node.values[i]
            return None
        if i < len(node.keys) and node.keys[i] == key:
            return self._search(node.children[i + 1], key)
        return self._search(node.children[i], key)

    def insert(self, key, value):
        result = self._insert(self.root, key, value)
        if result:
            mid_key, mid_val, new_node = result
            new_root = BTreeNode(is_leaf=False)
            new_root.keys = [mid_key]
            new_root.values = [mid_val]
            new_root.children = [self.root, new_node]
            self.root = new_root
        self._save()

    def _insert(self, node, key, value):
        if node.is_leaf:
            i = 0
            while i < len(node.keys) and key > node.keys[i]:
                i += 1
            if i < len(node.keys) and node.keys[i] == key:
                node.values[i] = value  # update existing
                return None
            node.keys.insert(i, key)
            node.values.insert(i, value)
            if len(node.keys) > ORDER:
                return self._split_leaf(node)
            return None
        else:
            i = 0
            while i < len(node.keys) and key > node.keys[i]:
                i += 1
            result = self._insert(node.children[i], key, value)
            if result:
                mid_key, mid_val, new_node = result
                node.keys.insert(i, mid_key)
                node.values.insert(i, mid_val)
                node.children.insert(i + 1, new_node)
                if len(node.keys) > ORDER:
                    return self._split_internal(node)
            return None

    def _split_leaf(self, node):
        mid = len(node.keys) // 2
        new_node = BTreeNode(is_leaf=True)
        new_node.keys = node.keys[mid:]
        new_node.values = node.values[mid:]
        node.keys = node.keys[:mid]
        node.values = node.values[:mid]
        return new_node.keys[0], new_node.values[0], new_node

    def _split_internal(self, node):
        mid = len(node.keys) // 2
        mid_key = node.keys[mid]
        mid_val = node.values[mid]
        new_node = BTreeNode(is_leaf=False)
        new_node.keys = node.keys[mid + 1:]
        new_node.values = node.values[mid + 1:]
        new_node.children = node.children[mid + 1:]
        node.keys = node.keys[:mid]
        node.values = node.values[:mid]
        node.children = node.children[:mid + 1]
        return mid_key, mid_val, new_node

    def delete(self, key):
        deleted = self._delete(self.root, key)
        self._save()
        return deleted

    def _delete(self, node, key):
        if node.is_leaf:
            if key in node.keys:
                i = node.keys.index(key)
                node.keys.pop(i)
                node.values.pop(i)
                return True
            return False
        i = 0
        while i < len(node.keys) and key > node.keys[i]:
            i += 1
        return self._delete(node.children[i], key)

    def scan_all(self):
        results = []
        self._scan(self.root, results)
        return results

    def _scan(self, node, results):
        if node.is_leaf:
            for k, v in zip(node.keys, node.values):
                results.append((k, v))
        else:
            for child in node.children:
                self._scan(child, results)
