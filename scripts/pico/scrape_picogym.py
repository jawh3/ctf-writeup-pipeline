#!/usr/bin/env python3
"""
PicoGym Scraper & Downloader.
Logs into PicoCTF, navigates to the Gym, scrapes metadata, and IMMEDIATELY downloads artifacts.
"""
import sys
import os
import asyncio
import hashlib
import re
import requests
from datetime import datetime
from pathlib import Path
from playwright.async_api import async_playwright
from dotenv import load_dotenv

# Add project root to path
sys.path.append(os.getcwd())

from src.database.connection import get_database

load_dotenv()

PICO_USER = os.getenv("PICO_USERNAME")
PICO_PASS = os.getenv("PICO_PASSWORD")

if not PICO_USER or "your_username" in PICO_USER:
    print("Error: Please set PICO_USERNAME and PICO_PASSWORD in .env")
    sys.exit(1)

# --- Helper Functions ---

def sanitize_name(name):
    """Sanitize directory names."""
    if not name: return "unknown"
    return re.sub(r'[^\w\-_]', '_', name)

def download_file(url, dest_path):
    """Download a file with progress indication."""
    try:
        # If it's a wikipedia link or similar, skip or try to handle, but generally we want artifacts
        if "wikipedia.org" in url:
            return False, "Skipped Wikipedia"

        print(f"    [Downloading] {url} -> {os.path.basename(dest_path)}")
        response = requests.get(url, stream=True, timeout=30)
        response.raise_for_status()
        
        with open(dest_path, 'wb') as f:
            for chunk in response.iter_content(chunk_size=8192):
                f.write(chunk)
        return True, None
    except Exception as e:
        print(f"    [Error] Failed to download {url}: {e}")
        return False, str(e)

# --- JS Scripts ---

JS_EXTRACT_CHALLENGES = """(found_selector) => {
    const cards = Array.from(document.querySelectorAll(found_selector));
    return cards.map(card => {
        const titleEl = card.querySelector('.card-body h4');
        const title = titleEl ? titleEl.innerText.trim() : "";
        
        const header = card.querySelector('.card-header')?.innerText || "";
        if (!title) {
             if (header.includes("Progress") || header.includes("Filters")) return null;
             return null; 
        }
        
        const category = card.querySelector('.card-title, span[class*="category"]')?.innerText?.trim() || "Unknown";
        const difficulty = card.querySelector('.pill')?.innerText?.trim() || "";
        
        const footerCols = Array.from(card.querySelectorAll('.card-footer .body-md'));
        let solvesText = "0";
        for (const col of footerCols) {
            if (col.innerText.toLowerCase().includes('solves')) {
                solvesText = col.innerText;
                break;
            }
        }
        const solves = parseInt(solvesText.replace(/,/g, '').replace(/[^0-9]/g, '')) || 0;
        
        const scoreDiv = card.querySelector('.score');
        let points = 0;
        if (scoreDiv) {
            let text = scoreDiv.innerText || "";
            if (difficulty) text = text.replace(difficulty, "");
            const matched = text.match(/(\d+)/);
            if (matched) points = parseInt(matched[1]);
        }
        
        return {
            name: title,
            category: category,
            difficulty: difficulty,
            solves: solves,
            points: points,
            raw_card_html: card.outerHTML,
            scraped_at: new Date().toISOString()
        };
    }).filter(c => c !== null && c.name !== "Progress Tracker" && c.name !== "Filters");
}"""

JS_FIND_CARD_BY_TITLE = """(args) => {
    const safe_name = args.safe_name;
    const titles = Array.from(document.querySelectorAll('.card-body h4'));
    const target = titles.find(el => el.innerText.trim() === safe_name);
    return target ? target.closest('.card') : null;
}"""

JS_EXTRACT_HINTS = """(modal) => {
    const hintDivs = Array.from(modal.querySelectorAll('.hint-content'));
    return hintDivs.map(d => d.innerText.trim());
}"""

