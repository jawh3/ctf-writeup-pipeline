#!/usr/bin/env python3
"""
Scrape GitHub search results for PicoCTF writeup repositories.
Uses Playwright to handle JavaScript rendering and pagination.
"""
import sys
import re
import asyncio
import hashlib
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse, urlencode
import json

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from playwright.async_api import async_playwright
from src.database.connection import get_database

TIMEOUT_MS = 30000
BASE_SEARCH_URL = "https://github.com/search"


async def scrape_search_page(page, query: str, page_num: int = 1) -> list[dict]:
    """Scrape a single page of GitHub search results."""
    
    params = {
        'q': query,
        'type': 'repositories',
        'p': page_num
    }
    url = f"{BASE_SEARCH_URL}?{urlencode(params)}"
    
    print(f"  [*] Fetching page {page_num}: {url}")
    
    await page.goto(url, timeout=TIMEOUT_MS, wait_until='domcontentloaded')
    await page.wait_for_timeout(2000)  # Wait for JS
    
    # Extract repo links
    repos = []
    
    # Try to find repo links - GitHub search uses various selectors
    selectors = [
        'a[data-testid="results-list"] a[href*="/"]',  # New UI
        '.repo-list-item h3 a',  # Classic UI
        'div[data-testid="results-list"] a[href^="/"]',  # Alt new UI
        '.search-title a',  # Another variant
    ]
    
    # Try JavaScript extraction which is more reliable
    repo_data = await page.evaluate('''() => {
        const repos = [];
        
        // Find all links that look like repo links
        const links = document.querySelectorAll('a[href]');
        for (const link of links) {
            const href = link.getAttribute('href');
            // Match pattern: /owner/repo (exactly 2 parts, no blob/tree/etc)
            if (href && href.match(/^\\/[^\\/]+\\/[^\\/]+$/)) {
                // Skip topics, orgs, users pages, etc
                if (href.startsWith('/topics/') || 
                    href.startsWith('/orgs/') ||
                    href.startsWith('/users/') ||
                    href.startsWith('/settings/') ||
                    href.startsWith('/features/') ||
                    href.includes('/picoCTF/')) {  // Skip official picoCTF org repos
                    continue;
                }
                
                const text = link.textContent.trim();
                // Look for repos related to picoctf/writeups/ctf
                if (text.includes('/') || href.toLowerCase().includes('picoctf') || 
                    href.toLowerCase().includes('writeup') || href.toLowerCase().includes('ctf')) {
                    repos.push({
                        url: 'https://github.com' + href,
                        name: text || href.split('/').pop()
                    });
                }
            }
        }
        
        // Deduplicate
        const seen = new Set();
        return repos.filter(r => {
            if (seen.has(r.url)) return false;
            seen.add(r.url);
            return true;
        });
    }''')
    
    print(f"    Found {len(repo_data)} repos on page {page_num}")
    return repo_data


async def get_repo_readme(context, owner: str, repo: str) -> str | None:
    """Fetch README from a repo."""
    
    branches = ['main', 'master']
    readme_names = ['README.md', 'readme.md']
    
    page = await context.new_page()
    try:
        for branch in branches:
            for readme in readme_names:
                url = f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{readme}"
                response = await page.goto(url, timeout=10000)
                if response.status == 200:
                    content = await page.evaluate("document.body.innerText")
                    if len(content) > 50:
                        return content
    except:
        pass
    finally:
        await page.close()
    
    return None


