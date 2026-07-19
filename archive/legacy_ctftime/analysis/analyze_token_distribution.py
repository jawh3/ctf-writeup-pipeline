#!/usr/bin/env python3
"""Analyze token size distribution of writeups to inform model selection."""
import sys
import os
sys.path.append(os.getcwd())

from src.database.connection import get_database, get_collection
import statistics

def estimate_tokens(text):
    """Rough estimate: ~4 chars per token for English text."""
    return len(text) // 4

def analyze_distribution():
    db = get_database()
    col = get_collection(db)  # Uses config default: raw_writeups
    
    print("="*60)
    print("Token Distribution Analysis")
    print("="*60)
    
    total = col.count_documents({})
    print(f"Analyzing {total} documents...\n")
    
    # Get all documents with content
    docs = col.find({
        "$or": [
            {"markdown_content": {"$exists": True, "$ne": ""}},
            {"raw_content": {"$exists": True, "$ne": ""}}
        ]
    })
    
    token_counts = []
    char_counts = []
    
    for doc in docs:
        # Prefer markdown, fallback to raw
        content = doc.get('markdown_content') or doc.get('raw_content') or ""
        if content:
            chars = len(content)
            tokens = estimate_tokens(content)
            char_counts.append(chars)
            token_counts.append(tokens)
    
    if not token_counts:
        print("No content found!")
        return
    
    # Calculate statistics
    token_counts.sort()
    
    print(f"Total documents analyzed: {len(token_counts)}")
    print(f"\n{'='*60}")
    print("TOKEN STATISTICS")
    print(f"{'='*60}")
    print(f"Minimum:     {min(token_counts):,} tokens")
    print(f"Maximum:     {max(token_counts):,} tokens")
    print(f"Mean:        {statistics.mean(token_counts):,.0f} tokens")
    print(f"Median:      {statistics.median(token_counts):,.0f} tokens")
    print(f"\nPercentiles:")
    print(f"  25th:      {token_counts[len(token_counts)//4]:,} tokens")
    print(f"  50th:      {token_counts[len(token_counts)//2]:,} tokens")
    print(f"  75th:      {token_counts[3*len(token_counts)//4]:,} tokens")
    print(f"  90th:      {token_counts[9*len(token_counts)//10]:,} tokens")
    print(f"  95th:      {token_counts[95*len(token_counts)//100]:,} tokens")
    print(f"  99th:      {token_counts[99*len(token_counts)//100]:,} tokens")
    
    # Distribution buckets
    print(f"\n{'='*60}")
    print("DISTRIBUTION BY SIZE")
    print(f"{'='*60}")
    
    buckets = {
        "0-1k tokens": 0,
        "1k-2k tokens": 0,
        "2k-4k tokens": 0,
        "4k-6k tokens": 0,
        "6k-8k tokens": 0,
        "8k+ tokens": 0
    }
    
    for t in token_counts:
        if t < 1000:
            buckets["0-1k tokens"] += 1
        elif t < 2000:
            buckets["1k-2k tokens"] += 1
        elif t < 4000:
            buckets["2k-4k tokens"] += 1
        elif t < 6000:
            buckets["4k-6k tokens"] += 1
        elif t < 8000:
            buckets["6k-8k tokens"] += 1
        else:
            buckets["8k+ tokens"] += 1
    
    for bucket, count in buckets.items():
        pct = (count / len(token_counts)) * 100
        bar = "█" * int(pct / 2)
        print(f"{bucket:15} {count:4} ({pct:5.1f}%) {bar}")
    
    # Model recommendations
    print(f"\n{'='*60}")
    print("MODEL RECOMMENDATIONS")
    print(f"{'='*60}")
    
    # Count how many fit in different context windows
    fit_4k = sum(1 for t in token_counts if t <= 4000)
    fit_6k = sum(1 for t in token_counts if t <= 6000)
    fit_8k = sum(1 for t in token_counts if t <= 8000)
    
    print(f"\nWith 4k context:  {fit_4k}/{len(token_counts)} ({100*fit_4k/len(token_counts):.1f}%) fit")
    print(f"With 6k context:  {fit_6k}/{len(token_counts)} ({100*fit_6k/len(token_counts):.1f}%) fit")
    print(f"With 8k context:  {fit_8k}/{len(token_counts)} ({100*fit_8k/len(token_counts):.1f}%) fit")
    
    print(f"\n{'Hardware: 2x A5000 (48GB VRAM)'}")
    print(f"\nRecommended Models:")
    print(f"\n1. **Qwen2.5-Coder-32B-Instruct (INT4)** [BEST CHOICE]")
    print(f"   - VRAM: ~20-24GB")
    print(f"   - Context: 8k-16k easily")
    print(f"   - Speed: ~2-3x faster than 70B")
    print(f"   - Quality: Excellent for code/CTF tasks")
    print(f"   - Will handle 99%+ of your data")
    
    print(f"\n2. **DeepSeek-Coder-33B-Instruct (INT4)**")
    print(f"   - VRAM: ~20GB")
    print(f"   - Context: 8k-16k")
    print(f"   - Speed: Very fast")
    print(f"   - Quality: Great for code understanding")
    
    print(f"\n3. **Llama-3.1-70B-Instruct (INT4)** [Current]")
    print(f"   - VRAM: ~40-45GB (tight fit)")
    print(f"   - Context: 6k max (limited by VRAM)")
    print(f"   - Speed: Slowest")
    print(f"   - Quality: Best general reasoning")
    print(f"   - Covers {100*fit_6k/len(token_counts):.1f}% at 6k context")
    
    print(f"\n4. **Qwen2.5-Coder-14B-Instruct** [FAST OPTION]")
    print(f"   - VRAM: ~8-10GB")
    print(f"   - Context: 32k possible!")
    print(f"   - Speed: ~5-8x faster than 70B")
    print(f"   - Quality: Very good, slightly lower than 32B")
    
    print(f"\n{'='*60}")
    print("RECOMMENDATION")
    print(f"{'='*60}")
    
    if max(token_counts) <= 6000:
        print("✓ Your data fits comfortably in 6k context")
        print("✓ Switch to Qwen2.5-Coder-32B-Instruct for:")
        print("  - 2-3x faster inference")
        print("  - More headroom for context")
        print("  - Better code understanding")
        print("  - Same/better quality for CTF tasks")
    else:
        pct_over_6k = 100 * sum(1 for t in token_counts if t > 6000) / len(token_counts)
        print(f"⚠ {pct_over_6k:.1f}% of samples exceed 6k tokens")
        print(f"✓ Consider Qwen2.5-Coder-32B-Instruct with 8k context")
        print(f"  OR truncate large samples to 6k tokens")

if __name__ == "__main__":
    analyze_distribution()
