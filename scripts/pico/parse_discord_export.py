#!/usr/bin/env python3
"""
Parse Discord export JSON and extract writeup links.
Creates entries in the pico_writeups collection.
"""
import json
import re
import hashlib
from datetime import datetime
from urllib.parse import urlparse
from pathlib import Path
from typing import Optional
import sys

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.database.connection import get_database


# Domains that likely contain writeups
WRITEUP_DOMAINS = {
    # Code hosting
    'github.com', 'gist.github.com', 'gitlab.com', 'bitbucket.org',
    # Blogging platforms
    'medium.com', 'dev.to', 'hashnode.dev', 'substack.com',
    # Documentation/notes
    'hackmd.io', 'notion.so', 'notion.site', 'gitbook.io',
    # Video platforms
    'youtube.com', 'www.youtube.com', 'youtu.be',
    # CTF-specific
    'ctftime.org', 'infosecwriteups.com',
    # Personal blogs (will also catch *.github.io)
}

# Domains to skip (not writeups)
SKIP_DOMAINS = {
    'discord.com', 'discordapp.com', 'cdn.discordapp.com',
    'picoctf.org', 'play.picoctf.org',
    '0.0.0.0', 'localhost', '127.0.0.1',
    'twitter.com', 'x.com',
    'imgur.com', 'i.imgur.com',
    'tenor.com', 'giphy.com',
    'cdn.jsdelivr.net',
}

# Patterns that indicate skip even if domain matches
SKIP_PATTERNS = [
    r'requestbin\.net',
    r'webhook\.site',
    r'burpcollaborator\.net',
    r'ngrok\.io',
    r'oast\.fun',
]

URL_PATTERN = re.compile(r'https?://[^\s<>"\\)\]]+')


def is_writeup_url(url: str) -> bool:
    """Determine if a URL is likely a writeup."""
    try:
        parsed = urlparse(url)
        domain = parsed.netloc.lower()
        
        # Check skip patterns
        for pattern in SKIP_PATTERNS:
            if re.search(pattern, url, re.I):
                return False
        
        # Check skip domains
        if domain in SKIP_DOMAINS:
            return False
        for skip in SKIP_DOMAINS:
            if domain.endswith('.' + skip):
                return False
        
        # GitHub CDN files aren't writeups
        if 'raw.githubusercontent.com' in domain:
            return False
            
        # Check for known writeup domains
        if domain in WRITEUP_DOMAINS:
            return True
        for wd in WRITEUP_DOMAINS:
            if domain.endswith('.' + wd):
                return True
        
        # Accept *.github.io (personal sites)
        if domain.endswith('.github.io'):
            return True
            
        # Accept anything with 'blog', 'writeup', 'ctf' in domain
        if any(kw in domain for kw in ['blog', 'writeup', 'ctf']):
            return True
        
        # Accept .dev, .blog, .io domains (likely dev blogs)
        if domain.endswith(('.dev', '.blog')):
            return True
            
        return False
    except Exception:
        return False


def extract_challenge_hints(content: str) -> list[str]:
    """Extract potential challenge names from message content."""
    hints = []
    
    # Look for quoted text
    quoted = re.findall(r'["\']([^"\']+)["\']', content)
    hints.extend(quoted)
    
    # Look for backticked text
    backticked = re.findall(r'`([^`]+)`', content)
    hints.extend(backticked)
    
    # Look for challenge-name-like patterns
    # e.g., "solve Forensics: XYZ" or "writeup for ABC"
    for pattern in [
        r'(?:writeup|solution|solve[ds]?)\s+(?:for\s+)?[:\-]?\s*(\w[\w\s\-]+)',
        r'(\w[\w\s\-]+)\s+(?:writeup|solution|challenge)',
    ]:
        matches = re.findall(pattern, content, re.I)
        hints.extend(matches)
    
    # Clean up hints
    cleaned = []
    for hint in hints:
        hint = hint.strip()
        if len(hint) > 3 and len(hint) < 100:
            cleaned.append(hint)
    
    return list(set(cleaned))