async def process_repo(context, repo_url: str, challenges: list[dict], db) -> list[dict]:
    """Process a single repo - check if it's a writeup repo and scan for challenges."""
    
    parsed = urlparse(repo_url)
    path_parts = parsed.path.strip('/').split('/')
    
    if len(path_parts) < 2:
        return []
    
    owner = path_parts[0]
    repo = path_parts[1]
    
    # Check if already processed
    existing = db.pico_github_repos.find_one({'url': repo_url})
    if existing:
        return []
    
    # Fetch README to check if it's a writeup repo
    readme = await get_repo_readme(context, owner, repo)
    
    is_writeup_repo = False
    if readme:
        readme_lower = readme.lower()
        # Check for writeup indicators
        if any(kw in readme_lower for kw in ['writeup', 'write-up', 'solution', 'ctf', 'picoctf', 'challenge']):
            is_writeup_repo = True
    
    # Record the repo
    db.pico_github_repos.update_one(
        {'url': repo_url},
        {'$setOnInsert': {
            'url': repo_url,
            'owner': owner,
            'repo': repo,
            'is_writeup_repo': is_writeup_repo,
            'has_readme': readme is not None,
            'scraped_at': datetime.utcnow()
        }},
        upsert=True
    )
    
    if not is_writeup_repo:
        return []
    
    print(f"  [+] Writeup repo: {owner}/{repo}")
    
    # Scan for challenge directories using existing logic
    from scripts.pico.scan_github_repos import get_github_tree, match_dir_to_challenge, fetch_readme_content
    
    contents = await get_github_tree(context, owner, repo, '')
    if not contents:
        return []
    
    dirs = [item for item in contents if item.get('type') == 'dir']
    new_writeups = []
    
    for dir_item in dirs:
        dir_name = dir_item['name']
        dir_path = dir_item['path']
        
        matched = match_dir_to_challenge(dir_name, challenges)
        if matched:
            writeup_url = f"https://github.com/{owner}/{repo}/tree/main/{dir_path}"
            readme_content = await fetch_readme_content(context, owner, repo, dir_path)
            
            writeup = {
                'url': writeup_url,
                'url_hash': hashlib.md5(writeup_url.encode()).hexdigest(),
                'domain': 'github.com',
                'parent_repo_url': repo_url,
                'source': 'github_search',
                'fetched_content': readme_content,
                'fetched_at': datetime.utcnow() if readme_content else None,
                'fetch_status': 'success' if readme_content else 'pending',
                'matched_challenge_id': matched['_id'],
                'matched_challenge_name': matched['name'],
                'match_confidence': 85,
                'match_method': 'github_search_repo_scan',
                'created_at': datetime.utcnow(),
                'updated_at': datetime.utcnow(),
            }
            new_writeups.append(writeup)
            print(f"    [MATCH] {dir_name} -> {matched['name']}")
    
    return new_writeups


async def main(
    query: str = "picoctf writeup",
    max_pages: int = 10,
    dry_run: bool = False
):
    """Main scraper entry point."""
    
    db = get_database()
    
    # Create indexes
    db.pico_github_repos.create_index('url', unique=True)
    
    # Load challenges
    challenges = list(db.pico_challenges.find({}, {'name': 1, 'category': 1, '_id': 1}))
    print(f"[*] Loaded {len(challenges)} challenges")
    
    all_repos = []
    all_writeups = []
    
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        )
        
        page = await context.new_page()
        
        # Scrape search results
        print(f"\n[*] Searching GitHub for: {query}")
        for page_num in range(1, max_pages + 1):
            repos = await scrape_search_page(page, query, page_num)
            if not repos:
                print(f"  [!] No more results at page {page_num}")
                break
            all_repos.extend(repos)
            
            # Rate limiting
            await asyncio.sleep(1)
        
        await page.close()
        print(f"\n[*] Found {len(all_repos)} total repos from search")
        
        # Deduplicate
        seen = set()
        unique_repos = []
        for repo in all_repos:
            if repo['url'] not in seen:
                seen.add(repo['url'])
                unique_repos.append(repo)
        
        print(f"[*] {len(unique_repos)} unique repos")
        
        if dry_run:
            print("\n[!] Dry run - showing first 20 repos:")
            for repo in unique_repos[:20]:
                print(f"  {repo['url']}")
            await browser.close()
            return
        
        # Process each repo
        print("\n[*] Processing repos...")
        for i, repo in enumerate(unique_repos):
            print(f"\n[{i+1}/{len(unique_repos)}] {repo['url']}")
            new_writeups = await process_repo(context, repo['url'], challenges, db)
            all_writeups.extend(new_writeups)
            
            # Rate limiting
            await asyncio.sleep(0.5)
        
        await browser.close()
    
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
    
    # Print summary
    print("\n=== Summary ===")
    print(f"Repos found: {len(unique_repos)}")
    print(f"Writeups extracted: {len(all_writeups)}")
    

if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--query', '-q', default='picoctf writeup',
                       help='Search query')
    parser.add_argument('--pages', '-p', type=int, default=10,
                       help='Max pages to scrape')
    parser.add_argument('--dry-run', '-n', action='store_true')
    
    args = parser.parse_args()
    asyncio.run(main(query=args.query, max_pages=args.pages, dry_run=args.dry_run))
