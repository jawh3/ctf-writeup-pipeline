#!/usr/bin/env python3
"""
Scan GitHub repos for multi-challenge writeups.
For repos that are directories (not single files), scan their contents
and create multiple writeup entries for each challenge found.
"""
import sys
import re
import asyncio
import hashlib
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse
import json

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from playwright.async_api import async_playwright
from src.database.connection import get_database

TIMEOUT_MS = 30000


def extract_repo_info(url: str) -> dict | None:
    """Extract owner/repo from GitHub URL."""
    parsed = urlparse(url)
    if 'github.com' not in parsed.netloc:
        return None
    
    path_parts = parsed.path.strip('/').split('/')
    if len(path_parts) < 2:
        return None
    
    owner = path_parts[0]
    repo = path_parts[1]
    
    # Get subpath if present
    subpath = ''
    if len(path_parts) > 3 and path_parts[2] in ('tree', 'blob'):
        # Skip branch name (path_parts[3]), get rest
        subpath = '/'.join(path_parts[4:]) if len(path_parts) > 4 else ''
    
    return {
        'owner': owner,
        'repo': repo,
        'subpath': subpath,
        'url': url
    }


async def get_github_tree(context, owner: str, repo: str, subpath: str = '', branch: str = 'main') -> list[dict]:
    """Fetch GitHub repo tree structure using API."""
    
    # Try GitHub API first (faster, more reliable)
    api_url = f"https://api.github.com/repos/{owner}/{repo}/contents/{subpath}?ref={branch}"
    
    page = await context.new_page()
    try:
        response = await page.goto(api_url, timeout=TIMEOUT_MS)
        
        if response.status == 404 and branch == 'main':
            # Try master branch
            api_url = api_url.replace('ref=main', 'ref=master')
            response = await page.goto(api_url, timeout=TIMEOUT_MS)
        
        if response.status != 200:
            print(f"    [!] API returned {response.status}")
            return []
        
        content = await page.evaluate("document.body.innerText")
        data = json.loads(content)
        
        if not isinstance(data, list):
            return []
        
        return data
        
    except Exception as e:
        print(f"    [!] Error fetching tree: {e}")
        return []
    finally:
        await page.close()


async def fetch_readme_content(context, owner: str, repo: str, path: str, branch: str = 'main') -> str | None:
    """Fetch README content from a directory."""
    
    # Try common README names
    readme_names = ['README.md', 'readme.md', 'README.txt', 'readme.txt', 'WRITEUP.md', 'writeup.md']
    
    for readme in readme_names:
        raw_url = f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{path}/{readme}"
        
        page = await context.new_page()
        try:
            response = await page.goto(raw_url, timeout=10000)
            if response.status == 200:
                content = await page.evaluate("document.body.innerText")
                if len(content) > 50:
                    return content
        except:
            pass
        finally:
            await page.close()
        
        # Try master if main failed
        if branch == 'main':
            raw_url = raw_url.replace('/main/', '/master/')
            page = await context.new_page()
            try:
                response = await page.goto(raw_url, timeout=10000)
                if response.status == 200:
                    content = await page.evaluate("document.body.innerText")
                    if len(content) > 50:
                        return content
            except:
                pass
            finally:
                await page.close()
    
    return None


def match_dir_to_challenge(dir_name: str, challenges: list[dict]) -> dict | None:
    """Try to match a directory name to a challenge."""
    from rapidfuzz import fuzz, process
    
    # Normalize directory name
    normalized = dir_name.lower().replace('-', ' ').replace('_', ' ')
    
    # Build lookup
    challenge_names = [(c['name'], c) for c in challenges]
    name_list = [c['name'].lower() for c in challenges]
    
    # Find best match
    results = process.extractOne(normalized, name_list, scorer=fuzz.token_set_ratio)
    if results and results[1] >= 80:
        matched_name = results[0]
        for name, challenge in challenge_names:
            if name.lower() == matched_name:
                return challenge
    
    return None


