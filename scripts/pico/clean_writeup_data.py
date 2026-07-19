#!/usr/bin/env python3
"""
Clean writeup data:
1. Flag YouTube entries
2. Remove category folder false positives
3. Flag empty content entries
"""
import sys
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.database.connection import get_database


# Category folder names that should NOT match challenges
CATEGORY_FOLDERS = {
    # Reverse Engineering variations
    'reverse', 'reverse_engineering', 'reverse-engineering', 'reversing', 'rev',
    'reverse engineering',
    # Cryptography variations
    'crypto', 'cryptography', 'crypt',
    # Web variations
    'web', 'web_exploitation', 'web-exploitation', 'webex', 'web exploitation',
    # Forensics variations
    'forensics', 'forensic', 'for',
    # Binary/Pwn variations
    'pwn', 'pwnable', 'binary', 'binary_exploitation', 'binary-exploitation',
    'binex', 'binary exploitation', 'exploitation',
    # Misc variations
    'misc', 'miscellaneous', 'general', 'general_skills', 'general-skills',
    'general skills',
    # Other categories
    'osint', 'stego', 'steganography', 'hardware', 'mobile', 'networking',
    'ppc', 'programming', 'sanity', 'warmup', 'welcome'
}


def clean_youtube_entries(db, dry_run: bool = False):
    """Flag YouTube entries."""
    print("\n=== FLAGGING YOUTUBE ENTRIES ===")
    
    youtube_domains = ['youtube.com', 'www.youtube.com', 'youtu.be']
    
    query = {'domain': {'$in': youtube_domains}}
    count = db.pico_writeups.count_documents(query)
    
    print(f"   Found {count} YouTube entries")
    
    if dry_run:
        print("   [DRY RUN] Would flag these entries")
        return 0
    
    result = db.pico_writeups.update_many(
        query,
        {
            '$set': {
                'is_youtube': True,
                'exclude_from_training': True,
                'updated_at': datetime.utcnow()
            }
        }
    )
    
    print(f"   Flagged {result.modified_count} entries")
    return result.modified_count


def clean_category_false_positives(db, dry_run: bool = False):
    """Remove writeups that match category folder names."""
    print("\n=== REMOVING CATEGORY FALSE POSITIVES ===")
    
    # Find challenges with names that match category folders
    problematic_challenges = []
    
    for challenge in db.pico_challenges.find():
        name_lower = challenge['name'].lower().strip()
        # Check if the challenge name is a category folder name
        if name_lower in CATEGORY_FOLDERS:
            problematic_challenges.append(challenge['name'])
    
    print(f"   Challenges with category-like names: {problematic_challenges}")
    
    total_removed = 0
    
    for challenge_name in problematic_challenges:
        # Find writeups matched to this challenge via folder scanning
        query = {
            'matched_challenge_name': challenge_name,
            'match_method': {'$in': ['repo_scan', 'github_api_scan', 'github_search_repo_scan']}
        }
        
        count = db.pico_writeups.count_documents(query)
        print(f"   '{challenge_name}': {count} folder-based matches")
        
        if dry_run:
            print(f"   [DRY RUN] Would remove {count} false positives")
            continue
        
        # Check if these are actually false positives by examining URLs
        false_positives = []
        for writeup in db.pico_writeups.find(query):
            url = writeup.get('url', '').lower()
            # If the URL contains common category folder patterns, it's a false positive
            if any(pattern in url for pattern in [
                '/reverse/', '/reverse_', '/reversing/',
                '/crypto/', '/cryptography/',
                '/web/', '/forensics/', '/pwn/', '/binary/',
                '/misc/', '/general/', '/osint/'
            ]):
                false_positives.append(writeup['_id'])
        
        if false_positives:
            result = db.pico_writeups.delete_many({'_id': {'$in': false_positives}})
            print(f"   Removed {result.deleted_count} false positives for '{challenge_name}'")
            total_removed += result.deleted_count
    
    return total_removed


def flag_empty_content(db, dry_run: bool = False):
    """Flag entries with no content."""
    print("\n=== FLAGGING EMPTY CONTENT ===")
    
    query = {
        '$or': [
            {'fetched_content': None},
            {'fetched_content': ''},
            {'fetched_content': {'$exists': False}}
        ]
    }
    
    count = db.pico_writeups.count_documents(query)
    print(f"   Found {count} entries with no content")
    
    if dry_run:
        print("   [DRY RUN] Would flag these entries")
        return 0
    
    result = db.pico_writeups.update_many(
        query,
        {
            '$set': {
                'content_status': 'empty',
                'needs_refetch': True,
                'updated_at': datetime.utcnow()
            }
        }
    )
    
    print(f"   Flagged {result.modified_count} entries")
    return result.modified_count


def flag_short_content(db, dry_run: bool = False, min_length: int = 100):
    """Flag entries with very short content."""
    print("\n=== FLAGGING SHORT CONTENT ===")
    
    # Use aggregation to find short content
    pipeline = [
        {'$match': {'fetched_content': {'$exists': True, '$ne': None}}},
        {'$project': {
            'content_len': {'$strLenCP': '$fetched_content'}
        }},
        {'$match': {'content_len': {'$lt': min_length}}},
        {'$project': {'_id': 1}}
    ]
    
    short_ids = [doc['_id'] for doc in db.pico_writeups.aggregate(pipeline)]
    
    print(f"   Found {len(short_ids)} entries with content < {min_length} chars")
    
    if dry_run:
        print("   [DRY RUN] Would flag these entries")
        return 0
    
    if short_ids:
        result = db.pico_writeups.update_many(
            {'_id': {'$in': short_ids}},
            {
                '$set': {
                    'content_status': 'short',
                    'needs_refetch': True,
                    'updated_at': datetime.utcnow()
                }
            }
        )
        print(f"   Flagged {result.modified_count} entries")
        return result.modified_count
    
    return 0


def main(dry_run: bool = False):
    """Run all cleanup operations."""
    db = get_database()
    
    print("=" * 60)
    print("WRITEUP DATA CLEANUP")
    print("=" * 60)
    
    if dry_run:
        print("\n*** DRY RUN MODE - NO CHANGES WILL BE MADE ***\n")
    
    # Get initial stats
    initial_count = db.pico_writeups.count_documents({})
    print(f"Initial writeup count: {initial_count}")
    
    # Run cleanup operations
    youtube_flagged = clean_youtube_entries(db, dry_run)
    false_positives_removed = clean_category_false_positives(db, dry_run)
    empty_flagged = flag_empty_content(db, dry_run)
    short_flagged = flag_short_content(db, dry_run)
    
    # Final stats
    final_count = db.pico_writeups.count_documents({})
    
    print("\n" + "=" * 60)
    print("CLEANUP SUMMARY")
    print("=" * 60)
    print(f"   YouTube entries flagged: {youtube_flagged}")
    print(f"   False positives removed: {false_positives_removed}")
    print(f"   Empty content flagged: {empty_flagged}")
    print(f"   Short content flagged: {short_flagged}")
    print(f"   Final writeup count: {final_count}")


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--dry-run', '-n', action='store_true',
                       help='Show what would be done without making changes')
    args = parser.parse_args()
    
    main(dry_run=args.dry_run)
