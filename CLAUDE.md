# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

PONIP Scraper — a Python scraper that downloads a CSV of real estate auction listings from FINA's PONIP platform (ponip.fina.hr), filters them by city, property type, and max price, stores matches in a database, and sends Telegram notifications for new listings.

## Running

```bash
cd ponip_scraper
pip install -r requirements.txt
python lean.py
```

- **Production**: Set `ENVIRONMENT=production` and `DATABASE_URL` env vars. Uses PostgreSQL (psycopg2).
- **Development**: Defaults to SQLite (`test_database.db` in cwd). On Windows, `config.dev.json` overrides `config.json` values.
- **Credentials**: Telegram API token and chat ID live in `creds.py` (gitignored, must be created locally).

## Architecture

All code lives in `ponip_scraper/`:

- **`lean.py`** — Entry point. Downloads CSV, parses semicolon-delimited rows, filters by date/city/property-type/price, persists new entries via SQLAlchemy `session.merge()`, sends Telegram alerts. Tracks already-processed IDs in a flat file (`idevi`).
- **`data.py`** — SQLAlchemy ORM model `Nekretnina` (table: `properties`) using `declarative_base`. Also a `@dataclass`.
- **`configurator.py`** — Loads `config.json` (and `config.dev.json` on Windows) and validates required keys.
- **`config.json`** — Filter settings: city list (`gradovi`), property types (`vrsta_nekretnine`), `max_price`, paths, CSV URL.

## Key Details

- CSV fields are semicolon-separated (`;`) with 26 expected columns, parsed with `csv.reader` (quoted descriptions contain `;` and line breaks, so one record can span several lines; the reader strips the quotes).
- The `idevi` file is the deduplication mechanism — each processed listing ID is appended, and the file is rewritten after each run.
- The git repo root is `ponip_scraper/` (one level down from the working directory).
