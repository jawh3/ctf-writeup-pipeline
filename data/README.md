# data/

This directory is intentionally empty in the public repository.

The scraped writeup corpus and downloaded challenge artifacts are **not
distributed** — they are third-party content (other CTF events' challenges and
community writeups) and are excluded for licensing and size reasons.

Running the pipeline (see the top-level `README.md`) populates:

- `raw/` — raw scraped writeups
- `processed/` — LLM-standardized JSON
- `samples/` — sample outputs

All contents except these `.gitkeep`/`README.md` markers are git-ignored.
