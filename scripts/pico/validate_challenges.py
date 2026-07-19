#!/usr/bin/env python3
"""
Validate PicoCTF challenges using LLM to ensure they have sufficient information
for use as training data.

Checks:
1. Description is present and meaningful
2. Required files are available locally
3. No expired/dynamic resources (netcat ports, temp URLs)
4. Challenge is solvable with available information

Requires: vLLM server running (./llm.sh)
"""
import sys
import json
import argparse
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

import requests

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.database.connection import get_database

# vLLM server endpoint
VLLM_URL = "http://localhost:8000/v1/chat/completions"
MODEL_NAME = "Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8"

# Rate limiting
REQUESTS_PER_MINUTE = 20
REQUEST_DELAY = 60.0 / REQUESTS_PER_MINUTE


VALIDATION_PROMPT = """You are validating a CTF challenge for training data quality.

**Challenge Information:**
- Name: {name}
- Category: {category}
- Points: {points}
- Description: {description}

**Available Files (DOWNLOADED AND READY TO USE):**
{files_info}

**Hints:**
{hints_info}

**Your Task:**
Determine if this challenge can be used for training an AI CTF solver.

IMPORTANT GUIDELINES:
1. If files are marked as "✓ DOWNLOADED" - they ARE available and complete. Trust this.
2. A challenge is VALID if:
   - The description explains the goal (even if brief)
   - Required files (binaries, source, images, zips) are downloaded
3. A challenge is EXPIRED only if it REQUIRES a live connection (netcat, SSH) with no offline alternative
4. Web challenges with downloaded HTML/source are VALID (we can analyze the code)
5. Be LENIENT - if in doubt, mark as valid

**Respond in JSON format ONLY:**
{{
  "status": "valid" | "incomplete" | "expired",
  "reason": "1-2 sentence explanation",
  "missing": ["list", "of", "missing", "items"],
  "usable_for_training": true | false
}}

Status meanings:
- "valid": Can be used for training (files available, goal is clear)
- "incomplete": Critical files truly missing (not just 'incomplete' page downloads)
- "expired": REQUIRES live server/netcat with NO downloaded files"""


def format_files(files: list) -> str:
    """Format file info for prompt - clearly indicate files are available."""
    if not files:
        return "No files listed"
    
    lines = []
    for f in files:
        text = f.get('text', 'Unnamed file')
        url = f.get('url', '')
        local = f.get('local_path')
        error = f.get('download_error')
        
        if local and Path(local).exists():
            size = Path(local).stat().st_size
            ext = Path(local).suffix or 'unknown'
            # Show file type and confirm availability
            if size > 1000000:
                size_str = f"{size/1024/1024:.1f}MB"
            elif size > 1000:
                size_str = f"{size/1024:.1f}KB"
            else:
                size_str = f"{size}B"
            lines.append(f"- {text}: ✓ DOWNLOADED ({ext} file, {size_str})")
        elif error:
            lines.append(f"- {text}: ✗ FAILED ({error})")
        elif local:
            lines.append(f"- {text}: ✗ NOT DOWNLOADED")
        else:
            lines.append(f"- {text}: URL only (not downloaded)")
    
    return "\n".join(lines) if lines else "No files listed"


def format_hints(hints: list) -> str:
    """Format hints for prompt."""
    if not hints:
        return "No hints available"
    return "\n".join(f"- {h}" for h in hints)


