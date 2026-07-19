#!/usr/bin/env python3
"""
Patch script to re-fetch metadata for hollow documents.
Targets docs with 'Unknown Task' or 'Unknown Event' or null original_url.
"""
import sys
import os
import time

sys.path.append(os.getcwd())

from src.scrapers.ctftime_scraper import CTFTimeScraper
from src.database.connection import get_database, get_collection

def patch_hollow_records():
    scraper = CTFTimeScraper()
    db = get_database()
    col = get_collection(db)  # Uses config default: raw_writeups
    
    # Find hollow documents
    query = {
        "$or": [
            {"challenge_name": "Unknown Task"},
            {"ctf_name": "Unknown Event"},
            {"original_url": None}
        ]
    }
    
    hollow_docs = list(col.find(query))
    total = len(hollow_docs)
    
    print(f"{'='*60}")
    print(f"Found {total} hollow documents to patch")
    print(f"{'='*60}\n")
    
    if total == 0:
        print("Nothing to patch!")
        return
    
    updated_count = 0
    failed_count = 0
    
    for i, doc in enumerate(hollow_docs, 1):
        url = doc.get('url') or doc.get('source_url')
        if not url:
            print(f"[{i}/{total}] SKIP - No URL in document")
            continue
        
        print(f"[{i}/{total}] Patching: {url}")
        
        try:
            # Re-fetch metadata using the updated parser
            metadata = scraper.fetch_writeup_page(url)
            
            if metadata:
                # Update the document
                update_fields = {}
                
                if metadata.get('event_name') and metadata['event_name'] != "Unknown Event":
                    update_fields['ctf_name'] = metadata['event_name']
                
                if metadata.get('task_name') and metadata['task_name'] != "Unknown Task":
                    update_fields['challenge_name'] = metadata['task_name']
                
                if metadata.get('original_url'):
                    update_fields['original_url'] = metadata['original_url']
                
                if metadata.get('tags'):
                    update_fields['tags'] = metadata['tags']
                    # Set category to first tag if available
                    update_fields['category'] = metadata['tags'][0]
                
                if update_fields:
                    col.update_one(
                        {'_id': doc['_id']},
                        {'$set': update_fields}
                    )
                    print(f"    ✓ Updated: {update_fields.get('challenge_name', 'N/A')}")
                    updated_count += 1
                else:
                    print(f"    ⚠ No new data found")
            else:
                print(f"    ✗ Failed to fetch metadata")
                failed_count += 1
                
        except Exception as e:
            print(f"    ✗ Error: {e}")
            failed_count += 1
        
        # Rate limiting (same as scraper)
        time.sleep(1.5)
    
    print(f"\n{'='*60}")
    print(f"Patch Complete")
    print(f"{'='*60}")
    print(f"Total processed: {total}")
    print(f"Successfully updated: {updated_count}")
    print(f"Failed: {failed_count}")

if __name__ == "__main__":
    patch_hollow_records()