JS_EXTRACT_DETAILS = """(modal) => {
    // Attempt to find the main description container. 
    // Usually it's in a col-md-8 if hints are present, or just the modal body.
    // We look for the container that has the author line.
    
    let descContainer = modal.querySelector('div[class*="description"]');
    
    if (!descContainer) {
        // Fallback: Find the column that is NOT the hints column
        const cols = Array.from(modal.querySelectorAll('.col-md-8, .col-lg-8, .col-sm-12'));
        descContainer = cols.find(c => !c.innerText.includes("Hints"));
    }
    
    if (!descContainer) {
        // Fallback 2: Just use the modal body but try to exclude hints
        descContainer = modal.querySelector('.modal-body');
    }

    // Extract text, excluding the hints section if we are forced to use modal-body
    // We clone to avoid modifying the live DOM
    const clone = descContainer.cloneNode(true);
    
    // Remove hints section using standard selectors
    const hintCols = clone.querySelectorAll('.col-md-4');
    hintCols.forEach(col => {
        if (col.innerText.includes("Hints")) col.remove();
    });
    
    const hintContent = clone.querySelectorAll('.hint-content');
    hintContent.forEach(el => el.remove());
    
    // Also try to find h4 with specific text "Hints" manually
    const headers = clone.querySelectorAll('h4');
    headers.forEach(h => {
        if (h.innerText.trim() === "Hints") h.remove();
    });
    
    // Also remove the title if it's duplicated (often h3)
    const title = clone.querySelector('h3');
    if (title) title.remove();

    const desc = clone.innerText.trim();
    const html = clone.innerHTML;
    
    const codeBlocks = Array.from(modal.querySelectorAll('code, pre, input[readonly]'))
        .map(el => el.innerText || el.value)
        .filter(t => t && t.length > 3);

    const links = Array.from(modal.querySelectorAll('a[href]'));
    let files = links
        .filter(a => {
            const href = a.href.toLowerCase();
            if (href.includes('twitter') || href.includes('facebook') || href.includes('linkedin')) return false;
            if (href.includes('javascript:')) return false;
            if (href === '#' || href === '') return false;
            // Explicit allow list
            if (href.includes('challenge-files.picoctf.net')) return true;
            if (href.includes('artifacts.picoctf.net')) return true;
            // If it's a port on saturn/mercury/etc it's likely a web challenge link
            if (href.includes('picoctf.net') && href.match(/:[0-9]+/)) return true;
            
            return true; 
        })
        .map(a => ({
            text: a.innerText.trim() || "Download",
            url: a.href
        }));
    
    // Regex Scan for non-hyperlinked URLs
    const urlRegex = /(https?:\\/\\/[^\\s]+)/g;
    const matches = desc.match(urlRegex);
    if (matches) {
        matches.forEach(url => {
            if (!files.some(f => f.url === url)) {
                files.push({ text: "Extracted URL", url: url });
            }
        });
    }
        
    return { 
        description: desc, 
        description_html: html, 
        files: files,
        code_blocks: codeBlocks
    };
}"""

# --- Main Logic ---

async def login(page):
    """Log into PicoCTF."""
    print("Logging in...")
    await page.goto("https://play.picoctf.org/login", wait_until="domcontentloaded")
    
    print("\n[MANUAL ACTION REQUIRED]")
    print("1. Solve the Cloudflare CAPTCHA in the browser.")
    print("2. Type your username and password.")
    print("3. Click 'Sign In'.")
    print("4. Wait until you are redirected to the Dashboard or Practice page.")
    
    input("Press Enter here ONLY after you are fully logged in...")
    print("Proceeding with scraping...")