def call_llm(prompt: str, max_retries: int = 3) -> Optional[dict]:
    """Call vLLM server with retry logic."""
    
    payload = {
        "model": MODEL_NAME,
        "messages": [
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.1,
        "max_tokens": 500,
        "extra_body": {"chat_template_kwargs": {"enable_thinking": False}}
    }
    
    for attempt in range(max_retries):
        try:
            response = requests.post(VLLM_URL, json=payload, timeout=60)
            
            if response.status_code == 200:
                content = response.json()['choices'][0]['message']['content']
                
                # Parse JSON from response
                # Handle potential markdown code blocks
                if '```json' in content:
                    content = content.split('```json')[1].split('```')[0]
                elif '```' in content:
                    content = content.split('```')[1].split('```')[0]
                
                content = content.strip()
                return json.loads(content)
            else:
                print(f"      LLM error: {response.status_code}")
                
        except json.JSONDecodeError as e:
            print(f"      JSON parse error: {e}")
            print(f"      Raw content: {content[:200]}...")
        except requests.exceptions.Timeout:
            print(f"      Timeout (attempt {attempt + 1})")
        except Exception as e:
            print(f"      Error: {e}")
        
        time.sleep(2)
    
    return None


def validate_challenge(challenge: dict) -> dict:
    """Validate a single challenge."""
    
    prompt = VALIDATION_PROMPT.format(
        name=challenge.get('name', 'Unknown'),
        category=challenge.get('category', 'Unknown'),
        points=challenge.get('points', 'Unknown'),
        description=challenge.get('description', 'No description'),
        files_info=format_files(challenge.get('files', [])),
        hints_info=format_hints(challenge.get('hints', []))
    )
    
    result = call_llm(prompt)
    
    if result:
        return {
            'validation_status': result.get('status', 'error'),
            'validation_reason': result.get('reason', 'Unknown'),
            'validation_missing': result.get('missing', []),
            'usable_for_training': result.get('usable_for_training', False),
            'validated_at': datetime.utcnow()
        }
    else:
        return {
            'validation_status': 'error',
            'validation_reason': 'LLM call failed',
            'validation_missing': [],
            'usable_for_training': False,
            'validated_at': datetime.utcnow()
        }


def main(dry_run: bool = False, limit: int = None, stats_only: bool = False):
    db = get_database()
    collection = db.pico_challenges
    
    if stats_only:
        print("=== VALIDATION STATISTICS ===")
        total = collection.count_documents({})
        validated = collection.count_documents({'validation_status': {'$exists': True}})
        valid = collection.count_documents({'validation_status': 'valid'})
        incomplete = collection.count_documents({'validation_status': 'incomplete'})
        expired = collection.count_documents({'validation_status': 'expired'})
        error = collection.count_documents({'validation_status': 'error'})
        usable = collection.count_documents({'usable_for_training': True})
        
        print(f"Total challenges: {total}")
        print(f"Validated: {validated}")
        print(f"  - Valid: {valid}")
        print(f"  - Incomplete: {incomplete}")
        print(f"  - Expired: {expired}")
        print(f"  - Error: {error}")
        print(f"Usable for training: {usable}")
        
        # Show reasons for non-valid
        if incomplete > 0 or expired > 0:
            print("\nSample issues:")
            for doc in collection.find({'validation_status': {'$in': ['incomplete', 'expired']}}).limit(10):
                print(f"  [{doc['validation_status']}] {doc['name']}: {doc.get('validation_reason', 'N/A')}")
        
        return
    
    # Check LLM server
    try:
        response = requests.get("http://localhost:8000/health", timeout=5)
        if response.status_code != 200:
            print("[!] LLM server not healthy. Start with: ./llm.sh")
            return
    except:
        print("[!] LLM server not running. Start with: ./llm.sh")
        return
    
    print("[*] LLM server is running")
    
    # Get challenges to validate
    query = {'validation_status': {'$exists': False}}
    challenges = list(collection.find(query))
    
    if limit:
        challenges = challenges[:limit]
    
    print(f"[*] Challenges to validate: {len(challenges)}")
    
    if dry_run:
        print("[!] Dry run - showing first challenge only")
        if challenges:
            c = challenges[0]
            print(f"\nChallenge: {c['name']}")
            print(f"Category: {c.get('category')}")
            print(f"Description: {c.get('description', '')[:200]}...")
            print(f"Files: {format_files(c.get('files', []))}")
        return
    
    validated = 0
    valid_count = 0
    
    for i, challenge in enumerate(challenges):
        print(f"\n[{i+1}/{len(challenges)}] {challenge['name']}")
        
        result = validate_challenge(challenge)
        
        print(f"   Status: {result['validation_status']}")
        print(f"   Reason: {result['validation_reason']}")
        
        # Update database
        collection.update_one(
            {'_id': challenge['_id']},
            {'$set': result}
        )
        
        validated += 1
        if result['validation_status'] == 'valid':
            valid_count += 1
        
        # Rate limiting
        time.sleep(REQUEST_DELAY)
    
    print(f"\n=== COMPLETE ===")
    print(f"Validated: {validated}")
    print(f"Valid: {valid_count}")


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--dry-run', '-n', action='store_true')
    parser.add_argument('--limit', '-l', type=int)
    parser.add_argument('--stats', action='store_true', help='Show validation statistics')
    args = parser.parse_args()
    
    main(dry_run=args.dry_run, limit=args.limit, stats_only=args.stats)
