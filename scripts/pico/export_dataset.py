#!/usr/bin/env python3
"""
Dataset Export Script

Exports the critical MongoDB collections (metadata + text) to compressed JSON files.
This allows you to share the "core" dataset easily on GitHub (~20-50MB),
while the heavy data (repos/artifacts) can be re-downloaded by your partner.
"""
import sys
import json
import gzip
from pathlib import Path
from datetime import datetime
from bson import json_util

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from src.database.connection import get_database

EXPORT_DIR = Path("data/exports")
EXPORT_DIR.mkdir(parents=True, exist_ok=True)

def export_collection(name: str):
    db = get_database()
    cursor = db[name].find({})
    count = db[name].count_documents({})
    
    filename = EXPORT_DIR / f"{name}.json.gz"
    print(f"[*] Exporting {name} ({count} docs) to {filename}...")
    
    with gzip.open(filename, 'wt', encoding='utf-8') as f:
        # Stream docs to JSON array
        f.write('[\n')
        first = True
        for doc in cursor:
            if not first:
                f.write(',\n')
            f.write(json_util.dumps(doc))
            first = False
        f.write('\n]')
        
    size = filename.stat().st_size / 1024 / 1024
    print(f"  [+] Saved {size:.2f} MB")

def main():
    print("=== PICOCTF DATASET EXPORT ===")
    
    # 1. Export Challenges (Metadata)
    export_collection("pico_challenges")
    
    # 2. Export Writeups (Text & Validation)
    export_collection("pico_writeups")
    
    # 3. Export Repo Metadata (Optional but useful)
    export_collection("pico_github_repos")
    
    print("\n=== EXPORT COMPLETE ===")
    print(f"Directory: {EXPORT_DIR.absolute()}")
    print("You can commit these .json.gz files to Git.")

if __name__ == "__main__":
    main()
