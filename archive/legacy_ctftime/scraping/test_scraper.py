#!/usr/bin/env python3
"""Test script for CTFTime scraper."""
import sys
import os
sys.path.append(os.getcwd())

from src.scrapers.ctftime_scraper import CTFTimeScraper
from src.database.connection import get_database, get_collection


def main():
    print("=" * 60)
    print("CTFTime Scraper Test")
    print("=" * 60)
    
    # Create scraper
    scraper = CTFTimeScraper()
    
    # Run the scrape
    scraper.scrape_and_store()
    
    # Check what we got
    print("\n" + "=" * 60)
    print("Database Summary")
    print("=" * 60)
    
    db = get_database()
    collection = get_collection(db)  # Uses config default: raw_writeups
    
    total = collection.count_documents({})
    print(f"Total writeups in database: {total}")
    
    # Show a sample
    if total > 0:
        print("\nSample documents:")
        for doc in collection.find().limit(3):
            print(f"\n- CTF: {doc.get('ctf_name', 'Unknown')}")
            challenge = doc.get('challenge_name', 'Unknown')
            print(f"  Challenge: {challenge[:50]}..." if len(challenge) > 50 else f"  Challenge: {challenge}")
            print(f"  URL: {doc.get('source_url', 'Unknown')}")
            content = doc.get('raw_content', '')
            print(f"  Content length: {len(content)} chars")


if __name__ == "__main__":
    main()
