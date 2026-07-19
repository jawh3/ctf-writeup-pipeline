
#!/usr/bin/env python3
"""
Advanced Content Fetcher using Playwright.
Targets documents that failed standard scraping (e.g., JS-heavy sites, GitHub).
"""
import sys
import os
import asyncio
from playwright.async_api import async_playwright
from datetime import datetime

# Add project root to path
sys.path.append(os.getcwd())

from src.database.connection import get_database, get_collection

# Configuration
CONCURRENT_TABS = 3  # Number of tabs/pages to open at once
TIMEOUT_MS = 30000   # 30 seconds per page

def transform_github_url(url):
    """Convert GitHub UI URLs to Raw content URLs."""
    if "github.com" not in url:
        return url
        
    # Handle blob (files)
    if "/blob/" in url:
        return url.replace("github.com", "raw.githubusercontent.com").replace("/blob/", "/")
    
    # Handle tree (directories) - Try to guess a README
    # Note: This is heuristic. Ideally we'd scan the tree, but for now we try README.md
    if "/tree/" in url:
        # User/Repo/tree/main/Challenge -> User/Repo/raw/main/Challenge/README.md
        base = url.replace("github.com", "raw.githubusercontent.com").replace("/tree/", "/")
        return f"{base}/README.md"
        
    return url

async def fetch_url(context, url):
    """Fetch a single URL using a browser context."""
    
    # 1. Smart URL Transformation
    target_url = transform_github_url(url)
    
    page = await context.new_page()
    try:
        # Go to page
        # If it's a raw URL, the browser will display just text (in a <pre>) or just body
        response = await page.goto(target_url, timeout=TIMEOUT_MS, wait_until="domcontentloaded")
        
        # Check for 404 on the transformed URL
        if response.status == 404 and target_url != url:
             # Fallback: If raw/README failed, try the original URL
             print(f"    [INFO] Raw fetch failed (404), retrying original: {url}")
             await page.goto(url, timeout=TIMEOUT_MS, wait_until="domcontentloaded")
        
        # Wait for potential JS rendering
        await page.wait_for_timeout(2000) 
        
        # Extract text content
        # We use evaluate to get innerText which mimics what a user sees (hidden text ignored)
        content = await page.evaluate("document.body.innerText")
        
        # Check if we got trapped in a "Enable JS" or "Loading" state
        if len(content) < 100:
            # Try waiting a bit longer and getting full HTML text content
            await page.wait_for_timeout(3000)
            content = await page.evaluate("document.body.innerText")

        return content, None

    except Exception as e:
        return None, str(e)
    finally:
        await page.close()

async def worker(queue, db_collection):
    """Worker to process URLs from the queue."""
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
        )
        
        while True:
            # Get a document from the queue
            doc = await queue.get()
            
            url = doc.get('source_url') or doc.get('external_url')
            if not url or url == 'N/A':
                print(f"  [SKIP] No URL for {doc.get('task_name', 'Unknown')}")
                queue.task_done()
                continue
                
            print(f"Fetching: {url[:60]}...")
            
            content, error = await fetch_url(context, url)
            
            if content and len(content) > 100:
                # Success! Update DB
                db_collection.update_one(
                    {"_id": doc["_id"]},
                    {
                        "$set": {
                            "raw_content": content,
                            "processed_status": "pending", # Reset for LLM
                            "fetch_method": "playwright",
                            "last_fetched": datetime.utcnow()
                        },
                        "$unset": {"skip_reason": ""}
                    }
                )
                print(f"  [SUCCESS] Updated {doc.get('task_name')} ({len(content)} chars)")
            else:
                # Failure
                error_msg = error if error else f"Content too short ({len(content) if content else 0} chars)"
                print(f"  [FAIL] {error_msg}")
                # Mark as permanently failed fetch to avoid loops
                db_collection.update_one(
                    {"_id": doc["_id"]},
                    {"$set": {"processed_status": "failed_advanced_fetch", "fetch_error": error_msg}}
                )
            
            queue.task_done()
        
        await browser.close()

async def main():
    db = get_database()
    col = get_collection(db)
    
    # Find candidates: Skipped (too short) or Skipped (link only)
    query = {
        "processed_status": {"$in": ["skipped_too_short", "skipped_link_only"]}
    }
    
    docs = list(col.find(query))
    print(f"Found {len(docs)} documents needing advanced fetch.")
    
    if not docs:
        return

    # Create a queue
    queue = asyncio.Queue()
    for doc in docs:
        queue.put_nowait(doc)

    # Start workers
    tasks = []
    for _ in range(CONCURRENT_TABS):
        task = asyncio.create_task(worker(queue, col))
        tasks.append(task)

    # Wait for all items to be processed
    await queue.join()

    # Cancel workers
    for task in tasks:
        task.cancel()
        
    print("All done!")

if __name__ == "__main__":
    asyncio.run(main())
