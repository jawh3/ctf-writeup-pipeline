# TODO - Known Issues & Roadmap

## Known Issues

### 1. CTFTime URL Resolution (Design Issue)

**Problem:** The scraper sometimes saves CTFTime intermediate URLs (`/writeup/XXXXX`) instead of following them to external blogs. This happens when:
- The writeup is hosted directly on CTFTime (no external link)
- The external link detection doesn't find a valid URL

**Impact:** 
- Some writeups have shorter content (CTFTime summaries vs full blog posts)
- ~100% of current writeups are "ctftime-hosted" in the data

**Potential Solutions:**
1. Enhance `fetch_writeup_page()` to better detect external URLs
2. Add fallback scraping of CTFTime's inline content
3. Filter/flag CTFTime-hosted writeups differently

**Status:** Documented for Phase 2 consideration. Current data is still usable.

### 2. Potential Duplicates

**Problem:** ~329 potential duplicates based on content size matching.

**Solution:** Run `python3 scripts/maintenance/clean_data.py --apply` to flag duplicates.

### 3. Stub Writeups

**Problem:** ~207 writeups are stubs (<200 chars).

**Solution:** These are automatically flagged by `clean_data.py`.

---

## Roadmap

### Phase 1: Data Collection ✅
- [x] CTFTime scraper
- [x] Metadata extraction
- [x] Content fetching
- [x] Quality validation

### Phase 2: Standardization (In Progress)
- [ ] Token distribution analysis
- [ ] Model selection (Qwen2.5-Coder-32B recommended)
- [ ] LLM-based extraction pipeline
- [ ] Technique library construction

### Phase 3: Training
- [ ] Base model selection
- [ ] Domain adaptation (DAPT)
- [ ] Supervised fine-tuning
- [ ] Process reward model (optional)

### Phase 4: Test-Time Computation
- [ ] MCTS implementation
- [ ] Execution environment
- [ ] Adaptive compute allocation

### Phase 5: Learning Loop
- [ ] Solution distillation
- [ ] Technique library updates
- [ ] RAG integration

### Phase 6: Evaluation
- [ ] Benchmark suite
- [ ] Error analysis
- [ ] Iteration

---

## Quick Fixes Needed

- [ ] Add more external blog URL patterns to scraper
- [ ] Improve GitHub writeup detection
- [ ] Add retry logic for failed content fetches

---

## Notes

Last updated: Phase 1 complete, starting Phase 2