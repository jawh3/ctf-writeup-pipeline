#!/usr/bin/env python3
"""
Production scraper for CTFTime writeups.
Run this to collect a larger dataset.
"""
import sys
import os
sys.path.append(os.getcwd())

from src.scrapers.ctftime_scraper import CTFTimeScraper
from src.database.connection import get_database, get_collection
from datetime import datetime


def print_header(text):
    """Print a nice header."""
    print("\n" + "=" * 70)
    print(f"  {text}")
    print("=" * 70)


def get_stats():
    """Get current database statistics."""
    db = get_database()
    collection = get_collection(db)  # Uses config default: raw_writeups
    
    total = collection.count_documents({})
    
    # Count by category
    categories = collection.aggregate([
        {"$group": {"_id": "$category", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}}
    ])
    
    # Count by CTF
    ctfs = collection.aggregate([
        {"$group": {"_id": "$ctf_name", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
        {"$limit": 10}
    ])
    
    return {
        'total': total,
        'categories': list(categories),
        'top_ctfs': list(ctfs)
    }


def main():
    start_time = datetime.now()
    
    print_header("CTFTime Scraper - Production Run")
    print(f"Started at: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
    
    # Show initial stats
    print_header("Database Stats (Before)")
    stats_before = get_stats()
    print(f"Total writeups: {stats_before['total']}")
    
    # Run scraper
    print_header("Starting Scrape")
    print("This will take a while due to rate limiting (3-6 sec between requests)")
    print("Press Ctrl+C to stop gracefully\n")
    
    try:
        scraper = CTFTimeScraper()
        scraper.scrape_and_store()
    except KeyboardInterrupt:
        print("\n\n[INTERRUPTED] Stopping gracefully...")
    except Exception as e:
        print(f"\n[ERROR] {e}")
        import traceback
        traceback.print_exc()
    
    # Show final stats
    end_time = datetime.now()
    duration = end_time - start_time
    
    print_header("Database Stats (After)")
    stats_after = get_stats()
    print(f"Total writeups: {stats_after['total']}")
    print(f"New writeups: {stats_after['total'] - stats_before['total']}")
    
    if stats_after['categories']:
        print("\nBy Category:")
        for cat in stats_after['categories']:
            category_name = cat['_id'] if cat['_id'] else 'uncategorized'
            print(f"  - {category_name}: {cat['count']}")
    
    if stats_after['top_ctfs']:
        print("\nTop CTFs:")
        for ctf in stats_after['top_ctfs']:
            print(f"  - {ctf['_id']}: {ctf['count']}")
    
    print_header("Summary")
    print(f"Started:  {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Finished: {end_time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Duration: {duration}")
    print(f"New writeups collected: {stats_after['total'] - stats_before['total']}")


if __name__ == "__main__":
    main()
