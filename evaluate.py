from __future__ import annotations

import json
import time
from pathlib import Path

from dotenv import load_dotenv

import db
from rag import FoundryLocalProvider, answer_question, detect_intent, normalize


ROOT = Path(__file__).resolve().parent
CASES = [
    {"question": "ÇAP için ortalama kaç olmalı?", "expected": [["2.72", "2,72"], ["70"]]},
    {"question": "Yandal için not ortalaması kaç olmalı?", "expected": [["2.50", "2,50"], ["65"]]},
    {"question": "Dönem kaydı ne zaman yapılır?", "expected": [["eylül"], ["kayıt"]]},
    {"question": "Ders ekleme ve bırakma tarihleri ne zaman?", "expected": [["5 ekim"], ["9 ekim"]]},
    {"question": "Kaybolan öğrenci kimlik kartımı nasıl yenilerim?", "expected": [["kayıp"], ["öğrenci işleri"]]},
    {"question": "Erasmus başvurusu için ortalama kaç olmalı?", "expected": [["2.20", "2,20"]]},
    {"question": "Bugün yemekhanede ne çıkıyor?", "fallback": True},
    {"question": "Kütüphane bugün saat kaça kadar açık?", "fallback": True},
]


def run() -> dict:
    load_dotenv(ROOT / ".env")
    db.init_db()
    provider = FoundryLocalProvider()
    results = []
    for case in CASES:
        question = case["question"]
        started = time.perf_counter()
        result = answer_question(
            question,
            db.search_sources(question, limit=48, intent=detect_intent(question)),
            provider,
        )
        elapsed = round(time.perf_counter() - started, 3)
        normalized_answer = normalize(result["answer"])
        if case.get("fallback"):
            passed = "güvenilir bir yanıt bulamadım" in normalized_answer
        else:
            passed = all(
                any(normalize(value) in normalized_answer for value in alternatives)
                for alternatives in case["expected"]
            )
        results.append({
            "question": question,
            "passed": passed,
            "seconds": elapsed,
            "mode": result["mode"],
            "sources": [source["title"] for source in result["sources"]],
            "answer": result["answer"],
        })
    return {
        "foundry": provider.status(),
        "embedding_index": db.embedding_stats(provider.embedding_model_alias),
        "passed": sum(result["passed"] for result in results),
        "total": len(results),
        "average_seconds": round(sum(result["seconds"] for result in results) / len(results), 3),
        "results": results,
    }


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, indent=2))
