#!/usr/bin/env python3
"""
Deep parser for missed writeup repos.
Uses multiple strategies to extract challenge writeups from repos that
were identified as writeup repos but yielded no challenge matches.

Strategies:
1. Parse README content for challenge name mentions
2. Parse file names as challenge hints
3. Recursive folder scanning for nested structures
4. Look for flag patterns to validate writeup content
"""
import sys
import re
import hashlib
import time
import os
from datetime import datetime
from pathlib import Path
from typing import Optional
import requests

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.database.connection import get_database

# Rate limiting
REQUESTS_PER_MINUTE = 30
REQUEST_DELAY = 60.0 / REQUESTS_PER_MINUTE


class GitHubAPI:
    """Simple GitHub API client."""
    
    def __init__(self, token: str = None):
        self.token = token or os.getenv('GITHUB_TOKEN')
        self.session = requests.Session()
        self.session.headers.update({
            'Accept': 'application/vnd.github.v3+json',
            'User-Agent': 'PicoCTF-Deep-Parser/1.0'
        })
        if self.token:
            self.session.headers['Authorization'] = f'token {self.token}'
        
        self.last_request = 0
        self.rate_limit_remaining = 5000
    
    def _rate_limit(self):
        now = time.time()
        elapsed = now - self.last_request
        if elapsed < REQUEST_DELAY:
            time.sleep(REQUEST_DELAY - elapsed)
        self.last_request = time.time()
    
    def _update_rate_limit(self, response):
        self.rate_limit_remaining = int(response.headers.get('X-RateLimit-Remaining', 5000))
    
    def get(self, url: str) -> Optional[requests.Response]:
        self._rate_limit()
        try:
            response = self.session.get(url)
            self._update_rate_limit(response)
            return response
        except Exception as e:
            print(f"      Error: {e}")
            return None
    
    def get_contents(self, owner: str, repo: str, path: str = '') -> Optional[list]:
        url = f"https://api.github.com/repos/{owner}/{repo}/contents/{path}"
        response = self.get(url)
        if response and response.status_code == 200:
            return response.json()
        return None
    
    def get_raw_file(self, owner: str, repo: str, path: str, branch: str = 'main') -> Optional[str]:
        url = f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{path}"
        response = self.get(url)
        if response and response.status_code == 200:
            return response.text
        # Try master branch
        url = url.replace('/main/', '/master/')
        response = self.get(url)
        if response and response.status_code == 200:
            return response.text
        return None


# Category folder names to skip
CATEGORY_FOLDERS = {
    'reverse', 'reverse_engineering', 'reverse-engineering', 'reversing', 'rev',
    'crypto', 'cryptography', 'web', 'web_exploitation', 'web-exploitation',
    'forensics', 'forensic', 'pwn', 'pwnable', 'binary', 'binary_exploitation',
    'misc', 'miscellaneous', 'general', 'general_skills', 'osint', 'stego',
    'steganography', 'hardware', 'mobile', 'networking', 'ppc', 'programming',
    'warmup', 'welcome', 'sanity', 'trivia'
}


def extract_challenge_names_from_text(text: str, challenges: list[dict]) -> list[tuple]:
    """
    Extract challenge name mentions from text content.
    Returns list of (challenge, confidence, method) tuples.
    """
    if not text:
        return []
    
    found = []
    text_lower = text.lower()
    
    for challenge in challenges:
        name = challenge['name']
        name_lower = name.lower()
        
        # Skip very short names (too many false positives)
        if len(name) < 4:
            continue
        
        # Check for exact match (case insensitive)
        if name_lower in text_lower:
            # Verify it's not part of a longer word
            pattern = rf'\b{re.escape(name_lower)}\b'
            if re.search(pattern, text_lower, re.IGNORECASE):
                found.append((challenge, 95, 'exact_in_readme'))
                continue
        
        # Check for markdown header match: ## Challenge Name
        header_pattern = rf'^#+\s*{re.escape(name_lower)}\s*$'
        if re.search(header_pattern, text_lower, re.MULTILINE | re.IGNORECASE):
            found.append((challenge, 98, 'header_match'))
            continue
    
    return found


