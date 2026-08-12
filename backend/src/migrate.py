import sqlite3
import os

db_path = "gtis.db"
if not os.path.exists(db_path):
    # Try parent directory or standard location if executed from elsewhere
    db_path = os.path.join(os.path.dirname(__file__), "..", "gtis.db")

print(f"Connecting to database at {db_path}...")
conn = sqlite3.connect(db_path)
cursor = conn.cursor()

try:
    cursor.execute("ALTER TABLE tender_analysis ADD COLUMN manual_notes TEXT;")
    print("Added column manual_notes successfully.")
except sqlite3.OperationalError as e:
    if "duplicate column name" in str(e) or "already exists" in str(e):
        print("Column manual_notes already exists.")
    else:
        print("Error adding manual_notes:", e)

try:
    cursor.execute("ALTER TABLE tender_analysis ADD COLUMN user_score REAL;")
    print("Added column user_score successfully.")
except sqlite3.OperationalError as e:
    if "duplicate column name" in str(e) or "already exists" in str(e):
        print("Column user_score already exists.")
    else:
        print("Error adding user_score:", e)

conn.commit()
conn.close()
print("Migration completed.")
