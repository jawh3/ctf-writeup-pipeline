#!/usr/bin/env python3
"""
Clone GitHub repositories for validated PicoCTF writeups.
This ensures we have the full source code (solution scripts, tools) on disk.

Features:
- Clones only repos associated with USER-VALIDATED writeups
- Deduplicates repos (many writeups can come from one repo)
- Handles rate limits and network errors
- Updates MongoDB with clone status
"""
import sys
import os
import time
import subprocess
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.database.connection import get_database

# Configuration
DATA_DIR = Path("data/repos")
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")

def clone_repo(url: str, dest_path: Path) -> bool:
    """Clone a git repository to the destination path."""
    if dest_path.exists():
        # Already cloned - try to pull updates
        print(f"  [+] Repo exists, pulling updates: {url}")
        try:
            subprocess.run(
                ["git", "-C", str(dest_path), "pull", "--depth=1"],
                capture_output=True,
                check=True,
                timeout=60
            )
            return True
        except subprocess.CalledProcessError:
            print(f"  [!] Pull failed, re-cloning...")
            # If pull fails, remove and re-clone
            import shutil
            shutil.rmtree(dest_path)
    
    # Clone with depth 1 to save space/bandwidth
    print(f"  [+] Cloning: {url}")
    
    # Inject token into URL for authentication if available
    auth_url = url
    if GITHUB_TOKEN and "github.com" in url:
        auth_url = url.replace("https://", f"https://{GITHUB_TOKEN}@")
    
    try:
        subprocess.run(
            ["git", "clone", "--depth=1", auth_url, str(dest_path)],
            capture_output=True,
            check=True,
            timeout=120
        )
        return True
    except subprocess.CalledProcessError as e:
        print(f"  [!] Clone failed: {e.stderr.decode().strip()}")
        return False
    except subprocess.TimeoutExpired:
        print(f"  [!] Clone timed out")
        return False


def main(limit: int = None):
    db = get_database()
    writeups_coll = db.pico_writeups
    repos_coll = db.pico_github_repos
    
    # 1. Identify unique repositories from VALIDATED writeups
    # Only clone repos that actually contain useful data
    print("[*] Identifying relevant repositories...")
    
    pipeline = [
        # Filter for valid matches only
        {"$match": {"llm_match_valid": True}},
        # Group by parent repo URL
        {"$group": {"_id": "$parent_repo_url", "count": {"$sum": 1}}}
    ]
    
    unique_repos = list(writeups_coll.aggregate(pipeline))
    print(f"[*] Found {len(unique_repos)} unique repositories containing validated writeups")
    
    # 2. Clone them
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    
    success_count = 0
    fail_count = 0
    
    if limit:
        unique_repos = unique_repos[:limit]
        print(f"[*] Limiting to {limit} repos")
    
    for i, repo in enumerate(unique_repos):
        repo_url = repo["_id"]
        if not repo_url or "github.com" not in repo_url:
            continue
            
        # Extract owner/name for folder structure
        # https://github.com/owner/name -> owner_name
        try:
            parts = repo_url.rstrip("/").split("/")
            owner = parts[-2]
            name = parts[-1]
            folder_name = f"{owner}_{name}"
            dest_path = DATA_DIR / folder_name
        except IndexError:
            print(f"[!] Invalid URL format: {repo_url}")
            continue
            
        print(f"\n[{i+1}/{len(unique_repos)}] Processing {owner}/{name} ({repo['count']} writeups)...")
        
        if clone_repo(repo_url, dest_path):
            success_count += 1
            # Update repo status in DB
            repos_coll.update_one(
                {"url": repo_url},
                {"$set": {
                    "cloned_at": datetime.utcnow(),
                    "clone_status": "success",
                    "local_path": str(dest_path)
                }},
                upsert=True
            )
        else:
            fail_count += 1
            repos_coll.update_one(
                {"url": repo_url},
                {"$set": {
                    "last_clone_attempt": datetime.utcnow(),
                    "clone_status": "failed"
                }},
                upsert=True
            )
            
        # Be nice to GitHub
        time.sleep(1)
        
    print("\n=== CLONE COMPLETE ===")
    print(f"Success: {success_count}")
    print(f"Failed: {fail_count}")
    print(f"Data directory: {DATA_DIR.absolute()}")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Clone validated PicoCTF repositories")
    parser.add_argument("--limit", "-l", type=int, help="Limit number of repos to clone")
    args = parser.parse_args()
    
    main(limit=args.limit)
