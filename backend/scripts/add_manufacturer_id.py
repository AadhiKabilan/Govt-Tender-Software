#!/usr/bin/env python
"""
Script to add manufacturer_id column to inventory table.
"""
import sys
sys.path.insert(0, r"C:\Aadhi Kabilan\Projects\Govt Tender Software\backend")

from sqlalchemy import text
from src.core.database import engine

def add_manufacturer_id_column():
    """Add manufacturer_id column to inventory table if it doesn't exist."""
    with engine.connect() as conn:
        # Check if column exists
        result = conn.execute(text("PRAGMA table_info(inventory)"))
        columns = [row[1] for row in result]

        if 'manufacturer_id' not in columns:
            print("Adding manufacturer_id column to inventory table...")
            conn.execute(text("ALTER TABLE inventory ADD COLUMN manufacturer_id INTEGER REFERENCES manufacturers(id) ON DELETE SET NULL"))
            conn.commit()
            print("Column added successfully!")
        else:
            print("Column manufacturer_id already exists.")

if __name__ == "__main__":
    add_manufacturer_id_column()