#!/usr/bin/env python3
"""Inspect extracted code and assets from writeups."""
import sys
import os
sys.path.append(os.getcwd())

from src.database.connection import get_database, get_collection
import json

def main():
    db = get_database()
    col = get_collection(db)  # Uses config default: raw_writeups

    print("========================================")
    print("      Inspecting Extracted Data         ")
    print("========================================")

    # 1. Check a successful extraction (Must exist AND not be empty)
    query = {'extracted_code': {'$exists': True, '$ne': []}}
    doc = col.find_one(query)
    
    if doc:
        print(f"\n[SUCCESS] Found actionable data in: {doc.get('challenge_name', 'Unknown')}")
        print(f"ID: {doc.get('_id')}")
        
        # safely get fields
        code_blocks = doc.get('extracted_code', [])
        assets = doc.get('extracted_assets', [])
        flags = doc.get('potential_flags', [])

        print(f"Stats: {len(code_blocks)} code blocks, {len(assets)} assets, {len(flags)} flags")
        
        if code_blocks:
            print("\n--- Preview: First Code Block ---")
            # Show first 300 chars of the first block
            print(code_blocks[0].get('content', '')[:300])
            print("---------------------------------")
    else:
        print("\n[WARNING] No documents found with extracted code.")
        print("Run the extraction pipeline first: ./process.sh")

    # 2. Check for empty/failed extractions (Documents that have content but 0 code blocks)
    # We ignore stubs (0 chars) by ensuring markdown_content length > 100
    empty_query = {
        'extracted_code': {'$exists': True, '$size': 0}, 
        'markdown_content': {'$exists': True}
    }
    
    # Simple check for docs with substantial text but no code
    cursor = col.find(empty_query)
    found_empty = False
    
    print("\n[INFO] Checking for text-only writeups...")
    for doc in cursor:
        if len(doc.get('markdown_content', '')) > 100:
            print(f"  -> '{doc.get('challenge_name')}' has text but no code blocks.")
            found_empty = True
            break
            
    if not found_empty:
        print("  -> None found (or all remaining docs are empty stubs).")

if __name__ == "__main__":
    main()
