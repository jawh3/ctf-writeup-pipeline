
#!/usr/bin/env python3
"""
Event Repo Hunter.
Searches GitHub for "Official" challenge repositories for CTF events.
Validates them by checking if they contain the challenge names we are looking for.
"""
import sys
import os
import asyncio
import json
from playwright.async_api import async_playwright

# Add project root to path
sys.path.append(os.getcwd())

from src.database.connection import get_database, get_collection

#!/usr/bin/env python3
"""
Event Repo Hunter (Google Edition).
Searches Google for "Official" challenge repositories for CTF events.
Validates them by checking if they contain the challenge names we are looking for.
"""
import sys
import os
import asyncio
import json
import requests
from playwright.async_api import async_playwright

# Add project root to path
sys.path.append(os.getcwd())

from src.database.connection import get_database, get_collection

# --- Configuration ---
# Since we are using an agent tool, we will simulate the search loop
# In a real script, we would call the search API directly.
# For this script, we will use a "Search Helper" pattern where we
# search via simple HTTP requests to a search proxy or just use Playwright on Google.

async def search_google(page, event_name):
    query = f"site:github.com {event_name} challenges"
    url = f"https://www.google.com/search?q={query}"
    print(f"  [SEARCH] {url}")
    
    try:
        await page.goto(url, wait_until="domcontentloaded")
        # Handle cookie consent if it appears (basic heuristic)
        try:
            await page.click("button:has-text('Reject all')", timeout=2000)
        except:
            pass
            
        await page.wait_for_timeout(2000)
        
        # Extract GitHub Links
        links = await page.evaluate("""() => {
            const anchors = Array.from(document.querySelectorAll('a'));
            return anchors
                .map(a => a.href)
                .filter(href => href.includes('github.com') && !href.includes('google.com'));
        }""")
        
        # Clean links (remove /issues, /pulls, etc)
        clean_links = set()
        for link in links:
            # We want base repo urls: github.com/User/Repo
            parts = link.split('/')
            if len(parts) >= 5:
                base = "/".join(parts[:5])
                clean_links.add(base)
                
        return list(clean_links)[:5] # Top 5 results
    except Exception as e:
        print(f"  [ERROR] Search failed: {e}")
        return []

async def validate_repo(page, repo_url, challenges):
    try:
        # Check README/File list
        await page.goto(repo_url, wait_until="domcontentloaded", timeout=15000)
        await page.wait_for_timeout(1000)
        page_text = (await page.evaluate("document.body.innerText")).lower()
        
        matches = 0
        for chal in challenges:
            # Simple check: challenge name in repo page
            if chal.lower() in page_text:
                matches += 1
        
        score = matches / len(challenges) if challenges else 0
        print(f"  [VALIDATE] {repo_url} -> Matches {matches}/{len(challenges)} ({score:.2f})")
        return score
    except:
        return 0

async def main():
    db = get_database()
    col_challenges = db["challenges"]
    
    print("--- Grouping Challenges ---")
    
    pipeline = [
        {"$match": {"potential_official_repo": {"$exists": False}}},
        {"$group": {"_id": "$event", "challenges": {"$push": "$name"}}},
        {"$sort": {"_id": 1}}
    ]
    
    events = list(col_challenges.aggregate(pipeline))
    
    # Filter small events (noise)
    events = [e for e in events if len(e['challenges']) >= 3]
    print(f"Found {len(events)} events to hunt.")
    
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
        )
        page = await context.new_page()
        
        for event_data in events:
            event_name = event_data['_id']
            challenges = event_data['challenges']
            
            print(f"\nProcessing: {event_name} ({len(challenges)} missing)")
            candidates = await search_google(page, event_name)
            
            best_repo = None
            best_score = 0
            
            for repo in candidates:
                score = await validate_repo(page, repo, challenges)
                if score > best_score:
                    best_score = score
                    best_repo = repo
            
            if best_repo and best_score > 0.3: # 30% match threshold
                print(f"  [FOUND] Official Repo: {best_repo}")
                col_challenges.update_many(
                    {"event": event_name},
                    {"$set": {"potential_official_repo": best_repo}}
                )
            else:
                print(f"  [FAIL] No matching repo found.")
                
        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())
