# Bibleome Web (`bibleome/bibleome-web`)

Full-stack web application and production frontend for **Bibleome** (`bibleome.com` / `zh.bibleome.com`) — an evidence-based, open-data computational Bible study platform.

> **Note**: Looking for the lightweight, self-contained SQLite + simplified SPA edition? See [`bibleome/bibleome`](https://github.com/bibleome/bibleome) (`pip install bibleome`).

## Architecture

- **`api/`** — Full FastAPI backend (read-only public Bible/KG/OIA/Search/Timeline/Theology/Hashtag/Answer/Movie routes + Guest-First HttpOnly-cookie auth & sync).
- **`web/`** — Full bilingual (`zh/` + `en/`) static frontend:
  - Unified 3-Tab Search (`#/q`: Scripture + AI Intent Canvas + Evidence Q&A)
  - Inductive OIA Study, Original Hebrew/Greek Morphology & Interlinear
  - Bottom-up Evidence Q&A (`/answer/`)
  - 3,054 Biblical Character Parameters & 288 Core + 26 Era Archetype Seed Registry (`/character_list/`, `/character/`)
  - 13-Domain Visual & Cinematography Parameters (`/visual/`, `/movie/`)
  - Historical Timeline (`/timeline/`), Interactive Map (`/map/`), Concept Tree (`/tree/`), Theology Deposit (`/theology/`), Dual-Layer Hashtags (`/hashtags/`)
- **`pipelines/`** — Character parameters (`character_params/`), visual parameters (`visual_params/`), deterministic `seed_registry.py` (288 Core + 26 Era Archetypes), and bilingual story script pipeline (`movie_pipeline/`).
- **`db/schema.sql`** — Clean MySQL 8.0 table definitions (**schema only, zero user/log rows**).
- **`deploy/`** — `Dockerfile`, `docker-compose.yml`, and hardened `nginx.conf` (CSP, HSTS, `nosniff`, `.bak`/`.env` denial).

## Quick Start (Docker)

```bash
cp .env.example .env
# Edit .env with your MySQL password and JWT secret
python3 scripts/fetch_assets.py --download
docker compose -f deploy/docker-compose.yml up -d --build
```

Then open `http://localhost:8080/` (Chinese) or `http://localhost:8080/en/` (English).

## Large Media & Data Policy

- Public-domain Bible texts, OIA JSONL, and visual catalogs are distributed via [`bibleome/bibleome-data`](https://github.com/bibleome/bibleome-data) Releases and Hugging Face (`bibleome`).
- Generated MP4 videos (`videos/`) and 2×2 white seed plate PNGs (`seed_plates/`) are excluded from Git; configure `VIDEO_BASE_URL` or generate locally via the pipelines.

## License & Trademark

- Code is licensed under **GNU AGPL-3.0** (see `LICENSE`).
- The **Bibleome** name and logos remain trademarks of the Bibleome project; forks must not impersonate official `bibleome.com` / `bibleome.org` properties.
