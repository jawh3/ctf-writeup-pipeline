#!/usr/bin/env python3
"""
PicoCTF Artifact Downloader (No Login Required)

This script re-downloads challenge artifacts (binaries, source code, images)
using the public URLs stored in the challenge metadata.

Usage:
    python3 scripts/pico/download_pico_artifacts.py
"""
import sys
import os
import requests
import re
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from src.database.connection import get_database

# Configuration
DATA_DIR = Path("data/artifacts/picoctf")
MAX_WORKERS = 10  # Parallel downloads

def sanitize_name(name):
    """Sanitize directory names."""
    if not name: return "unknown"
    return re.sub(r'[^\w\-_]', '_', name)

def download_file(url, dest_path):
    """Download a single file."""
    if dest_path.exists():
        print(f"  [Skipped] Already exists: {dest_path.name}")
        return True

    try:
        response = requests.get(url, stream=True, timeout=30)
        response.raise_for_status()
        
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(dest_path, 'wb') as f:
            for chunk in response.iter_content(chunk_size=8192):
                f.write(chunk)
        print(f"  [Downloaded] {dest_path.name}")
        return True
    except Exception as e:
        print(f"  [Error] Failed to download {url}: {e}")
        return False

def main():
    db = get_database()
    challenges = list(db.pico_challenges.find({}, {'name': 1, 'category': 1, 'files': 1}))
    
    print(f"[*] Found {len(challenges)} challenges in database")
    
    download_tasks = []
    
    for chal in challenges:
        if not chal.get('files'):
            continue
            
        chal_name = chal.get('name', 'unknown')
        category = chal.get('category', 'misc')
        
        # Create directory: data/artifacts/picoctf/Category/ChallengeName
        chal_dir = DATA_DIR / sanitize_name(category) / sanitize_name(chal_name)
        
        for file_obj in chal.get('files', []):
            url = file_obj.get('url')
            if not url or 'http' not in url:
                continue
                
            # Guess filename from URL
            filename = url.split("/")[-1].split("?")[0]
            if not filename:
                filename = "downloaded_file"
                
            dest_path = chal_dir / filename
            download_tasks.append((url, dest_path))
            
    print(f"[*] Queued {len(download_tasks)} files for download...")
    
    # Run downloads in parallel
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = [executor.submit(download_file, url, path) for url, path in download_tasks]
        
        # Simple progress tracking
        completed = 0
        for future in futures:
            future.result()
            completed += 1
            if completed % 10 == 0:
                print(f"Progress: {completed}/{len(download_tasks)}")
                
    print(f"\n[*] Artifact download complete. Files saved to {DATA_DIR}")

if __name__ == "__main__":
    main()
