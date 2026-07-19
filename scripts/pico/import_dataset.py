#!/usr/bin/env python3
"""
Dataset Import Script

Imports the compressed JSON export files back into MongoDB.
Run this first on a fresh machine to "hydrate" the database.

Usage:
    python3 scripts/pico/import_dataset.py
"""
import sys
import gzip
import json
from pathlib import Path
from bson import json_util

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from src.database.connection import get_database

EXPORT_DIR = Path("data/exports")

def import_collection(name: str):
    filename = EXPORT_DIR / f"{name}.json.gz"
    
    if not filename.exists():
        print(f"[!] File not found: {filename}")
        return

    print(f"[*] Importing {name} from {filename}...")
    
    try:
        with gzip.open(filename, 'rt', encoding='utf-8') as f:
            data = json_util.loads(f.read())
            
        if not data:
            print("  [!] No data found")
            return
            
        db = get_database()
        col = db[name]
        
        # Clear existing data? Or upsert?
        # Safe strategy: Upsert based on _id
        ops = []
        from pymongo import UpdateOne
        
        for doc in data:
            ops.append(
                UpdateOne({'_id': doc['_id']}, {'$set': doc}, upsert=True)
            )
            
        if ops:
            result = col.bulk_write(ops)
            print(f"  [+] Upserted {result.upserted_count}, Matched {result.matched_count}")
            
    except Exception as e:
        print(f"  [Error] Failed to import: {e}")

def main():
    print("=== PICOCTF DATASET IMPORT ===")
    
    # Check if exports exist
    if not EXPORT_DIR.exists():
        print(f"[!] Export directory not found: {EXPORT_DIR}")
        print("    Make sure you have pulled the data/exports/ directory from Git.")
        return

    import_collection("pico_challenges")
    import_collection("pico_writeups")
    import_collection("pico_github_repos")
    
    print("\n=== IMPORT COMPLETE ===")
    print("Next steps:")
    print("1. Run `python3 scripts/pico/clone_pico_repos.py` to get source code.")
    print("2. Run `python3 scripts/pico/download_pico_artifacts.py` to get binaries.")

if __name__ == "__main__":
    main()
