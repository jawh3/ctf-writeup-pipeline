#!/usr/bin/env python3
"""
Comprehensive GitHub scraper for PicoCTF writeups using GitHub REST API.
Requires a GitHub Personal Access Token for higher rate limits.

To get a token:
1. Go to https://github.com/settings/tokens
2. Generate new token (classic)
3. Select 'public_repo' scope
4. Copy token and set: export GITHUB_TOKEN=your_token_here
"""
import sys
import os
import re
import asyncio
import hashlib
import time
import json
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse, quote
import requests

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.database.connection import get_database

# Rate limiting
REQUESTS_PER_MINUTE = 30  # Conservative for API
REQUEST_DELAY = 60.0 / REQUESTS_PER_MINUTE


class GitHubAPI:
    """GitHub API client with rate limiting."""
    
    def __init__(self, token: str = None):
        self.token = token or os.getenv('GITHUB_TOKEN')
        self.session = requests.Session()
        self.session.headers.update({
            'Accept': 'application/vnd.github.v3+json',
            'User-Agent': 'PicoCTF-Writeup-Scraper/1.0'
        })
        if self.token:
            self.session.headers['Authorization'] = f'token {self.token}'
        
        self.last_request = 0
        self.rate_limit_remaining = 5000
        self.rate_limit_reset = 0
    
    def _rate_limit(self):
        """Implement rate limiting."""
        now = time.time()
        elapsed = now - self.last_request
        if elapsed < REQUEST_DELAY:
            time.sleep(REQUEST_DELAY - elapsed)
        
        # Check if we need to wait for rate limit reset
        if self.rate_limit_remaining < 10:
            wait_time = self.rate_limit_reset - time.time()
            if wait_time > 0:
                print(f"[!] Rate limit low, waiting {wait_time:.0f}s...")
                time.sleep(wait_time + 1)
        
        self.last_request = time.time()
    
    def _update_rate_limit(self, response):
        """Update rate limit info from response."""
        self.rate_limit_remaining = int(response.headers.get('X-RateLimit-Remaining', 5000))
        self.rate_limit_reset = int(response.headers.get('X-RateLimit-Reset', 0))
    
    def search_repos(self, query: str, per_page: int = 100, max_pages: int = 10) -> list[dict]:
        """Search for repositories."""
        all_repos = []
        
        for page in range(1, max_pages + 1):
            self._rate_limit()
            
            url = f"https://api.github.com/search/repositories"
            params = {
                'q': query,
                'per_page': per_page,
                'page': page,
                'sort': 'updated',
                'order': 'desc'
            }
            
            response = self.session.get(url, params=params)
            self._update_rate_limit(response)
            
            if response.status_code == 403:
                print(f"[!] Rate limited on page {page}")
                break
            elif response.status_code != 200:
                print(f"[!] Error {response.status_code}: {response.text[:100]}")
                break
            
            data = response.json()
            items = data.get('items', [])
            
            if not items:
                break
            
            all_repos.extend(items)
            print(f"  Page {page}: {len(items)} repos (total: {data.get('total_count', '?')})")
            
            # Check if we've got all results
            if len(all_repos) >= data.get('total_count', 0):
                break
        
        return all_repos
    
    def get_repo_contents(self, owner: str, repo: str, path: str = '') -> list[dict] | None:
        """Get contents of a repo directory."""
        self._rate_limit()
        
        url = f"https://api.github.com/repos/{owner}/{repo}/contents/{path}"
        response = self.session.get(url)
        self._update_rate_limit(response)
        
        if response.status_code != 200:
            return None
        
        return response.json()
    
    def get_readme(self, owner: str, repo: str) -> str | None:
        """Get README content."""
        self._rate_limit()
        
        url = f"https://api.github.com/repos/{owner}/{repo}/readme"
        response = self.session.get(url)
        self._update_rate_limit(response)
        
        if response.status_code != 200:
            return None
        
        data = response.json()
        content = data.get('content', '')
        encoding = data.get('encoding', '')
        
        if encoding == 'base64':
            import base64
            return base64.b64decode(content).decode('utf-8', errors='ignore')
        
        return content
    
    def get_file_content(self, owner: str, repo: str, path: str) -> str | None:
        """Get file content from repo."""
        self._rate_limit()
        
        # Use raw URL for efficiency
        branches = ['main', 'master']
        for branch in branches:
            url = f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{path}"
            response = self.session.get(url)
            if response.status_code == 200:
                return response.text
        
        return None


def is_writeup_repo(readme: str) -> bool:
    """Check if README indicates this is a writeup repo."""
    if not readme:
        return False
    
    readme_lower = readme.lower()
    
    # Strong indicators
    strong = ['writeup', 'write-up', 'write up', 'solution', 'ctf']
    if any(kw in readme_lower for kw in strong):
        return True
    
    # Check for challenge lists
    if re.search(r'##?\s*(challenges?|problems?)', readme_lower):
        return True
    
    return False


