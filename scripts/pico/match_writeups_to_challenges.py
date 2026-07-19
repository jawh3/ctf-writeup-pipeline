#!/usr/bin/env python3
"""
Match fetched writeups to PicoCTF challenges.
Uses fuzzy name matching and content analysis.
"""
import sys
import re
from datetime import datetime
from pathlib import Path
from collections import defaultdict

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.database.connection import get_database

try:
    from rapidfuzz import fuzz, process
    USE_RAPIDFUZZ = True
except ImportError:
    from difflib import SequenceMatcher
    USE_RAPIDFUZZ = False
    print("[!] rapidfuzz not installed, using difflib (slower)")


def normalize_name(name: str) -> str:
    """Normalize challenge name for matching."""
    # Lowercase
    name = name.lower()
    # Remove special chars except letters, numbers, spaces
    name = re.sub(r'[^a-z0-9\s]', ' ', name)
    # Collapse whitespace
    name = ' '.join(name.split())
    return name


def fuzzy_match(query: str, choices: list[str], threshold: int = 70) -> list[tuple]:
    """Find fuzzy matches for query in choices."""
    if USE_RAPIDFUZZ:
        results = process.extract(query, choices, scorer=fuzz.token_set_ratio, limit=5)
        return [(name, score) for name, score, _ in results if score >= threshold]
    else:
        results = []
        for choice in choices:
            ratio = SequenceMatcher(None, query, choice).ratio() * 100
            if ratio >= threshold:
                results.append((choice, ratio))
        return sorted(results, key=lambda x: -x[1])[:5]


def extract_challenge_names_from_content(content: str, all_names: list[str]) -> list[tuple]:
    """Find challenge names mentioned in writeup content."""
    if not content:
        return []
    
    content_lower = content.lower()
    content_normalized = normalize_name(content)
    
    found = []
    for name in all_names:
        normalized = normalize_name(name)
        
        # Exact (normalized) match
        if normalized in content_normalized:
            found.append((name, 100, 'exact_in_content'))
        # Original name match (case insensitive)
        elif name.lower() in content_lower:
            found.append((name, 95, 'original_in_content'))
    
    return found


def match_writeups_to_challenges(db, dry_run: bool = False):
    """Match all unmatched writeups to challenges."""
    
    # Load all challenges
    challenges = list(db.pico_challenges.find({}, {'name': 1, 'category': 1}))
    challenge_names = [c['name'] for c in challenges]
    challenge_by_name = {c['name']: c for c in challenges}
    normalized_to_original = {normalize_name(c['name']): c['name'] for c in challenges}
    
    print(f"[*] Loaded {len(challenges)} challenges")
    
    # Load unmatched writeups
    query = {
        "fetch_status": "success",
        "matched_challenge_id": None
    }
    writeups = list(db.pico_writeups.find(query))
    print(f"[*] Found {len(writeups)} unmatched writeups")
    
    if not writeups:
        return
    
    matched = 0
    unmatched = 0
    matches_by_method = defaultdict(int)
    
    for writeup in writeups:
        url = writeup.get('url', '')
        content = writeup.get('fetched_content', '') or ''
        discord_content = writeup.get('discord_content', '') or ''
        hints = writeup.get('challenge_hints', [])
        
        best_match = None
        best_score = 0
        match_method = None
        
        # Method 1: Check hints from Discord message
        for hint in hints:
            normalized_hint = normalize_name(hint)
            if normalized_hint in normalized_to_original:
                original_name = normalized_to_original[normalized_hint]
                if best_score < 100:
                    best_match = original_name
                    best_score = 100
                    match_method = 'discord_hint_exact'
        
        # Method 2: Fuzzy match hints
        if best_score < 90:
            for hint in hints:
                if len(hint) < 3:
                    continue
                matches = fuzzy_match(normalize_name(hint), list(normalized_to_original.keys()))
                for norm_name, score in matches:
                    if score > best_score:
                        best_match = normalized_to_original[norm_name]
                        best_score = score
                        match_method = 'discord_hint_fuzzy'
        
        # Method 3: Search in fetched content
        if best_score < 90:
            content_matches = extract_challenge_names_from_content(
                content[:5000],  # First 5k chars
                challenge_names
            )
            for name, score, method in content_matches:
                if score > best_score:
                    best_match = name
                    best_score = score
                    match_method = method
        
        # Method 4: Fuzzy match URL path components
        if best_score < 80:
            # Extract path components from URL
            path = url.split('/')[-3:]  # Last 3 path parts
            for part in path:
                part = part.replace('-', ' ').replace('_', ' ')
                if len(part) < 4:
                    continue
                matches = fuzzy_match(normalize_name(part), list(normalized_to_original.keys()), threshold=80)
                for norm_name, score in matches:
                    if score > best_score:
                        best_match = normalized_to_original[norm_name]
                        best_score = score
                        match_method = 'url_path_fuzzy'
        
        # Apply match if confident enough
        if best_match and best_score >= 70:
            challenge = challenge_by_name[best_match]
            
            if not dry_run:
                db.pico_writeups.update_one(
                    {"_id": writeup["_id"]},
                    {"$set": {
                        "matched_challenge_id": challenge["_id"],
                        "matched_challenge_name": best_match,
                        "match_confidence": best_score,
                        "match_method": match_method,
                        "updated_at": datetime.utcnow()
                    }}
                )
            
            print(f"  [MATCH] {url[:50]} -> {best_match} ({best_score}%, {match_method})")
            matched += 1
            matches_by_method[match_method] += 1
        else:
            print(f"  [NOMATCH] {url[:60]}")
            unmatched += 1
    
    print(f"\n[*] Summary: {matched} matched, {unmatched} unmatched")
    print("[*] Matches by method:")
    for method, count in sorted(matches_by_method.items(), key=lambda x: -x[1]):
        print(f"    {method}: {count}")


def show_stats(db):
    """Show current matching statistics."""
    total = db.pico_writeups.count_documents({})
    success = db.pico_writeups.count_documents({"fetch_status": "success"})
    matched = db.pico_writeups.count_documents({"matched_challenge_id": {"$ne": None}})
    
    print(f"[*] Total writeups: {total}")
    print(f"[*] Successfully fetched: {success}")
    print(f"[*] Matched to challenges: {matched}")
    
    # Challenges with writeups
    pipeline = [
        {"$match": {"matched_challenge_id": {"$ne": None}}},
        {"$group": {"_id": "$matched_challenge_id", "count": {"$sum": 1}}},
    ]
    results = list(db.pico_writeups.aggregate(pipeline))
    print(f"[*] Unique challenges with writeups: {len(results)}")


def main():
    import argparse
    parser = argparse.ArgumentParser(description='Match writeups to challenges')
    parser.add_argument('--dry-run', '-n', action='store_true', help='Preview matches without saving')
    parser.add_argument('--stats', '-s', action='store_true', help='Show statistics only')
    parser.add_argument('--rematch', '-r', action='store_true', help='Re-run matching on already matched')
    
    args = parser.parse_args()
    
    db = get_database()
    
    if args.stats:
        show_stats(db)
        return
    
    if args.rematch:
        # Clear existing matches
        db.pico_writeups.update_many(
            {},
            {"$set": {
                "matched_challenge_id": None,
                "matched_challenge_name": None,
                "match_confidence": None,
                "match_method": None
            }}
        )
        print("[*] Cleared all existing matches")
    
    match_writeups_to_challenges(db, dry_run=args.dry_run)
    
    if not args.dry_run:
        show_stats(db)


if __name__ == '__main__':
    main()
