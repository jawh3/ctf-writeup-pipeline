#!/usr/bin/env python3
"""Check database schema and field completeness."""
import sys
import os
sys.path.append(os.getcwd())

from src.database.connection import get_database, get_collection

def main():
    db = get_database()
    col = get_collection(db)  # Uses config default: raw_writeups

    # Get a sample document to see what fields exist
    sample = col.find_one()

    if not sample:
        print("No documents found in collection!")
        return

    print("="*60)
    print("Database Schema Check")
    print("="*60)
    print("\nSample document fields:")
    for key in sorted(sample.keys()):
        value = sample[key]
        if isinstance(value, str):
            preview = value[:50] + "..." if len(value) > 50 else value
            print(f"  {key:20} = {preview}")
        else:
            print(f"  {key:20} = {type(value).__name__}")

    # Count documents with various content fields
    print("\n" + "="*60)
    print("Content Field Analysis")
    print("="*60)

    total = col.count_documents({})
    
    fields_to_check = [
        'raw_content',
        'markdown_content', 
        'raw_html',
        'clean_text',
        'content',
        'original_url'
    ]

    for field in fields_to_check:
        count = col.count_documents({field: {"$exists": True, "$ne": "", "$ne": None}})
        print(f"  {field:20} {count:4} / {total} documents")

    # Check if we have URLs to fetch
    has_url = col.count_documents({"original_url": {"$exists": True, "$ne": None}})
    print(f"\n✓ {has_url} documents have original_url (ready to fetch content)")

if __name__ == "__main__":
    main()
