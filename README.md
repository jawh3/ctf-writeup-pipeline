# CTF System 2 Solver

A high-performance pipeline for extracting, standardizing, and analyzing CTF writeups using local LLMs (vLLM) and MongoDB. Part of a PhD research project at FSU building an AI system that can solve CTF challenges by learning from existing writeups.

> [!NOTE]
> This repository has been restructured. Legacy scripts and scraping tools have been moved to the `archive/` directory. The current focus is on the PicoCTF pipeline.

## Current Progress

**Active Pipeline: PicoCTF**
* [x] Challenge scraping (PicoGym)
* [x] Writeup collection (GitHub, Discord)
* [x] Challenge-Writeup matching
* [x] LLM Validation (Solvability assessment)

**Hardware:** Lambda Vector workstation (2x NVIDIA RTX A5000, 48GB VRAM)

## Quick Start

### Initial Setup
```bash
# Python 3.10+ required for vLLM
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### LLM Inference Server
Required for validation tasks.
```bash
# Start vLLM server
./llm.sh
# Wait for "Application startup complete" before proceeding
```

## Project Structure
```
ctf-solver/
├── scripts/
│   ├── pico/                  # Active PicoCTF pipeline
│   │   ├── scrape_picogym.py        # Challenge scraper
│   │   ├── github_api_scraper.py    # Writeup scraper
│   │   ├── validate_challenges.py   # LLM validation
│   │   └── ...
│   ├── llm/                   # LLM server config
│   │   └── start_server.sh
│   ├── maintenance/           # Database utilities
│   │   └── clean_data.py
│   └── install_docker.sh      # Docker setup
│
├── src/                       # Core library
│   ├── database/              # MongoDB connection & models
│   ├── processing/            # Shared logic
│   └── scrapers/              # Base scraper logic
│
├── config/                    # Configuration
│   └── scraper_config.yaml
│
├── data/                      # Data storage (EMPTY — scraped content is not distributed; see "Data Availability")
│   ├── raw/                   # Raw scraped data
│   ├── processed/             # Standardized JSON
│   └── samples/               # Sample outputs
│
├── archive/                   # Archived/Legacy scripts
│   ├── legacy_ctftime/        # Old CTFTime pipeline
│   ├── root_scripts/          # Old convenience scripts (fetch.sh, etc.)
│   └── scripts_archive/       # Other retired scripts
│
├── logs/                      # Log files
└── docs/                      # Documentation
```

## Database Configuration

**MongoDB Settings** (from `config/scraper_config.yaml`):
- Database: `ctf_writeups`
- Collection: `raw_writeups`
- Host: `localhost:27017`

## PicoCTF Workflow

The active workflow is located in `scripts/pico/`.

1. **Scrape Challenges:**
   ```bash
   python3 scripts/pico/scrape_picogym.py
   ```

2. **Scrape Writeups:**
   ```bash
   python3 scripts/pico/github_api_scraper.py
   ```

3. **Validate Data (Requires LLM):**
   ```bash
   ./llm.sh
   # In another terminal:
   python3 scripts/pico/validate_challenges.py
   ```

## Data Availability

This repository contains **pipeline code only**. The scraped writeup corpus and
downloaded challenge artifacts are **not distributed** here — they consist of
third-party content (other events' challenges and community writeups) and are
omitted for both licensing and repository-size reasons. The `data/` directory
ships empty; run the pipeline against your own sources to populate it.

## Acknowledgments

Developed as part of CTF/LLM research at Florida State University. The
writeup-standardization and memory-ingestion components were built in
collaboration with [**@sj21j**](https://github.com/sj21j).

## License & Ethics

- **Educational Research Only:** FSU research project.
- **Ethical Scraping:** Respects robots.txt, rate limits, and identifies via a research user-agent.
- **No Malicious Use:** Code is for CTF education and AI research.
- See [`LICENSE`](LICENSE) for terms.