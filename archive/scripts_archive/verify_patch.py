#!/usr/bin/env python3
"""Quick check to see if patch worked."""
import sys
import os
sys.path.append(os.getcwd())

from src.database.connection import get_database, get_collection

def verify():
    db = get_database()
    col = get_collection(db)  # Uses config default: raw_writeups
    
    total = col.count_documents({})
    hollow = col.count_documents({
        "$or": [
            {"challenge_name": "Unknown Task"},
            {"ctf_name": "Unknown Event"},
            {"original_url": None}
        ]
    })
    
    print(f"\n{'='*50}")
    print(f"Database Status")
    print(f"{'='*50}")
    print(f"Total documents: {total}")
    print(f"Hollow documents: {hollow}")
    print(f"Valid documents: {total - hollow}")
    if total > 0:
        print(f"Success rate: {((total - hollow) / total * 100):.1f}%")
    
    # Show sample of valid data
    print(f"\n{'='*50}")
    print(f"Sample Valid Records")
    print(f"{'='*50}")
    valid = col.find({"challenge_name": {"$ne": "Unknown Task"}}).limit(3)
    for doc in valid:
        print(f"\nEvent: {doc.get('ctf_name', 'Unknown')}")
        print(f"Task: {doc.get('challenge_name', 'Unknown')}")
        print(f"Tags: {doc.get('tags', [])}")
        url = doc.get('original_url', 'N/A')
        print(f"URL: {url[:60] if url else 'N/A'}...")

if __name__ == "__main__":
    verify()
