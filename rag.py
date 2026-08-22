from __future__ import annotations

import math
import os
import re
import threading
from collections import Counter
from dataclasses import dataclass


TURKISH_STOPWORDS = {
    "acaba", "ama", "ancak", "bana", "ben", "bir", "bu", "da", "daha", "de",
    "diye", "en", "gibi", "hakkında", "hangi", "için", "ile", "ise", "mı", "mi",
    "mu", "mü", "nasıl", "ne", "neden", "nerede", "olan", "olarak", "olur", "ve",
    "veya", "ya", "yapabilirim", "var", "nedir", "öğrenmek", "istiyorum",
}


def normalize(text: str) -> str:
    table = str.maketrans({"I": "ı", "İ": "i"})
    return text.translate(table).lower()


def tokens(text: str) -> list[str]:
    words = re.findall(r"[a-zçğıöşü0-9]+", normalize(text))
    return [word for word in words if len(word) > 1 and word not in TURKISH_STOPWORDS]


def chunk_text(text: str, size: int = 760, overlap: int = 100) -> list[str]:
    cleaned = re.sub(r"\s+", " ", text).strip()
    if not cleaned:
        return []
    sentences = re.split(r"(?<=[.!?])\s+", cleaned)
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        if current and len(current) + len(sentence) + 1 > size:
            chunks.append(current.strip())
            current = (current[-overlap:] + " " + sentence).strip()
        else:
            current = f"{current} {sentence}".strip()
    if current:
        chunks.append(current)
    return chunks


@dataclass
class Match:
    source: dict
    chunk: str
    score: float


def lexical_retrieve(question: str, sources: list[dict], top_k: int = 4) -> list[Match]:
    records: list[tuple[dict, str, list[str]]] = []
    for source in sources:
        for chunk in chunk_text(source["content"]):
            records.append((source, chunk, tokens(f'{source["title"]} {source["category"]} {chunk}')))
    if not records:
        return []

    query_tokens = tokens(question)
    if not query_tokens:
        return []
    document_frequency = Counter()
    for _, _, record_tokens in records:
        document_frequency.update(set(record_tokens))

    matches: list[Match] = []
    total = len(records)
    normalized_question = normalize(question)
    for source, chunk, record_tokens in records:
        counts = Counter(record_tokens)
        score = 0.0
        for term in query_tokens:
            if counts[term]:
                idf = math.log((total + 1) / (document_frequency[term] + 0.5)) + 1
                score += (1 + math.log(counts[term])) * idf
        title = normalize(source["title"])
        category = normalize(source["category"])
        score += sum(2.4 for term in set(query_tokens) if term in title)
        score += sum(1.4 for term in set(query_tokens) if term in category)
        if normalized_question in normalize(chunk):
            score += 4
        if score > 0:
            matches.append(Match(source, chunk, score / max(1, len(set(query_tokens)))))

    matches.sort(key=lambda item: item.score, reverse=True)
    unique: list[Match] = []
    seen = set()
    for match in matches:
        key = (match.source["id"], match.chunk)
        if key not in seen:
            unique.append(match)
            seen.add(key)
        if len(unique) == top_k:
            break
    return unique