def extract_challenge_from_filename(filename: str, challenges: list[dict]) -> Optional[tuple]:
    """
    Try to match a filename to a challenge.
    Returns (challenge, confidence, method) or None.
    """
    from rapidfuzz import fuzz, process
    
    # Remove extension and normalize
    name = Path(filename).stem
    normalized = name.lower().replace('-', ' ').replace('_', ' ').strip()
    
    # Skip if too short or generic
    if len(normalized) < 4:
        return None
    
    skip_names = {'solve', 'solution', 'exploit', 'flag', 'main', 'script',
                  'readme', 'writeup', 'notes', 'test', 'chall'}
    if normalized in skip_names:
        return None
    
    # Exact match
    for c in challenges:
        if c['name'].lower() == normalized:
            return (c, 95, 'filename_exact')
    
    # Fuzzy match
    challenge_names = [c['name'].lower() for c in challenges]
    results = process.extractOne(normalized, challenge_names, scorer=fuzz.token_set_ratio)
    if results and results[1] >= 88:
        for c in challenges:
            if c['name'].lower() == results[0]:
                return (c, results[1], 'filename_fuzzy')
    
    return None


def has_flag_pattern(text: str) -> bool:
    """Check if text contains a CTF flag pattern."""
    if not text:
        return False
    
    patterns = [
        r'picoCTF\{[^}]+\}',
        r'pico\{[^}]+\}',
        r'flag\{[^}]+\}',
        r'CTF\{[^}]+\}',
    ]
    
    for pattern in patterns:
        if re.search(pattern, text, re.IGNORECASE):
            return True
    return False


def scan_repo_deep(api: GitHubAPI, owner: str, repo: str, challenges: list[dict], 
                   max_depth: int = 3) -> list[dict]:
    """
    Deep scan a repo for challenge writeups.
    Uses multiple strategies and recursive scanning.
    """
    writeups = []
    
    def scan_directory(path: str, depth: int = 0):
        if depth > max_depth:
            return
        
        contents = api.get_contents(owner, repo, path)
        if not contents or not isinstance(contents, list):
            return
        
        # First pass: collect all files and directories
        dirs = []
        files = []
        
        for item in contents:
            name = item.get('name', '')
            item_type = item.get('type', '')
            item_path = item.get('path', '')
            
            if item_type == 'dir':
                dirs.append((name, item_path))
            elif item_type == 'file':
                files.append((name, item_path))
        
        # Strategy 1: Check for challenge-named directories
        for dir_name, dir_path in dirs:
            dir_normalized = dir_name.lower().replace('-', ' ').replace('_', ' ')
            
            # Skip category folders but scan inside them
            if dir_normalized in CATEGORY_FOLDERS:
                scan_directory(dir_path, depth + 1)
                continue
            
            # Skip year folders but scan inside them
            if dir_normalized.isdigit() and len(dir_normalized) == 4:
                scan_directory(dir_path, depth + 1)
                continue
            
            # Try to match directory name to challenge
            match = extract_challenge_from_filename(dir_name, challenges)
            if match:
                challenge, confidence, method = match
                
                # Fetch README from this directory
                readme_content = api.get_raw_file(owner, repo, f"{dir_path}/README.md")
                if not readme_content:
                    readme_content = api.get_raw_file(owner, repo, f"{dir_path}/writeup.md")
                
                writeup_url = f"https://github.com/{owner}/{repo}/tree/main/{dir_path}"
                
                writeups.append({
                    'url': writeup_url,
                    'url_hash': hashlib.md5(writeup_url.encode()).hexdigest(),
                    'domain': 'github.com',
                    'parent_repo_url': f"https://github.com/{owner}/{repo}",
                    'source': 'deep_parser',
                    'fetched_content': readme_content,
                    'fetched_at': datetime.utcnow() if readme_content else None,
                    'fetch_status': 'success' if readme_content else 'pending',
                    'matched_challenge_id': challenge['_id'],
                    'matched_challenge_name': challenge['name'],
                    'match_confidence': confidence,
                    'match_method': f'deep_{method}',
                    'has_flag': has_flag_pattern(readme_content) if readme_content else False,
                    'created_at': datetime.utcnow(),
                    'updated_at': datetime.utcnow(),
                })
        
        # Strategy 2: Check file names for challenge matches
        for file_name, file_path in files:
            if not file_name.endswith(('.md', '.txt', '.py', '.sh')):
                continue
            
            match = extract_challenge_from_filename(file_name, challenges)
            if match:
                challenge, confidence, method = match
                
                # Fetch file content
                file_content = api.get_raw_file(owner, repo, file_path)
                
                writeup_url = f"https://github.com/{owner}/{repo}/blob/main/{file_path}"
                
                writeups.append({
                    'url': writeup_url,
                    'url_hash': hashlib.md5(writeup_url.encode()).hexdigest(),
                    'domain': 'github.com',
                    'parent_repo_url': f"https://github.com/{owner}/{repo}",
                    'source': 'deep_parser',
                    'fetched_content': file_content,
                    'fetched_at': datetime.utcnow() if file_content else None,
                    'fetch_status': 'success' if file_content else 'pending',
                    'matched_challenge_id': challenge['_id'],
                    'matched_challenge_name': challenge['name'],
                    'match_confidence': confidence,
                    'match_method': f'deep_{method}',
                    'content_type': 'script' if file_name.endswith(('.py', '.sh')) else 'writeup',
                    'has_flag': has_flag_pattern(file_content) if file_content else False,
                    'created_at': datetime.utcnow(),
                    'updated_at': datetime.utcnow(),
                })
        
        # Strategy 3: Parse README for challenge mentions
        for file_name, file_path in files:
            if file_name.lower() in ('readme.md', 'writeup.md', 'writeups.md'):
                readme_content = api.get_raw_file(owner, repo, file_path)
                if readme_content:
                    found = extract_challenge_names_from_text(readme_content, challenges)
                    for challenge, confidence, method in found:
                        # Check if we already have this challenge from this repo
                        existing = any(
                            w['matched_challenge_id'] == challenge['_id'] 
                            for w in writeups
                        )
                        if not existing:
                            writeup_url = f"https://github.com/{owner}/{repo}/blob/main/{file_path}#challenge-{challenge['name'].replace(' ', '-').lower()}"
                            
                            writeups.append({
                                'url': writeup_url,
                                'url_hash': hashlib.md5(writeup_url.encode()).hexdigest(),
                                'domain': 'github.com',
                                'parent_repo_url': f"https://github.com/{owner}/{repo}",
                                'source': 'deep_parser',
                                'fetched_content': readme_content,
                                'fetched_at': datetime.utcnow(),
                                'fetch_status': 'success',
                                'matched_challenge_id': challenge['_id'],
                                'matched_challenge_name': challenge['name'],
                                'match_confidence': confidence,
                                'match_method': f'deep_{method}',
                                'has_flag': has_flag_pattern(readme_content),
                                'created_at': datetime.utcnow(),
                                'updated_at': datetime.utcnow(),
                            })
    
    scan_directory('')
    return writeups