def create_writeup_entry(
    url: str,
    message: dict,
    source_file: str
) -> dict:
    """Create a writeup document from a Discord message."""
    
    content = message.get('content', '')
    author = message.get('author', {})
    
    return {
        'url': url.rstrip('.,;:'),
        'url_hash': hashlib.md5(url.encode()).hexdigest(),
        'domain': urlparse(url).netloc,
        
        # Discord source info
        'discord_message_id': message['id'],
        'discord_author': author.get('nickname') or author.get('name', 'unknown'),
        'discord_author_id': author.get('id'),
        'discord_timestamp': message.get('timestamp'),
        'discord_content': content[:500],  # First 500 chars for context
        
        # Challenge matching hints
        'challenge_hints': extract_challenge_hints(content),
        
        # To be filled by fetcher
        'fetched_content': None,
        'fetched_at': None,
        'fetch_status': 'pending',  # pending, success, failed, skipped
        'fetch_error': None,
        
        # To be filled by matcher
        'matched_challenge_id': None,
        'matched_challenge_name': None,
        'match_confidence': None,
        'match_method': None,
        
        # Metadata
        'source_file': source_file,
        'created_at': datetime.utcnow(),
        'updated_at': datetime.utcnow(),
    }


def parse_discord_export(
    json_path: str,
    dry_run: bool = False
) -> dict:
    """Parse Discord export and insert writeups into database."""
    
    print(f"[*] Loading {json_path}...")
    with open(json_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    messages = data.get('messages', [])
    print(f"[*] Found {len(messages)} messages")
    
    # Extract writeup URLs
    writeups = []
    seen_urls = set()
    
    for msg in messages:
        content = msg.get('content', '')
        urls = URL_PATTERN.findall(content)
        
        for url in urls:
            url = url.rstrip('.,;:)]\'"')
            
            if not is_writeup_url(url):
                continue
                
            if url in seen_urls:
                continue
            seen_urls.add(url)
            
            entry = create_writeup_entry(url, msg, json_path)
            writeups.append(entry)
    
    print(f"[*] Extracted {len(writeups)} unique writeup URLs")
    
    # Domain breakdown
    domains = {}
    for w in writeups:
        domain = w['domain']
        domains[domain] = domains.get(domain, 0) + 1
    
    print("\n[*] Domain breakdown:")
    for domain, count in sorted(domains.items(), key=lambda x: -x[1])[:15]:
        print(f"    {domain}: {count}")
    
    if dry_run:
        print("\n[!] Dry run - not inserting into database")
        print("\n[*] Sample entries:")
        for w in writeups[:5]:
            print(f"    URL: {w['url'][:70]}")
            print(f"    Author: {w['discord_author']}")
            print(f"    Hints: {w['challenge_hints'][:3]}")
            print()
        return {'extracted': len(writeups), 'inserted': 0}
    
    # Insert into database
    print("\n[*] Inserting into pico_writeups collection...")
    db = get_database()
    collection = db['pico_writeups']
    
    # Create unique index on url_hash
    collection.create_index('url_hash', unique=True)
    collection.create_index('fetch_status')
    collection.create_index('matched_challenge_id')
    
    inserted = 0
    skipped = 0
    
    for entry in writeups:
        try:
            collection.update_one(
                {'url_hash': entry['url_hash']},
                {'$setOnInsert': entry},
                upsert=True
            )
            inserted += 1
        except Exception as e:
            print(f"[!] Error inserting {entry['url']}: {e}")
            skipped += 1
    
    print(f"[+] Inserted/updated {inserted} entries, skipped {skipped}")
    
    return {'extracted': len(writeups), 'inserted': inserted, 'skipped': skipped}


def main():
    import argparse
    parser = argparse.ArgumentParser(description='Parse Discord export for writeup URLs')
    parser.add_argument('--input', '-i', 
                       default='data/discord/pico_writeups.json',
                       help='Path to Discord export JSON')
    parser.add_argument('--dry-run', '-n', action='store_true',
                       help='Parse only, do not insert into database')
    
    args = parser.parse_args()
    
    if not Path(args.input).exists():
        print(f"[!] File not found: {args.input}")
        sys.exit(1)
    
    result = parse_discord_export(args.input, dry_run=args.dry_run)
    print(f"\n[+] Done! Extracted: {result['extracted']}")


if __name__ == '__main__':
    main()