async def scan_repo(context, repo_info: dict, challenges: list[dict], db) -> list[dict]:
    """Scan a repo for challenge directories."""
    
    owner = repo_info['owner']
    repo = repo_info['repo']
    subpath = repo_info['subpath']
    base_url = repo_info['url']
    
    print(f"\n[*] Scanning {owner}/{repo}/{subpath}")
    
    # Get top-level contents
    contents = await get_github_tree(context, owner, repo, subpath)
    
    if not contents:
        print("    No contents found")
        return []
    
    # Filter directories
    dirs = [item for item in contents if item.get('type') == 'dir']
    print(f"    Found {len(dirs)} directories")
    
    found_writeups = []
    
    for dir_item in dirs:
        dir_name = dir_item['name']
        dir_path = dir_item['path']
        
        # Try to match to a challenge
        matched_challenge = match_dir_to_challenge(dir_name, challenges)
        
        if matched_challenge:
            # Found a match! Fetch README if possible
            readme_content = await fetch_readme_content(context, owner, repo, dir_path)
            
            writeup_url = f"https://github.com/{owner}/{repo}/tree/main/{dir_path}"
            
            writeup = {
                'url': writeup_url,
                'url_hash': hashlib.md5(writeup_url.encode()).hexdigest(),
                'domain': 'github.com',
                'parent_repo_url': base_url,
                'discord_message_id': None,  # From repo scan
                'discord_author': None,
                'discord_content': None,
                'challenge_hints': [dir_name],
                'fetched_content': readme_content,
                'fetched_at': datetime.utcnow() if readme_content else None,
                'fetch_status': 'success' if readme_content else 'pending',
                'matched_challenge_id': matched_challenge['_id'],
                'matched_challenge_name': matched_challenge['name'],
                'match_confidence': 85,
                'match_method': 'repo_scan',
                'source_file': 'repo_scan',
                'created_at': datetime.utcnow(),
                'updated_at': datetime.utcnow(),
            }
            
            found_writeups.append(writeup)
            print(f"    [MATCH] {dir_name} -> {matched_challenge['name']}")
    
    return found_writeups


async def main(dry_run: bool = False, limit: int = None):
    """Scan multi-challenge repos."""
    
    db = get_database()
    
    # Get all challenges
    challenges = list(db.pico_challenges.find({}, {'name': 1, 'category': 1, '_id': 1}))
    print(f"[*] Loaded {len(challenges)} challenges")
    
    # Find GitHub repo URLs (not blob/single files)
    query = {
        'domain': 'github.com',
        'url': {'$not': {'$regex': '/blob/'}},
        'fetch_status': 'success'
    }
    
    repo_urls = list(db.pico_writeups.find(query))
    print(f"[*] Found {len(repo_urls)} GitHub repo URLs to scan")
    
    if limit:
        repo_urls = repo_urls[:limit]
    
    all_new_writeups = []
    
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (compatible; WriteupScanner/1.0)"
        )
        
        for wu in repo_urls:
            repo_info = extract_repo_info(wu['url'])
            if not repo_info:
                continue
            
            new_writeups = await scan_repo(context, repo_info, challenges, db)
            all_new_writeups.extend(new_writeups)
        
        await browser.close()
    
    print(f"\n[*] Found {len(all_new_writeups)} additional challenge writeups")
    
    if dry_run:
        print("[!] Dry run - not inserting")
        return
    
    # Insert new writeups (skip duplicates)
    inserted = 0
    for writeup in all_new_writeups:
        try:
            result = db.pico_writeups.update_one(
                {'url_hash': writeup['url_hash']},
                {'$setOnInsert': writeup},
                upsert=True
            )
            if result.upserted_id:
                inserted += 1
        except Exception as e:
            print(f"Error inserting: {e}")
    
    print(f"[+] Inserted {inserted} new writeups")


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--dry-run', '-n', action='store_true')
    parser.add_argument('--limit', '-l', type=int)
    args = parser.parse_args()
    
    asyncio.run(main(dry_run=args.dry_run, limit=args.limit))
