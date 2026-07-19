#!/usr/bin/env python3
"""
Fetch actual writeup content from the original_url field.
This follows the CTFTime writeup pages to get the real external URLs,
OR extracts content directly from CTFTime if hosted there.
"""
import sys
import os
sys.path.append(os.getcwd())

from src.scrapers.ctftime_scraper import CTFTimeScraper
from src.database.connection import get_database, get_collection
import time

def fetch_all_content():
    scraper = CTFTimeScraper()
    db = get_database()
    col = get_collection(db)  # ← FIXED: Use default from config (raw_writeups)
    
    # Find documents that have original_url but no content
    query = {
        "original_url": {"$exists": True, "$ne": None},
        "markdown_content": {"$exists": False}
    }
    
    docs = list(col.find(query))
    total = len(docs)
    
    print("=" * 60)
    print(f"Content Fetching: {total} documents")
    print("=" * 60)
    print()
    
    if total == 0:
        print("All documents already have content!")
        return
    
    success_count = 0
    failed_count = 0
    ctftime_hosted = 0
    
    for i, doc in enumerate(docs, 1):
        original_url = doc.get('original_url')
        task_name = doc.get('task_name', 'Unknown')
        
        print(f"[{i}/{total}] {task_name}")
        print(f"  CTFTime: {doc.get('url', 'N/A')}")
        
        # Convert relative URL to absolute
        if original_url.startswith('/'):
            full_url = f"https://ctftime.org{original_url}"
            hosted_on = 'ctftime'
        else:
            full_url = original_url
            hosted_on = 'external'
        
        print(f"  External: {full_url[:70]}...")
        
        try:
            # Fetch content
            content_data = scraper.fetch_writeup_content(full_url)
            
            if content_data and content_data.get('markdown'):
                # Update document with content
                col.update_one(
                    {"_id": doc["_id"]},
                    {
                        "$set": {
                            "markdown_content": content_data['markdown'],
                            "raw_html": content_data['raw_html'],
                            "clean_text": content_data['clean_text'],
                            "hosted_on": hosted_on,
                            "content_fetched_at": time.time()
                        }
                    }
                )
                
                char_count = len(content_data['markdown'])
                print(f"    ✓ Content saved ({char_count} chars)")
                success_count += 1
                
                if hosted_on == 'ctftime':
                    ctftime_hosted += 1
            else:
                print(f"    ✗ Failed to fetch content")
                failed_count += 1
                
        except Exception as e:
            print(f"    ✗ Error: {e}")
            failed_count += 1
        
        print()
        time.sleep(0.5)  # Small delay between documents
    
    print("\n" + "=" * 60)
    print("Content Fetch Complete")
    print("=" * 60)
    print(f"Success: {success_count}")
    print(f"Failed: {failed_count}")
    print(f"CTFTime-hosted: {ctftime_hosted}")

if __name__ == "__main__":
    fetch_all_content()
