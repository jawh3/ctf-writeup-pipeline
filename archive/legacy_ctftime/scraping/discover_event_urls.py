#!/usr/bin/env python3
"""
Discover Official Event URLs.
Scrapes CTFTime event lists to find the 'Official URL' for events in our database.
Strategy:
1. Get unique events from DB.
2. Scrape CTFTime yearly lists (2023-2026).
3. Match event names.
4. Extract 'Official URL' from the specific event page.
5. Update 'challenges' collection with 'official_url'.
"""
import sys
import os
import asyncio
import re
from playwright.async_api import async_playwright
from datetime import datetime

# Add project root to path
sys.path.append(os.getcwd())

from src.database.connection import get_database

YEARS_TO_SCAN = [2023, 2024, 2025, 2026]

async def get_events_from_db():
    db = get_database()
    # Get all unique event names that don't have an official_url yet
    # Or just get all and we update them
    events = db.challenges.distinct("event")
    print(f"Loaded {len(events)} unique events from DB.")
    return set(events), db

def normalize_name(name):
    """Normalize event name for fuzzy matching."""
    return re.sub(r'\W+', '', name).lower()

async def fetch_ctftime_year(page, year):
    """Fetch the full event list for a year."""
    url = f"https://ctftime.org/event/list/?year={year}&online=-1&format=0&restrictions=-1"
    print(f"[Scrape] Fetching {url}...")
    
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(2000) # Wait for render
        
        # Extract rows: Name -> URL
        # The list is usually in a table
        events = await page.evaluate("""() => {
            const rows = document.querySelectorAll('tr');
            const result = [];
            rows.forEach(row => {
                const link = row.querySelector('a');
                if (link && link.href.includes('/event/')) {
                    result.push({
                        name: link.innerText.trim(),
                        url: link.href
                    });
                }
            });
            return result;
        }""")
        
        print(f"  -> Found {len(events)} events for {year}.")
        return events
    except Exception as e:
        print(f"  [Error] Failed to fetch year {year}: {e}")
        return []

async def fetch_official_url(context, ctftime_url):
    """Visit the specific event page to get the Official URL."""
    page = await context.new_page()
    try:
        await page.goto(ctftime_url, wait_until="domcontentloaded", timeout=30000)
        
        # Robust extraction strategy
        official_url = await page.evaluate("""() => {
            try {
                // Strategy 1: The standard CTFTime Table structure
                // <tr><td>Official URL</td><td><a href="...">...</a></td></tr>
                let xpath = "//td[contains(text(), 'Official URL')]/following-sibling::td/a";
                let result = document.evaluate(xpath, document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null).singleNodeValue;
                if (result) return result.href;

                // Strategy 2: Label in bold or paragraph (e.g., <p><strong>Official URL:</strong> <a...>)
                // This covers the layout: "Official URL: https://..."
                xpath = "//a[preceding-sibling::*[contains(text(), 'Official URL')] or contains(parent::*, 'Official URL')]";
                result = document.evaluate(xpath, document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null).singleNodeValue;
                if (result) return result.href;

                // Strategy 3: Find any link whose text implies it is the main site, near the top
                // Often the link text IS the url, e.g. <a href="https://ctf.com">https://ctf.com</a>
                const links = Array.from(document.querySelectorAll('a[rel="nofollow"]'));
                for (const link of links) {
                    if (link.href.startsWith('http') && 
                        (link.innerText.includes('http') || link.parentElement.innerText.includes('Official'))) {
                        return link.href;
                    }
                }
            } catch (e) {
                return null;
            }
            return null;
        }""")
        
        return official_url
    except Exception as e:
        print(f"  [Error] Failed to fetch details for {ctftime_url}: {e}")
        return None
    finally:
        await page.close()

async def main():
    target_events_names, db = await get_events_from_db()
    
    # Create normalized map for DB events
    # normalized_name -> original_name
    db_events_map = {normalize_name(e): e for e in target_events_names}
    
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        page = await context.new_page()
        
        ctftime_matches = []
        
        # 1. Scan Years
        for year in YEARS_TO_SCAN:
            year_events = await fetch_ctftime_year(page, year)
            
            for event in year_events:
                n_name = normalize_name(event['name'])
                
                # Check for exact match first
                if n_name in db_events_map:
                    original_name = db_events_map[n_name]
                    ctftime_matches.append({
                        "db_event": original_name,
                        "ctftime_name": event['name'],
                        "ctftime_url": event['url']
                    })
                # TODO: Fuzzy matching could go here
                
        print(f"\nMatched {len(ctftime_matches)} events to CTFTime entries.")
        
        # 2. Fetch Official URLs
        print("\n--- Fetching Official URLs ---")
        updates = 0
        
        for match in ctftime_matches:
            # Check if we already have it?
            # For now, just re-fetch to be safe or optimize later
            
            print(f"Processing: {match['db_event']}")
            official = await fetch_official_url(context, match['ctftime_url'])
            
            if official:
                print(f"  [FOUND] {official}")
                
                # Update DB
                # Update all challenges with this event name
                res = db.challenges.update_many(
                    {"event": match['db_event']},
                    {"$set": {
                        "event_website": official,
                        "ctftime_url": match['ctftime_url'],
                        "event_metadata_updated": datetime.utcnow()
                    }}
                )
                updates += res.modified_count
            else:
                print("  [FAIL] No official URL found.")
                
        print(f"\nDone! Updated {updates} challenge records.")
        
        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())