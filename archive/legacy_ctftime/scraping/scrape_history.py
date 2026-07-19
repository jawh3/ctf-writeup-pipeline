import sys
import os
import time
import requests
from bs4 import BeautifulSoup

# --- PATH FIX ---
sys.path.append(os.getcwd())

# --- IMPORTS ---
from src.scrapers.ctftime_scraper import CTFTimeScraper
from src.database.connection import get_database, get_collection
from src.database.models import create_writeup_document

# --- CONFIG ---
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0.0.0 Safari/537.36"
}

def scrape_history(start_page=1, end_page=50):
    scraper = CTFTimeScraper()
    db = get_database()
    db_collection = get_collection(db)  # ← FIXED: Use default from config

    print(f"--- STARTING HISTORY SCRAPE (Pages {start_page}-{end_page}) ---", flush=True)

    for page_num in range(start_page, end_page + 1):
        print(f"\n[+] Processing Page {page_num}...", flush=True)
        url = f"https://ctftime.org/writeups?page={page_num}"

        try:
            response = requests.get(url, headers=HEADERS)
            if response.status_code != 200:
                print(f"    [ERROR] Page {page_num} failed: {response.status_code}")
                time.sleep(5)
                continue

            soup = BeautifulSoup(response.content, "html.parser")
            table = soup.find("table", class_="table")
            if not table:
                print("    [!] No table found. End of history?")
                break

            rows = table.find_all("tr")[1:]
            print(f"    Found {len(rows)} writeups on this page.", flush=True)

            for row in rows:
                cols = row.find_all("td")
                if not cols: continue

                link_tag = cols[1].find("a")
                if link_tag:
                    full_url = "https://ctftime.org" + link_tag["href"]

                    try:
                        # Fetch metadata from CTFTime page
                        data = scraper.fetch_writeup_page(full_url)
                        
                        if data and data.get('original_url'):
                            # Create proper document structure
                            doc = create_writeup_document(
                                source="ctftime",
                                source_url=data['original_url'],
                                ctf_name=data['event_name'],
                                challenge_name=data['task_name'],
                                raw_content="",  # Will be fetched in Step 2
                                category=data['tags'][0] if data['tags'] else None,
                                metadata={
                                    'ctftime_task_url': full_url,
                                    'tags': data['tags']
                                }
                            )
                            
                            # Save with deduplication
                            existing = db_collection.find_one({
                                'content_hash': doc['content_hash']
                            })
                            
                            if not existing:
                                db_collection.insert_one(doc)
                                print(f"    ✓ Saved: {data['task_name']}")
                            else:
                                print(f"    - Duplicate: {data['task_name']}")
                        else:
                            print(f"    ✗ No external URL: {full_url}")

                    except Exception as e:
                        print(f"    [!] Failed: {full_url}: {e}")

                time.sleep(1.5)

        except Exception as e:
            print(f"    [CRITICAL] Error on page {page_num}: {e}")

        print(f"    [INFO] Page {page_num} complete. Sleeping 5s...", flush=True)
        time.sleep(5)

    print("\n--- SCRAPE COMPLETE ---")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--pages', type=int, default=50)
    args = parser.parse_args()
    
    scrape_history(start_page=1, end_page=args.pages)
