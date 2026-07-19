#!/usr/bin/env python3
"""
Analyze writeup data quality issues.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.database.connection import get_database


def analyze_data_quality():
    db = get_database()
    
    print("=" * 60)
    print("WRITEUP DATA QUALITY ANALYSIS")
    print("=" * 60)
    print()
    
    # =========================================================================
    # 1. YouTube Videos
    # =========================================================================
    print("1. YOUTUBE VIDEOS")
    print("-" * 40)
    
    youtube_domains = ['youtube.com', 'www.youtube.com', 'youtu.be']
    youtube_count = db.pico_writeups.count_documents({
        'domain': {'$in': youtube_domains}
    })
    youtube_matched = db.pico_writeups.count_documents({
        'domain': {'$in': youtube_domains},
        'matched_challenge_id': {'$ne': None}
    })
    
    print(f"   Total YouTube writeups: {youtube_count}")
    print(f"   Matched to challenges: {youtube_matched}")
    print(f"   Recommendation: Exclude from training data (placeholder content)")
    print()
    
    # =========================================================================
    # 2. Category Folder False Positives
    # =========================================================================
    print("2. CATEGORY FOLDER FALSE POSITIVES")
    print("-" * 40)
    
    # Common category folder names that might match challenge names
    category_patterns = [
        'Reverse', 'Crypto', 'Web', 'Forensics', 'Binary', 
        'Pwn', 'Misc', 'General', 'OSINT'
    ]
    
    false_positive_candidates = []
    
    for pattern in category_patterns:
        # Check if a challenge with this exact name exists
        challenge = db.pico_challenges.find_one({
            'name': {'$regex': f'^{pattern}$', '$options': 'i'}
        })
        
        if challenge:
            count = db.pico_writeups.count_documents({
                'matched_challenge_name': challenge['name']
            })
            
            # Check how many are from repo_scan (likely folder matches)
            repo_scan_count = db.pico_writeups.count_documents({
                'matched_challenge_name': challenge['name'],
                'match_method': {'$in': ['repo_scan', 'github_api_scan', 'github_search_repo_scan']}
            })
            
            print(f"   '{challenge['name']}' ({challenge.get('category', '?')})")
            print(f"      Total writeups: {count}")
            print(f"      From repo scanning: {repo_scan_count} (likely folder matches)")
            
            if repo_scan_count > 10:
                false_positive_candidates.append({
                    'name': challenge['name'],
                    'count': repo_scan_count
                })
    
    print()
    print(f"   High false-positive candidates: {len(false_positive_candidates)}")
    for c in false_positive_candidates:
        print(f"      - '{c['name']}': {c['count']} potential false positives")
    print()
    
    # =========================================================================
    # 3. Missed Writeup Repos
    # =========================================================================
    print("3. MISSED WRITEUP REPOS")
    print("-" * 40)
    
    # Get all repos marked as writeup repos
    writeup_repos = list(db.pico_github_repos.find({'is_writeup_repo': True}))
    total_writeup_repos = len(writeup_repos)
    
    # Get repos that have writeups extracted
    repos_with_writeups = set(
        db.pico_writeups.distinct('parent_repo_url', {
            'parent_repo_url': {'$ne': None, '$exists': True}
        })
    )
    
    missed_repos = [r for r in writeup_repos if r.get('url') not in repos_with_writeups]
    
    print(f"   Total writeup repos: {total_writeup_repos}")
    print(f"   Repos with extractions: {len(repos_with_writeups)}")
    print(f"   Missed repos: {len(missed_repos)}")
    print()
    
    # Analyze why repos were missed
    print("   Sample missed repos (first 15):")
    for repo in missed_repos[:15]:
        desc = repo.get('description', '')[:45] if repo.get('description') else 'no description'
        print(f"      - {repo['full_name']}")
        print(f"        {desc}")
    
    print()
    
    # =========================================================================
    # 4. Content Quality Check
    # =========================================================================
    print("4. CONTENT QUALITY")
    print("-" * 40)
    
    # Check for empty/short content
    no_content = db.pico_writeups.count_documents({
        '$or': [
            {'fetched_content': None},
            {'fetched_content': ''},
            {'fetched_content': {'$exists': False}}
        ]
    })
    
    short_content = db.pico_writeups.count_documents({
        'fetched_content': {'$exists': True, '$ne': None},
        '$expr': {'$lt': [{'$strLenCP': '$fetched_content'}, 100]}
    })
    
    total = db.pico_writeups.count_documents({})
    good_content = total - no_content - short_content
    
    print(f"   Total writeups: {total}")
    print(f"   No content: {no_content}")
    print(f"   Short content (<100 chars): {short_content}")
    print(f"   Good content: {good_content}")
    print()
    
    # =========================================================================
    # Summary
    # =========================================================================
    print("=" * 60)
    print("SUMMARY OF ISSUES TO FIX")
    print("=" * 60)
    print()
    print(f"1. YouTube videos to exclude: {youtube_count}")
    print(f"2. Category false positives to clean: ~{sum(c['count'] for c in false_positive_candidates)}")
    print(f"3. Missed repos to re-parse: {len(missed_repos)}")
    print(f"4. Writeups with no/short content: {no_content + short_content}")


if __name__ == '__main__':
    analyze_data_quality()
