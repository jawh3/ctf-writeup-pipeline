#!/usr/bin/env python3
"""
Professional data cleaning pipeline.
Flags low-quality data without deletion (reversible).
"""
import sys
import os
sys.path.append(os.getcwd())

from src.database.connection import get_database, get_collection
import hashlib
from collections import defaultdict

def clean_data(dry_run=True):
    db = get_database()
    col = get_collection(db)  # Uses config default: raw_writeups
    
    print("=" * 70)
    print(f"DATA CLEANING PIPELINE {'(DRY RUN)' if dry_run else '(LIVE)'}")
    print("=" * 70)
    
    total = col.count_documents({})
    if total == 0:
        print("No documents in collection!")
        return
    
    # === STUB DETECTION ===
    print("\n1️⃣  Flagging stubs (<200 chars)...")
    
    stub_query = {
        "markdown_content": {"$exists": True},
        "$expr": {"$lt": [{"$strLenCP": "$markdown_content"}, 200]}
    }
    
    stub_count = col.count_documents(stub_query)
    
    if not dry_run:
        col.update_many(stub_query, {"$set": {"quality_flag": "stub"}})
    
    print(f"   → {stub_count} documents flagged as stubs")
    
    # === DUPLICATE DETECTION ===
    print("\n2️⃣  Detecting duplicates...")
    
    docs = col.find({"markdown_content": {"$exists": True, "$ne": ""}})
    content_hashes = defaultdict(list)
    
    for doc in docs:
        content = doc.get('markdown_content', '')
        h = hashlib.sha256(content.encode()).hexdigest()
        content_hashes[h].append(doc['_id'])
    
    duplicate_count = 0
    for h, doc_ids in content_hashes.items():
        if len(doc_ids) > 1:
            # Keep first, mark rest
            for dup_id in doc_ids[1:]:
                if not dry_run:
                    col.update_one(
                        {'_id': dup_id},
                        {'$set': {
                            'quality_flag': 'duplicate',
                            'duplicate_of': doc_ids[0]
                        }}
                    )
                duplicate_count += 1
    
    print(f"   → {duplicate_count} documents flagged as duplicates")
    
    # === SUMMARY ===
    print("\n" + "=" * 70)
    if dry_run:
        print("DRY RUN COMPLETE - No changes made")
        print("Run with: python3 scripts/maintenance/clean_data.py --apply")
    else:
        print("CLEANING COMPLETE")
        print(f"Total flagged: {stub_count + duplicate_count}")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description='Clean data quality issues')
    parser.add_argument('--apply', action='store_true', help='Actually apply changes (default is dry run)')
    args = parser.parse_args()
    
    clean_data(dry_run=not args.apply)
