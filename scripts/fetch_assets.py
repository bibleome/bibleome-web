#!/usr/bin/env python3
"""Fetch public datasets & visual/character JSON packs from bibleome/bibleome-data Releases or Hugging Face.

Heavy binary assets (seed_plates, OIA MP4 videos, vector caches) are intentionally excluded from Git.
Run this helper after cloning to download public-domain datasets and JSON catalogs.
"""

from __future__ import annotations

import argparse
import json
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RELEASES_API = "https://api.github.com/repos/bibleome/bibleome-data/releases/latest"


def main() -> int:
    ap = argparse.ArgumentParser(description="Inspect or download latest bibleome-data release assets.")
    ap.add_argument("--download", action="store_true", help="Download release assets into ./data/")
    args = ap.parse_args()

    req = urllib.request.Request(RELEASES_API, headers={"User-Agent": "bibleome-web-fetch/1.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        rel = json.loads(resp.read().decode("utf-8"))

    print(f"Latest bibleome-data release: {rel.get('tag_name')} ({rel.get('html_url')})")
    assets = rel.get("assets") or []
    for a in assets:
        mb = round(a.get("size", 0) / (1024 * 1024), 2)
        print(f"  - {a['name']} ({mb} MB) -> {a['browser_download_url']}")

    if args.download:
        out_dir = ROOT / "data"
        out_dir.mkdir(parents=True, exist_ok=True)
        for a in assets:
            dst = out_dir / a["name"]
            print(f"Downloading {a['name']} -> {dst} ...")
            urllib.request.urlretrieve(a["browser_download_url"], dst)
        print("Done.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
