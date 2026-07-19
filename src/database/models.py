"""
MongoDB models for CTF writeups.
Based on the schema from Step 1.1 of the implementation plan.
"""
from datetime import datetime
from typing import List, Optional, Dict
import hashlib


def create_writeup_document(
    source: str,
    source_url: str,
    ctf_name: str,
    challenge_name: str,
    raw_content: str,
    category: Optional[str] = None,
    difficulty: Optional[str] = None,
    points: Optional[int] = None,
    metadata: Optional[Dict] = None
) -> dict:
    """Create a standardized writeup document for MongoDB."""
    
    # Generate content hash for deduplication
    content_hash = hashlib.sha256(raw_content.encode()).hexdigest()
    
    document = {
        "source": source,
        "source_url": source_url,
        "scraped_at": datetime.utcnow(),
        "ctf_name": ctf_name,
        "challenge_name": challenge_name,
        "category": category,
        "difficulty": difficulty,
        "points": points,
        "raw_content": raw_content,
        "raw_html": None,
        "code_blocks": [],
        "images": [],
        "metadata": metadata or {},
        "content_hash": f"sha256:{content_hash}"
    }
    
    return document