class FoundryLocalProvider:
    """Microsoft Foundry Local SDK bağlantısı; yalnızca açıkça etkinleştirilince yüklenir."""

    _lock = threading.Lock()
    _ready = False

    def __init__(self):
        self.enabled = os.getenv("FOUNDRY_LOCAL_ENABLED", "0") == "1"
        self.chat_client = None
        self.embedding_client = None
        self.chat_model = None
        self.embedding_model = None

    def initialize(self) -> None:
        if not self.enabled or self._ready:
            return
        with self._lock:
            if self._ready:
                return
            from foundry_local_sdk import Configuration, FoundryLocalManager

            FoundryLocalManager.initialize(Configuration(app_name="on_kampus"))
            manager = FoundryLocalManager.instance
            self.embedding_model = manager.catalog.get_model(
                os.getenv("FOUNDRY_EMBEDDING_MODEL", "qwen3-embedding-0.6b")
            )
            self.embedding_model.download()
            self.embedding_model.load()
            self.embedding_client = self.embedding_model.get_embedding_client()

            self.chat_model = manager.catalog.get_model(
                os.getenv("FOUNDRY_CHAT_MODEL", "qwen2.5-0.5b")
            )
            self.chat_model.download()
            self.chat_model.load()
            self.chat_client = self.chat_model.get_chat_client()
            self._ready = True

    @staticmethod
    def cosine(a: list[float], b: list[float]) -> float:
        dot = sum(x * y for x, y in zip(a, b))
        norm_a = math.sqrt(sum(x * x for x in a))
        norm_b = math.sqrt(sum(x * x for x in b))
        return dot / (norm_a * norm_b) if norm_a and norm_b else 0.0

    def semantic_rerank(self, question: str, matches: list[Match]) -> list[Match]:
        self.initialize()
        if not self._ready or not matches:
            return matches
        query_vector = self.embedding_client.generate_embedding(question).data[0].embedding
        response = self.embedding_client.generate_embeddings([match.chunk for match in matches])
        for match, item in zip(matches, response.data):
            match.score = 0.35 * match.score + 0.65 * self.cosine(query_vector, item.embedding)
        return sorted(matches, key=lambda item: item.score, reverse=True)

    def answer(self, question: str, matches: list[Match]) -> str | None:
        self.initialize()
        if not self._ready:
            return None
        context = "\n\n".join(
            f"[Kaynak {index + 1}: {match.source['title']}]\n{match.chunk}"
            for index, match in enumerate(matches)
        )
        messages = [
            {
                "role": "system",
                "content": (
                    "Sen On Kampüs öğrenci asistanısın. Yalnızca aşağıdaki kaynak bağlamını kullan. "
                    "Yanıtı Türkçe, açık ve kısa ver. Her önemli iddiadan sonra [Kaynak N] yaz. "
                    "Bilgi bağlamda yoksa bunu açıkça söyle ve öğrenci işlerine yönlendir. "
                    "Tarih veya koşul uydurma.\n\n" + context
                ),
            },
            {"role": "user", "content": question},
        ]
        pieces = []
        for chunk in self.chat_client.complete_streaming_chat(messages):
            content = chunk.choices[0].delta.content
            if content:
                pieces.append(content)
        return "".join(pieces).strip()


def extractive_answer(matches: list[Match]) -> str:
    if not matches or matches[0].score < 0.7:
        return (
            "Yüklenen kaynaklarda bu soruya güvenilir bir yanıt bulamadım. "
            "Güncel ve kesin bilgi için öğrenci işleri birimiyle iletişime geçmeni öneririm."
        )
    selected = matches[:2]
    paragraphs = []
    for index, match in enumerate(selected, start=1):
        sentences = re.split(r"(?<=[.!?])\s+", match.chunk)
        excerpt = " ".join(sentences[:3]).strip()
        paragraphs.append(f"{excerpt} [Kaynak {index}]")
    return "Kaynaklara göre:\n\n" + "\n\n".join(paragraphs)


def answer_question(question: str, sources: list[dict], provider: FoundryLocalProvider) -> dict:
    matches = lexical_retrieve(question, sources, top_k=5)
    mode = "yerel-arama"
    if provider.enabled:
        try:
            matches = provider.semantic_rerank(question, matches)
            generated = provider.answer(question, matches[:3])
            if generated:
                answer = generated
                mode = "foundry-local-rag"
            else:
                answer = extractive_answer(matches)
        except Exception:
            answer = extractive_answer(matches)
            mode = "yerel-arama-yedek"
    else:
        answer = extractive_answer(matches)

    cited = []
    for match in matches[:3]:
        if match.score < 0.7:
            continue
        cited.append({
            "id": match.source["id"],
            "title": match.source["title"],
            "category": match.source["category"],
            "source_url": match.source.get("source_url"),
            "effective_date": match.source.get("effective_date"),
            "score": round(match.score, 2),
        })
    return {"answer": answer, "sources": cited, "mode": mode}

