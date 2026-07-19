#!/usr/bin/env python3
"""Comprehensive analysis of collected CTF writeups."""
import sys
import os
sys.path.append(os.getcwd())

from src.database.connection import get_database, get_collection
from collections import Counter
import json

def analyze_collection():
    db = get_database()
    col = get_collection(db)  # Uses config default: raw_writeups
    
    print("\n" + "=" * 70)
    print("CTF WRITEUP COLLECTION ANALYSIS")
    print("=" * 70)
    
    # Basic stats
    total = col.count_documents({})
    
    if total == 0:
        print("\nNo documents found in collection!")
        return
    
    with_content = col.count_documents({"markdown_content": {"$exists": True, "$ne": ""}})
    with_url = col.count_documents({"original_url": {"$exists": True, "$ne": None}})
    
    print(f"\n📊 COLLECTION STATUS")
    print(f"   Total documents: {total:,}")
    print(f"   With external URL: {with_url:,} ({100*with_url/total:.1f}%)")
    print(f"   With content: {with_content:,} ({100*with_content/total:.1f}%)")
    if with_url > 0:
        print(f"   Missing content: {with_url - with_content:,}")
    
    # Content size analysis
    print(f"\n📏 CONTENT SIZE DISTRIBUTION")
    docs_with_content = list(col.find({"markdown_content": {"$exists": True, "$ne": ""}}))
    
    if docs_with_content:
        sizes = [len(doc.get('markdown_content', '')) for doc in docs_with_content]
        
        stubs = sum(1 for s in sizes if s < 200)
        short = sum(1 for s in sizes if 200 <= s < 1000)
        medium = sum(1 for s in sizes if 1000 <= s < 5000)
        long = sum(1 for s in sizes if 5000 <= s < 20000)
        very_long = sum(1 for s in sizes if s >= 20000)
        
        avg_size = sum(sizes) / len(sizes)
        max_size = max(sizes)
        min_size = min(sizes)
        
        print(f"   Stubs (<200 chars): {stubs:,} ({100*stubs/len(sizes):.1f}%)")
        print(f"   Short (200-1K): {short:,} ({100*short/len(sizes):.1f}%)")
        print(f"   Medium (1K-5K): {medium:,} ({100*medium/len(sizes):.1f}%)")
        print(f"   Long (5K-20K): {long:,} ({100*long/len(sizes):.1f}%)")
        print(f"   Very long (20K+): {very_long:,} ({100*very_long/len(sizes):.1f}%)")
        print(f"\n   Average size: {avg_size:,.0f} chars")
        print(f"   Smallest: {min_size:,} chars")
        print(f"   Largest: {max_size:,} chars")
    else:
        sizes = []
        print("   No documents with content found.")
    
    # Category breakdown
    print(f"\n🏷️  CATEGORY DISTRIBUTION")
    all_tags = []
    for doc in col.find({"tags": {"$exists": True}}):
        all_tags.extend(doc.get('tags', []))
    
    if all_tags:
        tag_counts = Counter(all_tags)
        for tag, count in tag_counts.most_common(15):
            print(f"   {tag:20s}: {count:4d} ({100*count/total:.1f}%)")
    else:
        # Fall back to category field
        categories = col.aggregate([
            {"$group": {"_id": "$category", "count": {"$sum": 1}}},
            {"$sort": {"count": -1}}
        ])
        for cat in categories:
            name = cat['_id'] if cat['_id'] else 'uncategorized'
            print(f"   {name:20s}: {cat['count']:4d}")
    
    # Top events
    print(f"\n🎯 TOP EVENTS")
    events = [doc.get('ctf_name', 'Unknown') for doc in col.find({})]
    event_counts = Counter(events)
    for event, count in event_counts.most_common(10):
        print(f"   {event[:50]:50s}: {count:4d}")
    
    # Source distribution
    print(f"\n🌐 HOSTING ANALYSIS")
    ctftime_hosted = col.count_documents({"hosted_on": "ctftime"})
    external_hosted = col.count_documents({"hosted_on": "external"})
    
    if ctftime_hosted or external_hosted:
        print(f"   CTFTime-hosted: {ctftime_hosted:,}")
        print(f"   External sites: {external_hosted:,}")
    else:
        print("   (Hosting info not yet populated)")
    
    # Quality metrics
    print(f"\n✅ QUALITY METRICS")
    
    # Potential duplicates (same size)
    if sizes:
        sizes_counter = Counter(sizes)
        duplicates = sum(count - 1 for size, count in sizes_counter.items() if count > 1)
        print(f"   Potential duplicates: ~{duplicates:,}")
    
    # Training readiness
    good_content = sum(1 for s in sizes if s >= 200) if sizes else 0
    if with_content > 0:
        print(f"   Training-ready (>200 chars): {good_content:,} ({100*good_content/with_content:.1f}%)")
    
    # Token estimation
    if docs_with_content:
        total_chars = sum(sizes)
        estimated_tokens = total_chars // 4  # Rough estimate: 4 chars/token
        print(f"\n📝 TOKEN ESTIMATES")
        print(f"   Total characters: {total_chars:,}")
        print(f"   Estimated tokens: ~{estimated_tokens:,}")
        print(f"   Avg tokens/doc: ~{estimated_tokens//len(sizes):,}")
    
    # Summary
    print(f"\n" + "=" * 70)
    print("SUMMARY")
    print("=" * 70)
    
    if with_url > 0:
        fetch_progress = 100 * with_content / with_url
    else:
        fetch_progress = 0
    
    if fetch_progress < 100 and with_url > 0:
        remaining = with_url - with_content
        print(f"⏳ Content fetch in progress: {fetch_progress:.1f}% complete")
        print(f"   {remaining:,} documents remaining (~{remaining * 2 // 60} minutes)")
    else:
        print(f"✅ Content fetch complete!")
        print(f"📚 Ready for Phase 2: Standardization with LLM")
        print(f"   {good_content:,} high-quality writeups ready for training")

if __name__ == "__main__":
    analyze_collection()
