#!/usr/bin/env python3
"""Quick script to check scraping progress."""
import sys
import os
sys.path.append(os.getcwd())

from src.database.connection import get_database, get_collection
from datetime import datetime, timedelta


def main():
    db = get_database()
    collection = get_collection(db)  # Uses config default: raw_writeups
    
    # Total count
    total = collection.count_documents({})
    print(f"\n{'='*60}")
    print(f"Current Database Stats")
    print(f"{'='*60}")
    print(f"Total writeups: {total}")
    
    # Recent additions (last hour)
    one_hour_ago = datetime.utcnow() - timedelta(hours=1)
    recent = collection.count_documents({'scraped_at': {'$gte': one_hour_ago}})
    print(f"Added in last hour: {recent}")
    
    # By category
    print("\nBy Category:")
    categories = collection.aggregate([
        {"$group": {"_id": "$category", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}}
    ])
    for cat in categories:
        name = cat['_id'] if cat['_id'] else 'uncategorized'
        print(f"  {name}: {cat['count']}")
    
    # Most recent
    print("\nMost recent writeup:")
    latest = collection.find_one(sort=[('scraped_at', -1)])
    if latest:
        print(f"  CTF: {latest.get('ctf_name', 'Unknown')}")
        print(f"  Challenge: {latest.get('challenge_name', 'Unknown')}")
        print(f"  Time: {latest.get('scraped_at', 'Unknown')}")
    
    print()


if __name__ == "__main__":
    main()
