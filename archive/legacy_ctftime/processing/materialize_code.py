#!/usr/bin/env python3
"""
Materialize Code Artifacts.
Extracts 'Challenge Source Code' from standardized writeups and saves them as files.
This converts text-based code blocks into actual training artifacts.
"""
import sys
import os
import hashlib
from pathlib import Path
from datetime import datetime

# Add project root to path
sys.path.append(os.getcwd())

from src.database.connection import get_database, get_collection

# Heuristics for "Challenge Code" vs "Solver Code"
CHALLENGE_INDICATORS = [
    "main.c", "vuln.c", "chall.c", 
    "server.py", "app.py", "main.py", 
    "Dockerfile", "docker-compose.yml",
    "index.php", "config.php",
    "contract.sol", 
    "#include", "flask", "django", "express", "void main(", "int main("
]

SOLVER_INDICATORS = [
    "solve.py", "exploit.py", "poc.py", 
    "pwn.remote", "requests.get", "requests.post",
    "from pwn import", "import pwn"
]

def is_challenge_code(block):
    """Decide if a code block is challenge source or solver."""
    desc = block.get('description', '').lower()
    content = block.get('content', '')
    lang = block.get('language', '')
    
    # 1. Check Description (LLM hint)
    if "solver" in desc or "exploit" in desc or "solution" in desc:
        return False
    if "source" in desc or "vulnerable" in desc or "challenge" in desc:
        return True
        
    # 2. Check Content Indicators
    # If it looks like a solver, reject it
    if any(i in content for i in SOLVER_INDICATORS):
        return False
        
    # If it looks like source, accept it
    if any(i in content for i in CHALLENGE_INDICATORS):
        return True
        
    return False

def main():
    db = get_database()
    col_writeups = get_collection(db)
    col_challenges = db["challenges"]
    
    artifacts_root = Path("data/artifacts")
    
    print("--- Materializing Synthetic Artifacts ---")
    
    # Find writeups that have standardized data
    cursor = col_writeups.find({"processed_status": "standardized"})
    
    total_materialized = 0
    challenges_updated = 0
    
    for doc in cursor:
        data = doc.get('standardized_data', {})
        code_blocks = data.get('extracted_code', [])
        
        if not code_blocks:
            continue
            
        challenge_id = doc.get('challenge_id')
        if not challenge_id:
            continue
            
        # Get Challenge Info for path
        chal = col_challenges.find_one({"_id": challenge_id})
        if not chal:
            continue
            
        event_slug = chal.get('slug', 'unknown').split('/')[0]
        chal_slug = chal.get('slug', 'unknown').split('/')[-1]
        
        target_dir = artifacts_root / event_slug / chal_slug / "src"
        
        new_artifacts = []
        
        for i, block in enumerate(code_blocks):
            if is_challenge_code(block):
                # We found source code!
                ext = block.get('language', 'txt').replace('python', 'py').replace('c++', 'cpp')
                if '.' not in ext: ext = f".{ext}"
                
                filename = f"source_{i}{ext}"
                target_dir.mkdir(parents=True, exist_ok=True)
                
                file_path = target_dir / filename
                
                # Write file
                with open(file_path, 'w') as f:
                    f.write(block['content'])
                    
                # Hash
                file_hash = hashlib.sha256(block['content'].encode()).hexdigest()
                
                # Fix: Use absolute paths for comparison
                rel_path = file_path.resolve().relative_to(Path(os.getcwd()).resolve())
                
                new_artifacts.append({
                    "filename": filename,
                    "path": str(rel_path),
                    "type": "synthetic_source",
                    "hash": f"sha256:{file_hash}",
                    "description": block.get('description')
                })
                
                total_materialized += 1
        
        if new_artifacts:
            # Update Challenge with new artifacts (append, don't overwrite)
            col_challenges.update_one(
                {"_id": challenge_id},
                {"$push": {"artifacts": {"$each": new_artifacts}}}
            )
            challenges_updated += 1
            print(f"  [+] {chal.get('name')}: Extracted {len(new_artifacts)} source files.")

    print(f"\nSummary:")
    print(f" - Challenges enriched: {challenges_updated}")
    print(f" - Total files created: {total_materialized}")

if __name__ == "__main__":
    main()