async def scrape_gym(page, db):
    """Scrape the PicoGym challenges."""
    print("Navigating to PicoGym...")
    await page.goto("https://play.picoctf.org/practice", wait_until="networkidle")
    await page.wait_for_timeout(3000) 
    
    col_pico = db["pico_challenges"]
    BASE_DIR = Path("data/artifacts/picoctf")
    BASE_DIR.mkdir(parents=True, exist_ok=True)
    
    has_next_page = True
    page_num = 1
    
    while has_next_page:
        print(f"--- Scraping Page {page_num} ---")
        
        selectors = [
            '.problem-list-card',
            'div[class*="ChallengeCard"]', 
            'div[class*="challenge-card"]',
            'div[data-cy="challenge-card"]',
            '.card', 
            'div[role="listitem"]'
        ]
        
        found_selector = None
        for sel in selectors:
            try:
                await page.wait_for_selector(sel, timeout=3000)
                found_selector = sel
                print(f"Found selector: {sel}")
                break
            except:
                continue
        
        if not found_selector:
            print("Error: Could not find challenge cards.")
            break
        
        # Extract challenges
        challenges = await page.evaluate(JS_EXTRACT_CHALLENGES, found_selector)
        print(f"Found {len(challenges)} valid challenges on this page.")
        
        # Upsert basic info
        for chal in challenges:
            col_pico.update_one(
                {"name": chal["name"]},
                {"$set": chal, "$setOnInsert": {"status": "discovered"}},
                upsert=True
            )
        
        # --- DETAIL SCRAPING & DOWNLOADING ---
        print("Expanding challenges to scrape details and download files...")
        
        for chal in challenges:
            chal_name = chal['name']
            category = chal['category']
            print(f"  Clicking '{chal_name}'...")
            
            try:
                card_el = await page.evaluate_handle(JS_FIND_CARD_BY_TITLE, {"safe_name": chal_name})
                
                if not card_el or str(card_el) == "JSHandle@null":
                    print(f"    [Error] Could not find card element for {chal_name}")
                    continue
                
                await card_el.click()
                
                modal_selector = 'div[role="dialog"], div.modal, div[class*="popup"]'
                try:
                    await page.wait_for_selector(modal_selector, timeout=5000)
                except:
                    print(f"    [Warn] Modal did not appear for {chal_name}")
                    continue
                
                modal = await page.query_selector(modal_selector)
                if not modal: continue
                
                try:
                    await page.wait_for_selector(
                        'div[role="dialog"] .description, div[role="dialog"] p.body-sm, div[role="dialog"] button[title*="Hint"]', 
                        timeout=5000
                    )
                except:
                    print(f"    [Warn] Content did not load for {chal_name}")
                    continue

                # Hints
                hints = []
                try:
                    hint_btns = await modal.query_selector_all('button[title*="Hint"], button[class*="hint"]')
                    if hint_btns:
                        for h_btn in hint_btns:
                            await h_btn.click()
                            await page.wait_for_timeout(200)
                        hints = await page.evaluate(JS_EXTRACT_HINTS, modal)
                except Exception: pass

                # Launch Instance
                try:
                    launch_btn = await modal.query_selector('button:has-text("Launch Instance")')
                    if launch_btn:
                        print("    Found 'Launch Instance' button. Clicking and waiting 10s...")
                        await launch_btn.click()
                        await page.wait_for_timeout(10000) 
                except Exception: pass

                # Details
                details = await page.evaluate(JS_EXTRACT_DETAILS, modal)
                
                # --- IMMEDIATE DOWNLOAD ---
                updated_files = []
                chal_dir = BASE_DIR / sanitize_name(category) / sanitize_name(chal_name)
                
                if details['files']:
                    chal_dir.mkdir(parents=True, exist_ok=True)
                    for file_obj in details['files']:
                        url = file_obj['url']
                        # Guess filename
                        filename = url.split("/")[-1].split("?")[0]
                        if not filename or len(filename) > 100:
                            filename = "downloaded_file"
                        
                        # Handle potential duplicates or collisions
                        dest_path = chal_dir / filename
                        
                        # Download!
                        success, error = download_file(url, dest_path)
                        
                        # Update object with status
                        file_obj['local_path'] = str(dest_path) if success else None
                        file_obj['download_error'] = error
                        updated_files.append(file_obj)
                
                # Update DB with everything
                col_pico.update_one(
                    {"name": chal_name},
                    {"$set": {
                        "description": details['description'],
                        "description_html": details['description_html'],
                        "files": updated_files, # Now includes local paths
                        "hints": hints,
                        "connection_info": details['code_blocks'],
                        "status": "downloaded" if len(updated_files) == len(details['files']) else "partial_download",
                        "last_updated": datetime.utcnow()
                    }}
                )
                print(f"    Scraped {len(details['files'])} files, {len(hints)} hints.")

                # Close
                close_btn_selectors = [
                    'button[aria-label="Close"]', 'button.close',
                    'div[role="dialog"] button:first-child', 'button:has-text("Close")',
                    'button:has-text("✕")' 
                ]
                closed = False
                for c_sel in close_btn_selectors:
                    btn = await modal.query_selector(c_sel)
                    if btn:
                        await btn.click()
                        closed = True
                        break
                if not closed:
                    await page.keyboard.press('Escape')
                await page.wait_for_timeout(500) 
                
            except Exception as e:
                print(f"    [Error] Failed {chal_name}: {e}")
                await page.keyboard.press('Escape')
        
        # Next Page
        next_selectors = [
            'button[aria-label="Next page"]:not([disabled])',
            'li.page-item.active + li.page-item a',
            'button:has-text("Next")', 'a:has-text("Next")',
            'button:has-text("›")'
        ]
        
        next_btn = None
        for sel in next_selectors:
            try:
                btn = await page.query_selector(sel)
                if btn:
                    if not await btn.get_attribute("disabled"):
                        next_btn = btn
                        break
            except: continue
        
        if next_btn:
            await next_btn.click()
            await page.wait_for_timeout(3000) 
            page_num += 1
        else:
            print("No next page found. Finishing.")
            has_next_page = False

async def main():
    db = get_database()
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,
            args=['--disable-blink-features=AutomationControlled']
        )
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
        )
        page = await context.new_page()
        await login(page)
        await scrape_gym(page, db)
        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())