
#!/usr/bin/env python3
"""
Runs the Artifact Scanner on unique challenges.
Iterates through the 'challenges' collection and clones repos from linked writeups.
"""
import sys
import os
from datetime import datetime

# Add project root to path
sys.path.append(os.getcwd())

from src.database.connection import get_database, get_collection
from src.scrapers.repo_scanner import RepoScanner

def main():
    db = get_database()
    col_challenges = db["challenges"]
    col_writeups = get_collection(db) # raw_writeups
    
    scanner = RepoScanner()
    
    # 1. Find challenges that don't have artifacts yet
    # Or challenges that haven't been scanned
    query = {"artifacts": {"$size": 0}, "scan_status": {"$ne": "scanned"}}
    challenges = list(col_challenges.find(query))
    
    print(f"--- Artifact Scanning Pipeline ---")
    print(f"Found {len(challenges)} challenges to scan.\n")
    
    for chal in challenges:
        challenge_name = chal.get('name', 'Unknown')
        challenge_slug = chal.get('slug', 'unknown')
        event_slug = challenge_slug.split('/')[0] if '/' in challenge_slug else 'misc'
        
        print(f"-> Processing: {challenge_name} ({chal.get('event')})")
        
        # 2. Check for Official Repo (from Event Hunter)
        official_repo = chal.get('potential_official_repo')
        if official_repo:
            print(f"    [INFO] Scanning Official Repo: {official_repo}")
            artifacts = scanner.scan_repository(official_repo, event_slug, challenge_slug.split('/')[-1])
            if artifacts:
                col_challenges.update_one(
                    {"_id": chal["_id"]},
                    {
                        "$set": {
                            "artifacts": artifacts,
                            "scan_status": "scanned",
                            "last_scan": datetime.utcnow(),
                            "canonical_repo": official_repo
                        }
                    }
                )
                print(f"    [SUCCESS] Found {len(artifacts)} artifacts from Official Repo.")
                continue # Done with this challenge

        # 3. Find linked writeups to get a URL
        writeups = list(col_writeups.find({"challenge_id": chal["_id"]}))
        
        found_any = False
        for w in writeups:
            # We look for source_url or external_url
            url = w.get('source_url') or w.get('external_url')
            
            if url and "github.com" in url:
                artifacts = scanner.scan_repository(url, event_slug, challenge_slug.split('/')[-1])
                
                if artifacts:
                    # Success! Update Challenge
                    col_challenges.update_one(
                        {"_id": chal["_id"]},
                        {
                            "$set": {
                                "artifacts": artifacts,
                                "scan_status": "scanned",
                                "last_scan": datetime.utcnow(),
                                "canonical_repo": url
                            }
                        }
                    )
                    print(f"    [SUCCESS] Found {len(artifacts)} artifacts.")
                    found_any = True
                    break # Only need to scan one repo for this challenge
        
        if not found_any:
            # Mark as scanned even if nothing found so we don't repeat
            col_challenges.update_one(
                {"_id": chal["_id"]},
                {"$set": {"scan_status": "scanned", "last_scan": datetime.utcnow()}}
            )
            print("    [INFO] No GitHub links found or no artifacts in repo.")

    print("\nScan complete!")

if __name__ == "__main__":
    main()
