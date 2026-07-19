#!/usr/bin/env python3
"""Inspect collected writeups to understand their structure."""
import sys
import os
sys.path.append(os.getcwd())

from src.database.connection import get_database, get_collection
import random


def main():
    db = get_database()
    collection = get_collection(db)  # Uses config default: raw_writeups
    
    # Get a random sample
    all_docs = list(collection.find())
    
    if not all_docs:
        print("No documents found in collection!")
        return
        
    samples = random.sample(all_docs, min(5, len(all_docs)))
    
    print("=" * 70)
    print("SAMPLE WRITEUPS - Manual Inspection")
    print("=" * 70)
    
    for i, doc in enumerate(samples, 1):
        print(f"\n{'='*70}")
        print(f"SAMPLE {i}")
        print(f"{'='*70}")
        print(f"CTF: {doc.get('ctf_name', 'Unknown')}")
        print(f"Challenge: {doc.get('challenge_name', 'Unknown')}")
        print(f"Category: {doc.get('category', 'None')}")
        print(f"Tags: {doc.get('metadata', {}).get('tags', [])}")
        print(f"Source: {doc.get('source_url', 'Unknown')}")
        
        # Get content (prefer markdown, fallback to raw)
        content = doc.get('markdown_content') or doc.get('raw_content') or ""
        
        print(f"\nContent preview (first 500 chars):")
        print("-" * 70)
        print(content[:500] if content else "(No content)")
        print("-" * 70)
        
        # Check for obvious code blocks
        if content:
            if '```' in content:
                print("✓ Contains markdown code blocks")
            if '<code>' in content or '<pre>' in content:
                print("✓ Contains HTML code blocks")
            if 'def ' in content or 'function ' in content or 'int main' in content:
                print("✓ Likely contains code")
    
    print(f"\n{'='*70}")
    print("KEY OBSERVATIONS TO NOTE:")
    print("="*70)
    print("1. What format are writeups in? (HTML, Markdown, plain text)")
    print("2. How is code embedded? (fenced blocks, HTML, inline)")
    print("3. Are there images/diagrams we need to handle?")
    print("4. How detailed are the explanations?")
    print("5. What tools/commands are commonly used?")


if __name__ == "__main__":
    main()
