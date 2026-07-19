# LLM Validation Pipeline

## Phase 0: Script Cleanup ✅
- [x] Archive obsolete scripts (4 → `scripts/pico/archive/`)
- [x] Update project docs with PicoCTF pipeline docs
- [x] Create `scripts/pico/archive/`

## Phase 1: Challenge Validation
- [x] Create `validate_challenges.py`
- [ ] Run on all 440 challenges
- [ ] Mark invalid/incomplete challenges
- [ ] Generate validation report

## Phase 2: Writeup Verification  
- [ ] Create `validate_writeups.py`
- [ ] Run on high-suspicion matches (Reverse, Flags, etc.) first
- [ ] Run on all 4,355 writeups
- [ ] Reallocate mismatched writeups or mark as invalid

## Verification
- [ ] Check contamination reduction
- [ ] Verify training-ready data quality