def main(dry_run: bool = False, limit: int = None):
    """Process missed writeup repos."""
    
    token = os.getenv('GITHUB_TOKEN')
    if not token:
        print("[!] Warning: No GITHUB_TOKEN - will hit rate limits")
    
    db = get_database()
    api = GitHubAPI(token)
    
    # Load challenges
    challenges = list(db.pico_challenges.find({}, {'name': 1, 'category': 1, '_id': 1}))
    print(f"[*] Loaded {len(challenges)} challenges")
    
    # Find repos that were marked as writeup repos but have no extractions
    repos_with_writeups = set(
        db.pico_writeups.distinct('parent_repo_url', {
            'parent_repo_url': {'$ne': None, '$exists': True}
        })
    )
    
    missed_repos = list(db.pico_github_repos.find({
        'is_writeup_repo': True,
        'url': {'$nin': list(repos_with_writeups)}
    }))
    
    print(f"[*] Found {len(missed_repos)} missed repos to re-parse")
    
    if limit:
        missed_repos = missed_repos[:limit]
        print(f"[*] Limited to {limit} repos")
    
    all_writeups = []
    processed = 0
    
    for repo in missed_repos:
        processed += 1
        full_name = repo.get('full_name', '')
        
        if not full_name or '/' not in full_name:
            continue
        
        owner, repo_name = full_name.split('/', 1)
        
        print(f"\n[{processed}/{len(missed_repos)}] {full_name}")
        
        writeups = scan_repo_deep(api, owner, repo_name, challenges)
        
        if writeups:
            print(f"   [+] Found {len(writeups)} challenge writeups")
            all_writeups.extend(writeups)
        else:
            print(f"   [-] No matches")
        
        # Check rate limit
        if api.rate_limit_remaining < 100:
            print(f"\n[!] Rate limit low ({api.rate_limit_remaining}), stopping")
            break
    
    print(f"\n[*] Total writeups found: {len(all_writeups)}")
    
    if dry_run:
        print("[!] Dry run - not inserting")
        return
    
    # Insert writeups
    inserted = 0
    for writeup in all_writeups:
        try:
            result = db.pico_writeups.update_one(
                {'url_hash': writeup['url_hash']},
                {'$setOnInsert': writeup},
                upsert=True
            )
            if result.upserted_id:
                inserted += 1
        except Exception as e:
            print(f"Error: {e}")
    
    print(f"[+] Inserted {inserted} new writeups")


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--dry-run', '-n', action='store_true')
    parser.add_argument('--limit', '-l', type=int)
    args = parser.parse_args()
    
    main(dry_run=args.dry_run, limit=args.limit)
