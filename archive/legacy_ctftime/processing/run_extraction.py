#!/usr/bin/env python3
"""Run code extraction pipeline on writeups."""
import sys
import os
sys.path.append(os.getcwd())

from src.database.connection import get_database, get_collection
from src.processing.extractor import CodeExtractor

def main():
    # 1. Connect to DB
    db = get_database()
    collection = get_collection(db)  # Uses config default: raw_writeups
    
    # 2. Initialize Extractor
    extractor = CodeExtractor()
    
    # 3. Find documents that have markdown content
    # We filter for docs that have content but (optional) haven't been extracted yet
    cursor = collection.find({"markdown_content": {"$exists": True, "$ne": ""}})
    
    count = 0
    total_code_blocks = 0
    total_assets = 0
    
    print("========================================")
    print("      Starting Extraction Pipeline      ")
    print("========================================")
    
    docs = list(cursor)  # Convert to list to avoid cursor timeout issues during updates
    
    if not docs:
        print("No documents found with markdown_content.")
        print("Run the content fetcher first: ./fetch.sh")
        return

    for doc in docs:
        print(f"\nProcessing: {doc.get('challenge_name', 'Unknown')}")
        
        # Run the extraction logic
        extracted_data = extractor.process(doc['markdown_content'])
        
        # Update the document with new fields
        collection.update_one(
            {'_id': doc['_id']},
            {'$set': {
                'extracted_code': extracted_data['code_blocks'],
                'extracted_assets': extracted_data['assets'],
                'potential_flags': extracted_data['flags'],
                'processed_status': 'extracted',
                'extraction_version': '1.0'
            }}
        )
        
        # Stats for the log
        n_code = len(extracted_data['code_blocks'])
        n_assets = len(extracted_data['assets'])
        n_flags = len(extracted_data['flags'])
        
        total_code_blocks += n_code
        total_assets += n_assets
        
        print(f"  -> Code Blocks: {n_code}")
        if n_code > 0:
            print(f"     Languages: {', '.join(set([b['language'] for b in extracted_data['code_blocks']]))}")
        print(f"  -> Assets: {n_assets}")
        print(f"  -> Flags:  {n_flags}")
        
        count += 1

    print("\n========================================")
    print("          Extraction Complete           ")
    print("========================================")
    print(f"Processed: {count} documents")
    print(f"Total Code Blocks: {total_code_blocks}")
    print(f"Total Assets Found: {total_assets}")

if __name__ == "__main__":
    main()
