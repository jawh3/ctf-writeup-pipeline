#!/usr/bin/env python3
"""
Extract inline code/solve scripts from Discord messages.
These are quick solves posted directly in the channel.
"""
import sys
import re
import hashlib
from datetime import datetime
from pathlib import Path
import json

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.database.connection import get_database

try:
    from rapidfuzz import fuzz, process
    USE_RAPIDFUZZ = True
except ImportError:
    USE_RAPIDFUZZ = False


def extract_code_blocks(content: str) -> list[dict]:
    """Extract fenced code blocks from content."""
    pattern = r'```(\w*)\n(.*?)```'
    matches = re.findall(pattern, content, re.DOTALL)
    
    blocks = []
    for lang, code in matches:
        code = code.strip()
        if len(code) > 10:  # Skip tiny blocks
            blocks.append({
                'language': lang or 'unknown',
                'code': code
            })
    
    return blocks


def extract_challenge_name(content: str) -> str | None:
    """Try to extract challenge name from message context."""
    # Common patterns: "Writeup: ChallengeName", "Solution for ChallengeName"
    patterns = [
        r"[Ww]riteup:\s*(\w[\w\s\-]+)",
        r"[Ss]olution\s+(?:for|to)\s+(\w[\w\s\-]+)",
        r"[Ss]olve[ds]?\s+(\w[\w\s\-]+)",
        r"^(\w[\w\s\-]+):\s*$",  # "ChallengeName:" at start
    ]
    
    for pattern in patterns:
        match = re.search(pattern, content)
        if match:
            return match.group(1).strip()
    
    return None


def match_to_challenge(hint: str, challenges: list[dict]) -> dict | None:
    """Match a hint to a challenge using fuzzy matching."""
    if not USE_RAPIDFUZZ or not hint:
        return None
    
    challenge_names = [c['name'].lower() for c in challenges]
    hint_lower = hint.lower().strip()
    
    results = process.extractOne(hint_lower, challenge_names, scorer=fuzz.token_set_ratio)
    if results and results[1] >= 80:
        for c in challenges:
            if c['name'].lower() == results[0]:
                return c
    
    return None


def parse_inline_solves(json_path: str, dry_run: bool = False):
    """Parse Discord messages for inline code blocks."""
    
    print(f"[*] Loading {json_path}...")
    with open(json_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    messages = data.get('messages', [])
    print(f"[*] Found {len(messages)} messages")
    
    db = get_database()
    
    # Load challenges for matching
    challenges = list(db.pico_challenges.find({}, {'name': 1, 'category': 1, '_id': 1}))
    print(f"[*] Loaded {len(challenges)} challenges")
    
    # Find messages with code blocks
    inline_solves = []
    
    for msg in messages:
        content = msg.get('content', '')
        code_blocks = extract_code_blocks(content)
        
        if not code_blocks:
            continue
        
        # Try to extract challenge name from context
        challenge_hint = extract_challenge_name(content)
        matched_challenge = match_to_challenge(challenge_hint, challenges) if challenge_hint else None
        
        # Create a combined content
        combined_code = '\n\n---\n\n'.join([
            f"```{b['language']}\n{b['code']}\n```" for b in code_blocks
        ])
        
        author = msg.get('author', {})
        
        # Create an entry
        entry = {
            'url': f"discord://message/{msg['id']}",  # Virtual URL for inline
            'url_hash': hashlib.md5(f"inline_{msg['id']}".encode()).hexdigest(),
            'domain': 'discord_inline',
            'discord_message_id': msg['id'],
            'discord_author': author.get('nickname') or author.get('name', 'unknown'),
            'discord_author_id': author.get('id'),
            'discord_timestamp': msg.get('timestamp'),
            'discord_content': content[:500],
            'challenge_hints': [challenge_hint] if challenge_hint else [],
            
            'fetched_content': combined_code,
            'fetched_at': datetime.utcnow(),
            'fetch_status': 'success',
            
            'matched_challenge_id': matched_challenge['_id'] if matched_challenge else None,
            'matched_challenge_name': matched_challenge['name'] if matched_challenge else None,
            'match_confidence': 85 if matched_challenge else None,
            'match_method': 'inline_context' if matched_challenge else None,
            
            'code_blocks': code_blocks,
            'is_inline_solve': True,
            'source_file': json_path,
            'created_at': datetime.utcnow(),
            'updated_at': datetime.utcnow(),
        }
        
        inline_solves.append(entry)
        
        status = f"-> {matched_challenge['name']}" if matched_challenge else "(unmatched)"
        print(f"  [CODE] {len(code_blocks)} blocks from {entry['discord_author']} {status}")
    
    print(f"\n[*] Found {len(inline_solves)} messages with code blocks")
    
    if dry_run:
        print("\n[!] Dry run - not inserting")
        return
    
    # Insert into database
    inserted = 0
    for entry in inline_solves:
        try:
            result = db.pico_writeups.update_one(
                {'url_hash': entry['url_hash']},
                {'$setOnInsert': entry},
                upsert=True
            )
            if result.upserted_id:
                inserted += 1
        except Exception as e:
            print(f"Error: {e}")
    
    print(f"[+] Inserted {inserted} inline solve entries")


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', '-i', default='data/discord/pico_writeups.json')
    parser.add_argument('--dry-run', '-n', action='store_true')
    args = parser.parse_args()
    
    parse_inline_solves(args.input, dry_run=args.dry_run)


if __name__ == '__main__':
    main()
