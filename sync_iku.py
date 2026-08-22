from __future__ import annotations

import argparse
import json

import db
from iku_sources import sync_official_sources


def main() -> None:
    parser = argparse.ArgumentParser(description="Synchronize public official IKU web sources.")
    parser.add_argument("--max-pages", type=int, default=2500)
    parser.add_argument("--include-english", action="store_true")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    db.init_db()
    result = sync_official_sources(
        max_pages=max(1, min(args.max_pages, 3000)),
        include_english=args.include_english,
        workers=max(1, min(args.workers, 6)),
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