def match_name_to_challenge(name: str, challenges: list[dict]) -> dict | None:
    """Match a directory/file name to a challenge.
    
    Improvements:
    - Comprehensive blocklist of category folder names
    - Minimum name length check
    - Higher confidence required for ambiguous matches
    """
    from rapidfuzz import fuzz, process
    
    # Normalize
    normalized = name.lower().replace('-', ' ').replace('_', ' ').strip()
    
    # Skip if too short (likely not a challenge name)
    if len(normalized) < 3:
        return None
    
    # Comprehensive blocklist of category folders and generic names
    SKIP_NAMES = {
        # Category folders - Reverse Engineering
        'reverse', 'reverse engineering', 'reversing', 'rev',
        # Category folders - Cryptography
        'crypto', 'cryptography', 'crypt',
        # Category folders - Web
        'web', 'web exploitation', 'webex',
        # Category folders - Forensics
        'forensics', 'forensic', 'for',
        # Category folders - Binary/Pwn
        'pwn', 'pwnable', 'binary', 'binary exploitation', 'binex', 'exploitation',
        # Category folders - Misc
        'misc', 'miscellaneous', 'general', 'general skills',
        # Category folders - Other
        'osint', 'stego', 'steganography', 'hardware', 'mobile', 'networking',
        'ppc', 'programming', 'sanity', 'warmup', 'welcome', 'trivia',
        # Generic folder names
        'src', 'lib', 'docs', 'images', 'assets', 'scripts', 'tools',
        'utils', 'common', 'readme', 'license', 'config', 'test', 'tests',
        'solution', 'solutions', 'solve', 'solves', 'writeup', 'writeups',
        'chall', 'challs', 'challenge', 'challenges', 'flag', 'flags',
        'resources', 'files', 'attachments', 'dist', 'build', 'output',
        # Year folders
        '2013', '2014', '2017', '2018', '2019', '2020', '2021', '2022', '2023', '2024', '2025',
        # PicoCTF-specific
        'picoctf', 'pico', 'picogym', 'picomini',
    }
    
    if normalized in SKIP_NAMES:
        return None
    
    # Also skip if name starts with common prefixes
    skip_prefixes = ('picoctf', 'pico ', 'ctf', 'part ', 'level ')
    if any(normalized.startswith(prefix) for prefix in skip_prefixes):
        # Unless it's an exact match to a challenge
        exact_match = None
        for c in challenges:
            if c['name'].lower() == normalized:
                exact_match = c
                break
        if not exact_match:
            return None
    
    challenge_names = [c['name'].lower() for c in challenges]
    
    # Exact match first (always accept)
    for c in challenges:
        if c['name'].lower() == normalized:
            return c
    
    # Fuzzy match with adaptive threshold
    # Short names require higher confidence to avoid false positives
    min_threshold = 90 if len(normalized) < 6 else 85
    
    results = process.extractOne(normalized, challenge_names, scorer=fuzz.token_set_ratio)
    if results and results[1] >= min_threshold:
        for c in challenges:
            if c['name'].lower() == results[0]:
                return c
    
    return None


def scan_repo_for_challenges(api: GitHubAPI, owner: str, repo: str, 
                              challenges: list[dict], path: str = '') -> list[dict]:
    """Recursively scan repo for challenge writeups."""
    
    contents = api.get_repo_contents(owner, repo, path)
    if not contents:
        return []
    
    if not isinstance(contents, list):
        return []
    
    writeups = []
    
    for item in contents:
        item_name = item.get('name', '')
        item_type = item.get('type', '')
        item_path = item.get('path', '')
        
        if item_type == 'dir':
            # Try to match directory name to challenge
            matched = match_name_to_challenge(item_name, challenges)
            
            if matched:
                # Found a challenge directory - get its README
                readme = api.get_file_content(owner, repo, f"{item_path}/README.md")
                if not readme:
                    readme = api.get_file_content(owner, repo, f"{item_path}/writeup.md")
                
                writeup_url = f"https://github.com/{owner}/{repo}/tree/main/{item_path}"
                
                writeups.append({
                    'url': writeup_url,
                    'url_hash': hashlib.md5(writeup_url.encode()).hexdigest(),
                    'domain': 'github.com',
                    'parent_repo_url': f"https://github.com/{owner}/{repo}",
                    'source': 'github_api_scan',
                    'fetched_content': readme,
                    'fetched_at': datetime.utcnow() if readme else None,
                    'fetch_status': 'success' if readme else 'pending',
                    'matched_challenge_id': matched['_id'],
                    'matched_challenge_name': matched['name'],
                    'match_confidence': 90,
                    'match_method': 'github_api_scan',
                    'created_at': datetime.utcnow(),
                    'updated_at': datetime.utcnow(),
                })
            else:
                # Check if this might be a category folder (forensics, crypto, etc)
                category_names = ['forensics', 'crypto', 'cryptography', 'web', 'pwn', 
                                 'binary', 'reverse', 'rev', 'misc', 'general']
                if item_name.lower() in category_names:
                    # Recursively scan this category folder
                    writeups.extend(scan_repo_for_challenges(api, owner, repo, challenges, item_path))
    
    return writeups


