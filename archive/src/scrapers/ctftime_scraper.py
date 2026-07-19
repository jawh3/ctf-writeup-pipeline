"""CTFTime.org scraper for collecting writeup links."""
from bs4 import BeautifulSoup
from typing import List, Dict, Optional
import trafilatura
from .base import BaseScraper
from ..database.connection import get_database, get_collection
from ..database.models import create_writeup_document


class CTFTimeScraper(BaseScraper):
    """Scraper for CTFTime.org writeups."""

    def __init__(self, config_path: str = "config/scraper_config.yaml"):
        super().__init__(config_path)
        self.base_url = self.config['ctftime']['base_url']
        self.max_writeups = self.config['ctftime']['max_writeups_per_event']

        # Connect to database
        self.db = get_database(config_path)
        self.collection = get_collection(self.db)

    def scrape_recent_writeups(self) -> List[Dict]:
        """Scrape recent writeups from the writeups page."""
        url = f"{self.base_url}/writeups"
        response = self.get(url)

        if not response:
            return []

        soup = BeautifulSoup(response.text, 'html.parser')
        writeups = []
        seen_ids = set()

        # Find all writeup links
        for link in soup.find_all('a', href=True):
            href = link.get('href')

            if href.startswith('/writeup/'):
                writeup_id = href.split('/')[-1]

                # Skip duplicates
                if writeup_id in seen_ids:
                    continue
                seen_ids.add(writeup_id)

                writeups.append({
                    'writeup_id': writeup_id,
                    'writeup_url': f"{self.base_url}{href}",
                    'link_text': link.text.strip()
                })

                if len(writeups) >= self.max_writeups:
                    break

        print(f"[CTFTime] Found {len(writeups)} unique writeup links")
        return writeups

    def fetch_writeup_page(self, writeup_url: str) -> Optional[Dict]:
        """
        Fetch a CTFTime page to extract metadata and writeup URL.
        
        Handles three cases:
        1. Task pages (/task/XXXX) - extract writeup links from table
        2. Writeup pages with "Original writeup" link
        3. Writeup pages with inline URL (no explicit link text)
        """
        response = self.get(writeup_url)
        
        if not response:
            return None
        
        soup = BeautifulSoup(response.text, 'html.parser')
        
        is_task_page = '/task/' in writeup_url
        
        original_link = None
        event_name = "Unknown Event"
        task_name = "Unknown Task"
        tags = []
        
        if is_task_page:
            # TASK PAGE LOGIC
            h2 = soup.find('h2')
            if h2:
                task_name = h2.text.strip()
            
            title = soup.find('title')
            if title:
                parts = [p.strip() for p in title.text.split('/')]
                if len(parts) >= 3:
                    event_name = parts[1]
                    task_name = parts[2]
            
            for tag_elem in soup.find_all('span', class_='label'):
                tag_text = tag_elem.text.strip()
                if tag_text and tag_text not in tags:
                    tags.append(tag_text)
            
            writeup_table = soup.find('table', class_='table')
            if writeup_table:
                for row in writeup_table.find_all('tr')[1:]:
                    cols = row.find_all('td')
                    if len(cols) >= 2:
                        link = cols[0].find('a', href=True)
                        if link and link.get('href'):
                            original_link = link.get('href')
                            break
        
        else:
            # WRITEUP PAGE LOGIC - ENHANCED
            title = soup.find('title')
            if title:
                parts = [p.strip() for p in title.text.split('/')]
                if len(parts) >= 4:
                    event_name = parts[1]
                    task_name = parts[2]
            
            for tag_elem in soup.find_all('span', class_='label'):
                tag_text = tag_elem.text.strip()
                if tag_text and tag_text not in tags:
                    tags.append(tag_text)
            
            # Method 1: Explicit "Original writeup" link
            for link in soup.find_all('a', href=True):
                if 'original writeup' in link.text.lower():
                    original_link = link.get('href')
                    break
            
            # Method 2: Find first external URL in main content
            if not original_link:
                # Exclude navigation/footer
                main_content = soup.find('div', class_='container')
                if main_content:
                    for link in main_content.find_all('a', href=True):
                        href = link.get('href')
                        
                        # Must be absolute URL
                        if not href.startswith('http'):
                            continue
                        
                        # Skip CTFTime URLs
                        if 'ctftime.org' in href:
                            continue
                        
                        # Skip social media
                        skip = ['twitter.com', 'linkedin.com', 'facebook.com']
                        if any(s in href for s in skip):
                            continue
                        
                        # Found it!
                        original_link = href
                        break
        
        return {
            'original_url': original_link,
            'event_name': event_name,
            'task_name': task_name,
            'tags': tags
        }

    def fetch_writeup_content(self, url: str) -> Optional[Dict]:
        """
        Fetch content from external writeup URL.
        Returns both raw HTML and extracted text.
        """
        response = self.get(url)
        if not response:
            return None

        html_content = response.text

        # Use trafilatura to extract clean text
        extracted_text = trafilatura.extract(
            html_content,
            include_comments=False,
            include_tables=True,
            include_images=False,
            output_format='txt'
        )

        # Also extract with formatting preserved (markdown-like)
        extracted_markdown = trafilatura.extract(
            html_content,
            include_comments=False,
            include_tables=True,
            include_images=False,
            output_format='markdown'
        )

        return {
            'raw_html': html_content,
            'clean_text': extracted_text or "",
            'markdown': extracted_markdown or ""
        }

    def scrape_and_store(self):
        """Main scraping workflow."""
        print("[CTFTime] Starting scrape...")

        # Get recent writeups
        writeups = self.scrape_recent_writeups()

        if not writeups:
            print("[CTFTime] No writeups found")
            return

        total_saved = 0

        for i, writeup_info in enumerate(writeups, 1):
            print(f"\n[Writeup {i}/{len(writeups)}] {writeup_info['link_text'][:60]}...")

            # Fetch the CTFTime writeup page
            writeup_data = self.fetch_writeup_page(writeup_info['writeup_url'])

            if not writeup_data or not writeup_data['original_url']:
                print("  [SKIP] No original writeup link")
                continue

            print(f"  [Event] {writeup_data['event_name']}")
            print(f"  [Task] {writeup_data['task_name']}")
            if writeup_data['tags']:
                print(f"  [Tags] {', '.join(writeup_data['tags'])}")
            print(f"  [URL] {writeup_data['original_url'][:70]}...")

            # Fetch actual content
            content_data = self.fetch_writeup_content(writeup_data['original_url'])

            if content_data and content_data.get('clean_text'):
                # Hardening: Skip if content is too short (likely a failed scrape or footer)
                clean_text = content_data['clean_text']
                if len(clean_text) < 50:
                    print(f"    [SKIP] Content too short ({len(clean_text)} chars)")
                    continue

                # Determine category from tags
                category = writeup_data['tags'][0] if writeup_data['tags'] else None

                # Create document
                doc = create_writeup_document(
                    source="ctftime",
                    source_url=writeup_data['original_url'],
                    ctf_name=writeup_data['event_name'],
                    challenge_name=writeup_data['task_name'],
                    raw_content=clean_text,
                    category=category,
                    metadata={
                        'ctftime_writeup_url': writeup_info.get('writeup_url'),
                        'ctftime_writeup_id': writeup_info.get('writeup_id'),
                        'tags': writeup_data.get('tags', [])
                    }
                )

                # Add the raw HTML and markdown
                doc['raw_html'] = content_data['raw_html']
                doc['markdown_content'] = content_data['markdown']

                # Check for duplicates
                existing = self.collection.find_one({
                    'content_hash': doc['content_hash']
                })

                if existing:
                    print("    [SKIP] Already in database")
                else:
                    self.collection.insert_one(doc)
                    print(f"    [SAVED] ({len(clean_text)} chars)")
                    total_saved += 1

        print(f"\n[CTFTime] Complete! Saved {total_saved} new writeups")
        self.close()
