from db import Database

db = Database()

print("=" * 45)
print("  TinyDB — A database engine from scratch")
print("=" * 45)
print("  Type SQL or EXIT to quit.")
print("  Tip: try CREATE TABLE, INSERT, SELECT")
print("=" * 45 + "\n")

while True:
    try:
        sql = input("db> ").strip()
        if not sql:
            continue
        if sql.upper() in ("EXIT", "QUIT", "\\Q"):
            print("Bye.")
            break
        result = db.execute(sql)
        print(result)
        print()
    except KeyboardInterrupt:
        print("\nBye.")
        break
    except Exception as e:
        print(f"Error: {e}\n")