def main(
    queries: list[str] = None,
    max_repos: int = 500,
    dry_run: bool = False
):
    """Main scraper."""
    
    if queries is None:
        queries = [
            'picoctf writeup',
            'picoctf solutions',
            'picoctf 2024',
            'picoctf 2023', 
            'picoctf 2022',
            'picoctf 2021',
            'picoctf 2020',
            'picoctf 2019',
            'picoCTF',
        ]
    
    # Check for token
    token = os.getenv('GITHUB_TOKEN')
    if token:
        print(f"[+] Using GitHub token (higher rate limits)")
    else:
        print("[!] No GITHUB_TOKEN found - will hit rate limits quickly")
        print("    Set: export GITHUB_TOKEN=your_token_here")
    
    api = GitHubAPI(token)
    db = get_database()
    
    # Create indexes
    db.pico_github_repos.create_index('full_name', unique=True, sparse=True)
    
    # Load challenges
    challenges = list(db.pico_challenges.find({}, {'name': 1, 'category': 1, '_id': 1}))
    print(f"[*] Loaded {len(challenges)} challenges")
    
    # Collect repos from all queries
    all_repos = {}
    
    for query in queries:
        print(f"\n[*] Searching: {query}")
        repos = api.search_repos(query, per_page=100, max_pages=10)
        
        for repo in repos:
            full_name = repo.get('full_name', '')
            if full_name and full_name not in all_repos:
                all_repos[full_name] = repo
        
        print(f"    Total unique repos: {len(all_repos)}")
        
        if len(all_repos) >= max_repos:
            print(f"[!] Reached max repos limit ({max_repos})")
            break
    
    print(f"\n[*] Found {len(all_repos)} unique repos total")
    
    if dry_run:
        print("\n[!] Dry run - showing first 30 repos:")
        for name in list(all_repos.keys())[:30]:
            print(f"  {name}")
        return
    
    # Process repos
    all_writeups = []
    processed = 0
    skipped_existing = 0
    
    for full_name, repo_data in all_repos.items():
        # Check if already processed
        existing = db.pico_github_repos.find_one({'full_name': full_name})
        if existing:
            skipped_existing += 1
            continue
        
        processed += 1
        owner, repo = full_name.split('/')
        
        print(f"\n[{processed}/{len(all_repos) - skipped_existing}] {full_name}")
        
        # Get README to check if it's a writeup repo
        readme = api.get_readme(owner, repo)
        is_writeup = is_writeup_repo(readme)
        
        # Save repo info
        db.pico_github_repos.update_one(
            {'full_name': full_name},
            {'$setOnInsert': {
                'full_name': full_name,
                'url': repo_data.get('html_url', ''),
                'owner': owner,
                'repo': repo,
                'description': repo_data.get('description', ''),
                'is_writeup_repo': is_writeup,
                'stars': repo_data.get('stargazers_count', 0),
                'updated_at': repo_data.get('updated_at', ''),
                'scraped_at': datetime.utcnow()
            }},
            upsert=True
        )
        
        if not is_writeup:
            print(f"  [SKIP] Not a writeup repo")
            continue
        
        print(f"  [+] Writeup repo - scanning for challenges...")
        
        # Scan for challenge directories
        writeups = scan_repo_for_challenges(api, owner, repo, challenges)
        
        if writeups:
            print(f"  [+] Found {len(writeups)} challenge writeups")
            all_writeups.extend(writeups)
        
        # Rate limit check
        if api.rate_limit_remaining < 50:
            print(f"\n[!] Rate limit low ({api.rate_limit_remaining}), stopping...")
            break
    
    # Insert writeups
    if all_writeups:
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
        
        print(f"\n[+] Inserted {inserted} new writeups")
    
    # Summary
    print("\n=== Summary ===")
    print(f"Queries run: {len(queries)}")
    print(f"Unique repos found: {len(all_repos)}")
    print(f"Repos processed: {processed}")
    print(f"Skipped (already processed): {skipped_existing}")
    print(f"Writeups extracted: {len(all_writeups)}")
    print(f"API rate limit remaining: {api.rate_limit_remaining}")


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--query', '-q', action='append', 
                       help='Search query (can specify multiple)')
    parser.add_argument('--max-repos', '-m', type=int, default=500)
    parser.add_argument('--dry-run', '-n', action='store_true')
    
    args = parser.parse_args()
    main(queries=args.query, max_repos=args.max_repos, dry_run=args.dry_run)
