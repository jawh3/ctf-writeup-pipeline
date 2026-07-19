#!/usr/bin/env python3
"""
Comprehensive data quality validation for CTF writeups.
Professional-grade checks for collaboration readiness.
"""
import sys
import os
sys.path.append(os.getcwd())

from src.database.connection import get_database, get_collection
import hashlib
from collections import defaultdict
import json

def validate_quality():
    db = get_database()
    col = get_collection(db)  # Uses config default: raw_writeups
    
    print("=" * 70)
    print("CTF WRITEUP DATA QUALITY VALIDATION")
    print("=" * 70)
    
    # === COMPLETENESS CHECKS ===
    print("\n📊 COMPLETENESS")
    print("-" * 70)
    
    total = col.count_documents({})
    
    if total == 0:
        print("No documents found in collection!")
        return
    
    has_metadata = col.count_documents({
        "ctf_name": {"$exists": True, "$ne": "Unknown Event"},
        "challenge_name": {"$exists": True, "$ne": "Unknown Task"}
    })
    has_content = col.count_documents({
        "markdown_content": {"$exists": True, "$ne": ""}
    })
    has_url = col.count_documents({
        "original_url": {"$exists": True, "$ne": None}
    })
    
    print(f"Total documents:           {total:4}")
    print(f"With valid metadata:       {has_metadata:4} ({100*has_metadata/total:.1f}%)")
    print(f"With content:              {has_content:4} ({100*has_content/total:.1f}%)")
    print(f"With external URL:         {has_url:4} ({100*has_url/total:.1f}%)")
    
    # === CONTENT SIZE DISTRIBUTION ===
    print("\n📏 CONTENT SIZE DISTRIBUTION")
    print("-" * 70)
    
    docs_with_content = col.find({"markdown_content": {"$exists": True, "$ne": ""}})
    
    sizes = []
    stub_count = 0
    short_count = 0
    medium_count = 0
    long_count = 0
    
    for doc in docs_with_content:
        size = len(doc.get('markdown_content', ''))
        sizes.append(size)
        
        if size < 200:
            stub_count += 1
        elif size < 1000:
            short_count += 1
        elif size < 5000:
            medium_count += 1
        else:
            long_count += 1
    
    if sizes:
        sizes.sort()
        print(f"Stubs (<200 chars):        {stub_count:4} ({100*stub_count/len(sizes):.1f}%)")
        print(f"Short (200-1K):            {short_count:4} ({100*short_count/len(sizes):.1f}%)")
        print(f"Medium (1K-5K):            {medium_count:4} ({100*medium_count/len(sizes):.1f}%)")
        print(f"Long (5K+):                {long_count:4} ({100*long_count/len(sizes):.1f}%)")
        print(f"\nMedian size: {sizes[len(sizes)//2]:,} chars (~{sizes[len(sizes)//2]//4:,} tokens)")
    else:
        print("No documents with content found.")
    
    # === DUPLICATE DETECTION ===
    print("\n🔍 DUPLICATE DETECTION")
    print("-" * 70)
    
    docs_with_content = col.find({"markdown_content": {"$exists": True, "$ne": ""}})
    content_hashes = defaultdict(list)
    
    for doc in docs_with_content:
        content = doc.get('markdown_content', '')
        h = hashlib.sha256(content.encode()).hexdigest()
        content_hashes[h].append({
            'id': str(doc['_id']),
            'task': doc.get('challenge_name'),
            'event': doc.get('ctf_name'),
            'size': len(content)
        })
    
    duplicates = {k: v for k, v in content_hashes.items() if len(v) > 1}
    duplicate_doc_count = sum(len(v) - 1 for v in duplicates.values())
    
    print(f"Unique content pieces:     {len(content_hashes):4}")
    print(f"Duplicate groups:          {len(duplicates):4}")
    print(f"Duplicate documents:       {duplicate_doc_count:4}")
    
    if duplicates:
        print(f"\nTop 3 duplicate groups:")
        sorted_dupes = sorted(duplicates.items(), key=lambda x: len(x[1]), reverse=True)
        for i, (h, docs) in enumerate(sorted_dupes[:3], 1):
            print(f"  {i}. {len(docs)} docs share content ({docs[0]['size']:,} chars)")
            for doc in docs[:2]:
                print(f"     - {doc['event']}: {doc['task']}")
    
    # === CATEGORY DISTRIBUTION ===
    print("\n🏷️  CATEGORY DISTRIBUTION")
    print("-" * 70)
    
    categories = col.aggregate([
        {"$group": {"_id": "$category", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}}
    ])
    
    for cat in categories:
        name = cat['_id'] if cat['_id'] else 'uncategorized'
        print(f"  {name:20} {cat['count']:4}")
    
    # === QUALITY ISSUES ===
    print("\n⚠️  QUALITY ISSUES")
    print("-" * 70)
    
    issues = []
    
    # Stubs
    if stub_count > 0:
        issues.append(f"• {stub_count} stub writeups (<200 chars) - likely metadata only")
    
    # Duplicates
    if duplicate_doc_count > 0:
        issues.append(f"• {duplicate_doc_count} duplicate documents - same content scraped multiple times")
    
    # Missing content
    missing_content = total - has_content
    if missing_content > 0:
        issues.append(f"• {missing_content} documents missing content")
    
    # CTFTime-hosted ratio
    ctftime_hosted = col.count_documents({"hosted_on": "ctftime"})
    if ctftime_hosted > 0 and has_content > 0:
        ratio = 100 * ctftime_hosted / has_content
        issues.append(f"• {ctftime_hosted} ({ratio:.1f}%) hosted on CTFTime (may be lower quality)")
    
    if issues:
        for issue in issues:
            print(issue)
    else:
        print("✅ No major quality issues detected!")
    
    # === RECOMMENDATIONS ===
    print("\n💡 RECOMMENDATIONS")
    print("-" * 70)
    
    recommendations = []
    
    if sizes and stub_count / len(sizes) > 0.1:
        recommendations.append("1. Flag/exclude stubs during training (quality_flag: stub)")
    
    if total > 0 and duplicate_doc_count / total > 0.1:
        recommendations.append("2. Deduplicate content (keep one, mark others as duplicates)")
    
    if total > 0 and missing_content / total > 0.3:
        recommendations.append("3. Re-run content fetching with improved link detection")
    
    if recommendations:
        for rec in recommendations:
            print(rec)
    else:
        print("✅ Data quality is good! Ready for processing.")
    
    # === EXPORT SUMMARY ===
    # Ensure data directory exists
    os.makedirs('data', exist_ok=True)
    
    summary = {
        'total_documents': total,
        'metadata_complete': has_metadata,
        'with_content': has_content,
        'stub_count': stub_count,
        'duplicate_count': duplicate_doc_count,
        'median_size_chars': sizes[len(sizes)//2] if sizes else 0,
        'categories': list(col.aggregate([
            {"$group": {"_id": "$category", "count": {"$sum": 1}}}
        ]))
    }
    
    with open('data/quality_report.json', 'w') as f:
        json.dump(summary, f, indent=2)
    
    print("\n📄 Full report saved to: data/quality_report.json")

if __name__ == "__main__":
    validate_quality()
