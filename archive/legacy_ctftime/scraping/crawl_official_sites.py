#!/usr/bin/env python3
"""
Official Site Crawler.
Visits the 'event_website' for challenges and attempts to download artifacts directly.
Useful when code isn't in a GitHub repo or in the writeup text.
"""
import sys
import os
import asyncio
import aiohttp
import hashlib
from urllib.parse import urljoin, urlparse
from pathlib import Path
from playwright.async_api import async_playwright

# Add project root to path
sys.path.append(os.getcwd())

from src.database.connection import get_database

# File extensions we want to download
INTERESTING_EXTS = {
    '.zip', '.tar', '.gz', '.7z', '.rar', 
    '.c', '.cpp', '.py', '.rb', '.go', '.js',
    '.pdf', '.pcap', '.pcapng', 
    '.elf', '.bin', '.exe', '.apk'
}

async def download_file(session, url, dest_path):
    """Download a file from a URL."""
    try:
        async with session.get(url) as response:
            if response.status == 200:
                content = await response.read()
                with open(dest_path, 'wb') as f:
                    f.write(content)
                return content
    except Exception as e:
        print(f"    [Error] Download failed {url}: {e}")
    return None

def get_safe_filename(url):
    """Generate a safe filename from a URL."""
    parsed = urlparse(url)
    basename = os.path.basename(parsed.path)
    if not basename or '.' not in basename:
        basename = "downloaded_artifact"
    return basename

async def process_event(context, event_name, event_url, output_dir):
    """Process a single event website."""
    print(f"\n[Crawl] {event_name}: {event_url}")
    
    page = await context.new_page()
    found_artifacts = []
    
    try:
        await page.goto(event_url, wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_timeout(2000)
        
        async def get_links(p):
            return await p.evaluate("""() => {
                const anchors = Array.from(document.querySelectorAll('a'));
                return anchors.map(a => ({href: a.href, text: a.innerText.toLowerCase()}));
            }""")

        all_links = await get_links(page)
        print(f"  -> Scanned {len(all_links)} links on page.")
        
        target_links = set()
        for link in all_links:
            href = link['href']
            # Check query params too? For now just check end
            # Some URLs might be like /download/file.zip?token=...
            # So we check if the extension exists before the '?' or at the end
            clean_href = href.split('?')[0].lower()
            if any(clean_href.endswith(ext) for ext in INTERESTING_EXTS):
                target_links.add(href)
        
        if not target_links:
            print(f"  -> No files on home page. looking for 'Challenges' link...")
            if len(all_links) > 0:
                print(f"     (Sample ignored links: {[l['href'] for l in all_links[:3]]})")
            
            chal_page_url = None
            for link in all_links:
                if 'challenge' in link['text'] or 'task' in link['text'] or 'play' in link['text']:
                    chal_page_url = link['href']
                    break
            
            if chal_page_url:
                print(f"  -> Navigating to: {chal_page_url}")
                try:
                    await page.goto(chal_page_url, wait_until="domcontentloaded", timeout=20000)
                    await page.wait_for_timeout(2000)
                    all_links = await get_links(page)
                    print(f"  -> Scanned {len(all_links)} links on sub-page.")
                    
                    for link in all_links:
                        href = link['href']
                        clean_href = href.split('?')[0].lower()
                        if any(clean_href.endswith(ext) for ext in INTERESTING_EXTS):
                            target_links.add(href)
                except Exception as e:
                    print(f"    [Warn] Failed to load challenge page: {e}")
            else:
                print("  -> Could not find a 'Challenges', 'Tasks', or 'Play' link.")

        if not target_links:
            print(f"  -> No direct download links found.")
            return

        print(f"  -> Found {len(target_links)} potential artifacts.")
        
        async with aiohttp.ClientSession() as session:
            for link in target_links:
                filename = get_safe_filename(link)
                dest_path = output_dir / filename
                
                if dest_path.exists():
                    print(f"    [Skip] {filename} exists.")
                    continue
                    
                print(f"    [Down] {filename}")
                content = await download_file(session, link, dest_path)
                
                if content:
                    file_hash = hashlib.sha256(content).hexdigest()
                    found_artifacts.append({
                        "filename": filename,
                        "url": link,
                        "path": str(dest_path),
                        "hash": f"sha256:{file_hash}"
                    })

    except Exception as e:
        print(f"  [Error] Crawl failed: {e}")
    finally:
        await page.close()
        
    return found_artifacts

async def main():
    db = get_database()
    col = db.challenges
    
    pipeline = [
        {"$match": {"event_website": {"$exists": True, "$ne": None}}},
        {"$group": {"_id": "$event", "url": {"$first": "$event_website"}, "slug": {"$first": "$slug"}}}
    ]
    
    events = list(col.aggregate(pipeline))
    
    if not events:
        print("No events with 'event_website' found in DB.")
        print("Tip: Run scripts/scraping/discover_event_urls.py first.")
        return

    print(f"Found {len(events)} events to crawl.")
    
    artifacts_root = Path("data/artifacts")
    
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
        )
        
        for event in events:
            event_name = event['_id']
            event_url = event['url']
            
            event_slug = event.get('slug', 'unknown').split('/')[0]
            
            output_dir = artifacts_root / event_slug / "_downloads"
            output_dir.mkdir(parents=True, exist_ok=True)
            
            artifacts = await process_event(context, event_name, event_url, output_dir)
            
            if artifacts:
                print(f"  [Save] Saved {len(artifacts)} files to {output_dir}")

        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())
