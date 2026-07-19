#!/usr/bin/env python3
"""
Link Downloaded Artifacts.
Scans the `_downloads` folders in data/artifacts and tries to fuzzy-match filenames
to Challenge names in the database.
If a match is found:
1. Moves the file to the challenge's specific artifact folder.
2. Updates the 'challenges' collection with the artifact record.
"""
import sys
import os
import shutil
import re
from pathlib import Path
from difflib import SequenceMatcher

# Add project root to path
sys.path.append(os.getcwd())

from src.database.connection import get_database

def normalize(text):
    """Normalize text for matching (lowercase, no special chars)."""
    return re.sub(r'[^a-z0-9]', '', text.lower())

def similarity(a, b):
    """Return similarity ratio between two strings."""
    return SequenceMatcher(None, a, b).ratio()

def main():
    db = get_database()
    col = db.challenges
    
    artifacts_root = Path("data/artifacts")
    
    print("--- Linking Downloaded Artifacts ---")
    
    # 1. Iterate over Event folders
    for event_dir in artifacts_root.iterdir():
        if not event_dir.is_dir():
            continue
            
        downloads_dir = event_dir / "_downloads"
        if not downloads_dir.exists():
            continue
            
        # Get all challenges for this event (by slug prefix)
        # We need to find the event name from the directory name? 
        # Or better: get all challenges and filter by slug match in memory
        
        event_slug = event_dir.name
        print(f"\nProcessing Event: {event_slug}")
        
        # Find challenges belonging to this event slug
        # The slug format is "event-slug/challenge-slug"
        regex = f"^{re.escape(event_slug)}/"
        challenges = list(col.find({"slug": {"$regex": regex}}))
        
        if not challenges:
            print(f"  [Warn] No challenges found in DB for slug prefix '{event_slug}'")
            continue
            
        print(f"  -> Found {len(challenges)} candidate challenges in DB.")
        
        # 2. Iterate over downloaded files
        for file_path in downloads_dir.iterdir():
            if not file_path.is_file():
                continue
                
            filename = file_path.name
            file_stem = file_path.stem # filename without extension
            
            best_match = None
            best_score = 0
            
            # Heuristic: Match filename against challenge slug or name
            n_filename = normalize(file_stem)
            
            for chal in challenges:
                # Compare with challenge name
                n_chal_name = normalize(chal.get('name', ''))
                score_name = similarity(n_filename, n_chal_name)
                
                # Compare with challenge slug part
                chal_slug_part = chal.get('slug', '').split('/')[-1]
                n_slug_part = normalize(chal_slug_part)
                score_slug = similarity(n_filename, n_slug_part)
                
                max_score = max(score_name, score_slug)
                
                if max_score > best_score:
                    best_score = max_score
                    best_match = chal
            
            # Threshold
            if best_score > 0.7:
                chal_name = best_match.get('name')
                print(f"  [Match] '{filename}' -> '{chal_name}' (Score: {best_score:.2f})")
                
                # Move file
                chal_slug = best_match.get('slug', 'unknown').split('/')[-1]
                target_dir = event_dir / chal_slug
                target_dir.mkdir(exist_ok=True)
                
                new_path = target_dir / filename
                shutil.move(str(file_path), str(new_path))
                
                # Update DB
                # Fix: Use absolute paths for comparison
                rel_path = new_path.resolve().relative_to(Path(os.getcwd()).resolve())
                
                artifact_record = {
                    "filename": filename,
                    "path": str(rel_path),
                    "type": "downloaded_file",
                    "source": "official_website_crawl"
                }
                
                col.update_one(
                    {"_id": best_match["_id"]},
                    {
                        "$push": {"artifacts": artifact_record},
                        "$set": {"scan_status": "scanned_with_files"}
                    }
                )
            else:
                # print(f"  [Skip] '{filename}' - No good match (Best: {best_score:.2f})")
                pass

    print("\nLinking complete.")

if __name__ == "__main__":
    main()
