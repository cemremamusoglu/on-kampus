from __future__ import annotations

import argparse
import json
from pathlib import Path

from dotenv import load_dotenv

import db
from rag import FoundryLocalProvider


ROOT = Path(__file__).resolve().parent


def priority(source: dict) -> tuple[int, int]:
    category = source.get("category", "").lower()
    important = any(
        marker in category
        for marker in ("takvim", "çap", "yandal", "erasmus", "belge", "kayıt", "ücret")
    )
    return (0 if source.get("source_type") == "manual" else 1, 0 if important else 1)


def main() -> None:
    parser = argparse.ArgumentParser(description="Foundry Local ile kalıcı SQLite embedding indeksi oluşturur.")
    parser.add_argument("--limit", type=int, default=24, help="İndekslenecek azami aktif kaynak")
    parser.add_argument("--source-id", type=int, action="append", dest="source_ids")
    args = parser.parse_args()

    load_dotenv(ROOT / ".env")
    db.init_db()
    provider = FoundryLocalProvider()
    if not provider.enabled:
        raise SystemExit("FOUNDRY_LOCAL_ENABLED=1 olmadan embedding indeksi oluşturulamaz.")

    sources = db.list_sources(active_only=True)
    if args.source_ids:
        wanted = set(args.source_ids)
        sources = [source for source in sources if source["id"] in wanted]
    else:
        sources.sort(key=priority)
    result = provider.index_sources(sources, limit=max(1, args.limit), strict=False)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
