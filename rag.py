from __future__ import annotations

import math
import os
import re
import threading
import unicodedata
import hashlib
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone


TURKISH_STOPWORDS = {
    "acaba", "ama", "ancak", "bana", "ben", "bir", "bu", "da", "daha", "de",
    "diye", "en", "gibi", "hakkında", "hangi", "için", "ile", "ise", "mı", "mi",
    "mu", "mü", "nasıl", "ne", "neden", "nerede", "olan", "olarak", "olur", "ve",
    "veya", "ya", "yapabilirim", "var", "nedir", "öğrenmek", "istiyorum",
}

INTENT_SOURCE_MARKERS = {
    "academic_calendar": ("akademik takvim",),
    "erasmus": ("erasmus", "değişim program"),
    "yandal": ("yandal", "yan dal"),
    "cap": ("çap", "çift ana dal", "çift anadal"),
    "documents": ("belge", "transkript", "belge işlemleri"),
    "finance": ("harç", "burs", "ücret", "katkı pay"),
    "transfer": ("yatay geçiş", "kurumlararası geçiş"),
    "graduation": ("mezuniyet", "diploma", "ilişik kes"),
    "registration_admin": ("kayıt dondurma", "kayıt sildirme", "kayıt işlemleri"),
    "identity_card": ("öğrenci kimliği", "kimlik kartı"),
    "exemption": ("muafiyet", "intibak"),
    "course_conflict": ("ders çakışması",),
    "makeup_exam": ("mazeret sınavı",),
    "grade_appeal": ("nota itiraz", "maddi hata"),
    "cafeteria": ("yemekhane", "yemek menüsü", "günün menüsü"),
}


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFC", text).replace("\u0307", "")
    table = str.maketrans({"I": "ı", "İ": "i"})
    return text.translate(table).lower()


def tokens(text: str) -> list[str]:
    normalized = normalize(text)
    normalized = re.sub(r"\byan\s+dal\b", "yandal", normalized)
    normalized = re.sub(r"\bçift\s+ana\s+dal\b|\bçift\s+anadal\b", "çap", normalized)
    words = re.findall(r"[a-zçğıöşü0-9]+", normalized)
    return [word for word in words if len(word) > 1 and word not in TURKISH_STOPWORDS]


def detect_intent(question: str) -> str | None:
    text = normalize(question)
    text = re.sub(r"\byan\s+dal\b", "yandal", text)
    text = re.sub(r"\bçift\s+ana\s+dal\b|\bçift\s+anadal\b", "çap", text)

    if "erasmus" in text or "öğrenim hareketlili" in text or "değişim program" in text:
        return "erasmus"
    if "yandal" in text:
        return "yandal"
    if "çap" in text:
        return "cap"
    if any(marker in text for marker in ("kayıt dondur", "kaydımı dondur", "kayıt sil", "kaydımı sil", "kayıt sildir", "kaydımı sildir")):
        return "registration_admin"
    if "kimlik kart" in text or "öğrenci kimli" in text:
        return "identity_card"
    if "muafiyet" in text or "intibak" in text:
        return "exemption"
    if "çakış" in text and ("ders" in text or "program" in text):
        return "course_conflict"
    if "mazeret sınav" in text:
        return "makeup_exam"
    if any(marker in text for marker in ("nota itiraz", "not itiraz", "maddi hata")):
        return "grade_appeal"
    if any(marker in text for marker in ("transkript", "öğrenci belge", "mezuniyet belge", "kimlik kart")):
        return "documents"
    if any(marker in text for marker in ("harç", "katkı pay", "burs", "ücret iade", "ücret ne kadar")):
        return "finance"
    if "yatay geçiş" in text:
        return "transfer"
    if any(marker in text for marker in ("mezuniyet işlem", "ilişik kes", "diploma", "diplomam")):
        return "graduation"
    if any(marker in text for marker in (
        "dönem kay", "ders kay", "kayıt yenile", "akademik takvim",
        "ders ekle", "ders ekleme", "ders bırak", "add drop",
        "sınav tarih", "bütünleme", "dersler ne zaman", "dönem ne zaman",
    )):
        return "academic_calendar"
    if "yemekhane" in text or "yemek menü" in text or "günün menü" in text:
        return "cafeteria"
    return None


_source_intent_cache: dict[tuple, frozenset[str]] = {}


def source_intents(source: dict) -> set[str]:
    identity = normalize(f'{source.get("title", "")} {source.get("category", "")}')
    content_value = source.get("content", "")
    cache_key = (
        source.get("id"),
        source.get("updated_at", ""),
        source.get("title", ""),
        len(content_value),
    )
    cached = _source_intent_cache.get(cache_key)
    if cached is not None:
        return set(cached)
    content = normalize(content_value)
    intents = frozenset({
        intent
        for intent, markers in INTENT_SOURCE_MARKERS.items()
        if any(marker in identity or marker in content for marker in markers)
    })
    if len(_source_intent_cache) > 5000:
        _source_intent_cache.clear()
    _source_intent_cache[cache_key] = intents
    return set(intents)


def source_intent_strength(source: dict, intent: str) -> int:
    markers = INTENT_SOURCE_MARKERS.get(intent, ())
    identity = normalize(f'{source.get("title", "")} {source.get("category", "")}')
    if any(marker in identity for marker in markers):
        return 2
    return 1 if intent in source_intents(source) else 0


def chunk_text(text: str, size: int = 760, overlap: int = 100) -> list[str]:
    cleaned = re.sub(r"\s*\n+\s*", ". ", text)
    cleaned = re.sub(r"\b(vb|vs|Dr|Prof)\.", r"\1", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        return []
    sentences = re.split(r"(?<=[.!?])\s+", cleaned)
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        if current and len(current) + len(sentence) + 1 > size:
            chunks.append(current.strip())
            current = sentence.strip()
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


_index_lock = threading.Lock()
_index_signature: tuple | None = None
_index_records: list[tuple[dict, str, list[str]]] = []
_index_document_frequency: Counter = Counter()


def _lexical_index(sources: list[dict]) -> tuple[list[tuple[dict, str, list[str]]], Counter]:
    global _index_signature, _index_records, _index_document_frequency
    signature = tuple(
        (
            source.get("id"),
            source.get("updated_at", ""),
            len(source.get("content", "")),
            hash(source.get("content", "")),
        )
        for source in sources
    )
    if signature == _index_signature:
        return _index_records, _index_document_frequency
    with _index_lock:
        if signature == _index_signature:
            return _index_records, _index_document_frequency
        records: list[tuple[dict, str, list[str]]] = []
        for source in sources:
            for chunk in chunk_text(source["content"]):
                records.append((source, chunk, tokens(f'{source["title"]} {source["category"]} {chunk}')))
        document_frequency = Counter()
        for _, _, record_tokens in records:
            document_frequency.update(set(record_tokens))
        _index_signature = signature
        _index_records = records
        _index_document_frequency = document_frequency
        return records, document_frequency


def _apply_freshness_score(question: str, source: dict, score: float) -> float:
    question_years = set(re.findall(r"\b20\d{2}\b", normalize(question)))
    source_identity = normalize(
        f'{source.get("title", "")} {source.get("effective_date", "")} {source.get("source_url", "")}'
    )
    source_years = set(re.findall(r"\b20\d{2}\b", source_identity))
    if question_years:
        if question_years & source_years:
            score += 3.0
        elif source_years:
            score *= 0.35
    current_year = datetime.now(timezone.utc).year
    source_url = normalize(source.get("source_url", ""))
    is_archived_post = (
        "duyuru" in normalize(source.get("category", ""))
        or "/duyuru" in source_url
        or "/haber" in source_url
    )
    if is_archived_post and source_years:
        newest = max(int(year) for year in source_years)
        if newest < current_year - 1:
            return score * 0.15
    normalized_question = normalize(question)
    normalized_title = normalize(source.get("title", ""))
    postgraduate_markers = ("lisansüstü", "yüksek lisans", "doktora")
    asks_postgraduate = any(marker in normalized_question for marker in postgraduate_markers)
    is_postgraduate_source = any(marker in normalized_title for marker in postgraduate_markers)
    if is_postgraduate_source and not asks_postgraduate:
        score *= 0.25
    return score


def _matches_specific_request(question: str, intent: str | None, match: Match) -> bool:
    normalized_question = normalize(question)
    normalized_chunk = normalize(match.chunk)
    if intent == "identity_card" and any(
        marker in normalized_question for marker in ("kaybol", "kaybet", "yenile")
    ):
        if any(marker in normalized_question for marker in ("kaybol", "kaybet")):
            return "kayb" in normalized_chunk
        return "yenile" in normalized_chunk
    if intent == "cafeteria":
        return any(marker in normalized_chunk for marker in ("menü", "yemek listesi", "günün yeme"))
    return True


def _has_average_evidence(chunk: str) -> bool:
    decimal_value = re.compile(r"\b\d[.,]\d{1,2}\b")
    return any(
        "ortalama" in normalize(sentence) and decimal_value.search(sentence)
        for sentence in re.split(r"(?<=[.!?])\s+", chunk)
    )


def _has_calendar_date_evidence(question: str, chunk: str) -> bool:
    normalized_question = normalize(question)
    if not any(cue in normalized_question for cue in ("ne zaman", "tarih", "son gün", "202")):
        return False
    if any(marker in normalized_question for marker in ("ekleme", "bırakma", "add drop")):
        topic_markers = ("ekleme", "bırakma")
    elif any(marker in normalized_question for marker in ("dönem kay", "ders kay", "kayıt yenile")):
        topic_markers = ("kayıt", "ders kay")
    else:
        return False
    month_pattern = re.compile(
        r"\b\d{1,2}\s+(?:ocak|şubat|mart|nisan|mayıs|haziran|temmuz|ağustos|eylül|ekim|kasım|aralık)\s+20\d{2}\b",
        re.IGNORECASE,
    )
    sentences = re.split(r"(?<=[.!?])\s+", chunk)
    for position, sentence in enumerate(sentences):
        if any(marker in normalize(sentence) for marker in topic_markers):
            evidence = sentence
            if position + 1 < len(sentences):
                evidence += " " + sentences[position + 1]
            if month_pattern.search(normalize(evidence)):
                return True
    return False


def lexical_retrieve(question: str, sources: list[dict], top_k: int = 4) -> list[Match]:
    records, document_frequency = _lexical_index(sources)
    if not records:
        return []

    query_tokens = tokens(question)
    if not query_tokens:
        return []
    matches: list[Match] = []
    total = len(records)
    normalized_question = normalize(question)
    question_intent = detect_intent(question)
    for source, chunk, record_tokens in records:
        counts = Counter(record_tokens)
        matched_query_terms = sum(1 for term in set(query_tokens) if counts[term])
        if not question_intent and len(set(query_tokens)) > 1 and matched_query_terms < 2:
            continue
        score = 0.0
        for term in query_tokens:
            if counts[term]:
                idf = math.log((total + 1) / (document_frequency[term] + 0.5)) + 1
                score += (1 + math.log(counts[term])) * idf
        title = normalize(source["title"])
        category = normalize(source["category"])
        score += sum(2.4 for term in set(query_tokens) if term in title)
        score += sum(1.4 for term in set(query_tokens) if term in category)
        if source.get("source_type") == "manual":
            score += 10.0
        if normalized_question in normalize(chunk):
            score += 4
        if question_intent:
            intent_strength = source_intent_strength(source, question_intent)
            known_source_intents = source_intents(source)
            if intent_strength == 2:
                score += 7.0
            elif intent_strength == 1:
                score += 1.5
            elif known_source_intents:
                score *= 0.15
        score = _apply_freshness_score(question, source, score)
        normalized_chunk = normalize(chunk)
        asks_for_average = "ortalama" in normalized_question
        if asks_for_average:
            if _has_average_evidence(chunk):
                score += 14.0
            else:
                score *= 0.35
        if question_intent == "academic_calendar":
            if "bahar" in normalized_question:
                preferred_term = "bahar"
            elif "güz" in normalized_question:
                preferred_term = "güz"
            else:
                preferred_term = "güz" if datetime.now(timezone.utc).month >= 7 else "bahar"
            if preferred_term in normalized_chunk:
                score += 4.0
        if score > 0:
            matches.append(Match(source, chunk, score / max(1, len(set(query_tokens)))))

    if question_intent:
        matches = [
            match for match in matches
            if question_intent in source_intents(match.source)
            and _matches_specific_request(question, question_intent, match)
        ]

    if "ortalama" in normalized_question:
        average_evidence = [
            match for match in matches
            if _has_average_evidence(match.chunk)
        ]
        if average_evidence:
            matches = average_evidence

    normalized_question = normalize(question)
    postgraduate_markers = ("lisansüstü", "yüksek lisans", "doktora")
    if not any(marker in normalized_question for marker in postgraduate_markers):
        non_postgraduate = [
            match for match in matches
            if not any(marker in normalize(match.source.get("title", "")) for marker in postgraduate_markers)
        ]
        if non_postgraduate:
            matches = non_postgraduate

    if question_intent == "academic_calendar":
        calendar_matches = [
            match for match in matches
            if _has_calendar_date_evidence(question, match.chunk)
        ]
        if calendar_matches:
            matches = calendar_matches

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
    def __init__(self):
        self.enabled = os.getenv("FOUNDRY_LOCAL_ENABLED", "0") == "1"
        self.chat_model_alias = os.getenv("FOUNDRY_CHAT_MODEL", "phi-3.5-mini")
        self.embedding_model_alias = os.getenv("FOUNDRY_EMBEDDING_MODEL", "qwen3-embedding-0.6b")
        self.chat_client = None
        self.embedding_client = None
        self.chat_model = None
        self.embedding_model = None
        self.manager = None
        self._embedding_ready = False
        self._chat_ready = False
        self._ready = False
        self.last_error: str | None = None

    def initialize(self, load_chat: bool = True) -> None:
        if not self.enabled or (self._embedding_ready and (self._chat_ready or not load_chat)):
            return
        with self._lock:
            if self._embedding_ready and (self._chat_ready or not load_chat):
                return
            try:
                from foundry_local_sdk import Configuration, FoundryLocalManager

                if FoundryLocalManager.instance is None:
                    FoundryLocalManager.initialize(Configuration(app_name="on_kampus"))
                self.manager = FoundryLocalManager.instance
                if not self._embedding_ready:
                    self.embedding_model = self.manager.catalog.get_model(
                        self.embedding_model_alias
                    )
                    if self.embedding_model is None:
                        raise RuntimeError(
                            f"Embedding modeli katalogda bulunamadı: {self.embedding_model_alias}"
                        )
                    self.embedding_model.download()
                    self.embedding_model.load()
                    self.embedding_client = self.embedding_model.get_embedding_client()
                    self._embedding_ready = True

                if load_chat and not self._chat_ready:
                    self.chat_model = self.manager.catalog.get_model(
                        self.chat_model_alias
                    )
                    if self.chat_model is None:
                        raise RuntimeError(f"Sohbet modeli katalogda bulunamadı: {self.chat_model_alias}")
                    self.chat_model.download()
                    self.chat_model.load()
                    self.chat_client = self.chat_model.get_chat_client()
                    self.chat_client.settings.max_tokens = int(
                        os.getenv("FOUNDRY_MAX_ANSWER_TOKENS", "96")
                    )
                    self.chat_client.settings.temperature = 0.1
                    self.chat_client.settings.top_p = 0.9
                    self._chat_ready = True
                self._ready = self._embedding_ready and self._chat_ready
                self.last_error = None
            except Exception as error:
                self.last_error = str(error)
                raise

    def status(self) -> dict:
        return {
            "enabled": self.enabled,
            "ready": bool(self._ready),
            "embedding_ready": self._embedding_ready,
            "chat_ready": self._chat_ready,
            "chat_model": self.chat_model_alias,
            "embedding_model": self.embedding_model_alias,
            "last_error": self.last_error,
        }

    @staticmethod
    def source_fingerprint(source: dict) -> str:
        payload = f'{source.get("title", "")}\n{source.get("category", "")}\n{source.get("content", "")}'
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def index_sources(self, sources: list[dict], limit: int | None = None, strict: bool = True) -> dict:
        """Persist chunk embeddings in SQLite so retrieval works without recomputing documents."""
        import db

        self.initialize(load_chat=False)
        if not self._embedding_ready:
            raise RuntimeError("Foundry Local embedding modeli hazır değil.")
        selected = sources[:limit] if limit else sources
        indexed_sources = 0
        indexed_chunks = 0
        skipped_sources = 0
        failures: list[dict] = []
        for source in selected:
            fingerprint = self.source_fingerprint(source)
            if db.indexed_source_fingerprint(source["id"], self.embedding_model_alias) == fingerprint:
                skipped_sources += 1
                continue
            chunks = chunk_text(source.get("content", ""))
            if not chunks:
                skipped_sources += 1
                continue
            try:
                embeddings: list[list[float]] = []
                for start in range(0, len(chunks), 8):
                    batch = chunks[start:start + 8]
                    inputs = [
                        f'{source.get("title", "")}\n{source.get("category", "")}\n{chunk}'
                        for chunk in batch
                    ]
                    response = self.embedding_client.generate_embeddings(inputs)
                    embeddings.extend(item.embedding for item in response.data)
                indexed_chunks += db.replace_source_chunks(
                    source["id"], chunks, embeddings,
                    self.embedding_model_alias, fingerprint,
                )
                indexed_sources += 1
            except Exception as error:
                failures.append({"source_id": source["id"], "error": str(error)})
                if strict:
                    raise
        return {
            "model": self.embedding_model_alias,
            "indexed_sources": indexed_sources,
            "indexed_chunks": indexed_chunks,
            "skipped_sources": skipped_sources,
            "failures": failures,
            "database": db.embedding_stats(self.embedding_model_alias),
        }

    @staticmethod
    def cosine(a: list[float], b: list[float]) -> float:
        dot = sum(x * y for x, y in zip(a, b))
        norm_a = math.sqrt(sum(x * x for x in a))
        norm_b = math.sqrt(sum(x * x for x in b))
        return dot / (norm_a * norm_b) if norm_a and norm_b else 0.0

    def semantic_rerank(self, question: str, matches: list[Match]) -> list[Match]:
        import db

        self.initialize(load_chat=False)
        if not self._embedding_ready or not matches:
            return matches
        sources: list[dict] = []
        seen_source_ids = set()
        for match in matches:
            if match.source["id"] not in seen_source_ids:
                sources.append(match.source)
                seen_source_ids.add(match.source["id"])
        query_vector = self.embedding_client.generate_embedding(question).data[0].embedding
        indexed_rows = db.list_indexed_chunks(
            self.embedding_model_alias,
            source_ids=list(seen_source_ids),
        )
        if not indexed_rows:
            return matches
        lexical_scores = {
            (match.source["id"], normalize(match.chunk)): match.score
            for match in matches
        }
        lexical_priority = {
            (match.source["id"], normalize(match.chunk)): 0.01 * (len(matches) - index)
            for index, match in enumerate(matches)
        }
        vector_matches = []
        for row in indexed_rows:
            lexical_score = lexical_scores.get((row["source_id"], normalize(row["content"])))
            if lexical_score is None:
                continue
            similarity = self.cosine(query_vector, row["embedding"])
            source = {
                "id": row["source_id"],
                "title": row["title"],
                "category": row["category"],
                "source_url": row.get("source_url"),
                "effective_date": row.get("effective_date"),
                "updated_at": row.get("updated_at"),
                "source_type": row.get("source_type"),
                "content": row["content"],
            }
            key = (row["source_id"], normalize(row["content"]))
            combined_score = (
                lexical_score
                + 0.35 * max(0.0, similarity)
                + lexical_priority.get(key, 0.0)
            )
            vector_matches.append(Match(source, row["content"], combined_score))
        vector_keys = {
            (match.source["id"], normalize(match.chunk))
            for match in vector_matches
        }
        vector_matches.extend(
            Match(
                match.source,
                match.chunk,
                match.score + lexical_priority[(match.source["id"], normalize(match.chunk))],
            )
            for match in matches
            if (match.source["id"], normalize(match.chunk)) not in vector_keys
        )
        vector_matches.sort(key=lambda item: item.score, reverse=True)
        return vector_matches[:len(matches)] or matches

    def answer(self, question: str, matches: list[Match]) -> str | None:
        self.initialize()
        if not self._chat_ready:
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
                    "Yanıtı Türkçe, açık ve en fazla üç cümleyle ver. Yanıt metninde [Kaynak 1] gibi kaynak numaraları yazma; "
                    "kullanılan kaynaklar arayüzde ayrıca gösterilecek. "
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


def _tokens_are_related(query_token: str, sentence_token: str) -> bool:
    if query_token == sentence_token:
        return True
    if min(len(query_token), len(sentence_token)) < 5:
        return False
    return query_token.startswith(sentence_token[:5]) or sentence_token.startswith(query_token[:5])


def _sentence_relevance(question: str, sentence: str) -> float:
    query_tokens = set(tokens(question))
    sentence_tokens = set(tokens(sentence))
    score = 0.0
    for query_token in query_tokens:
        if query_token in sentence_tokens:
            score += 3.0
        elif any(_tokens_are_related(query_token, token) for token in sentence_tokens):
            score += 1.8

    normalized_question = normalize(question)
    asks_for_value = any(
        cue in normalized_question
        for cue in ("kaç", "ne kadar", "ortalama", "yüzde", "puan", "ücret")
    )
    asks_for_date = any(
        cue in normalized_question
        for cue in ("ne zaman", "tarih", "son gün")
    )
    if (asks_for_value or asks_for_date) and re.search(r"\d", sentence):
        score += 3.0
    if "ortalama" in normalized_question and _has_average_evidence(sentence):
        score += 12.0
    if detect_intent(question) == "identity_card" and any(
        marker in normalize(question) for marker in ("kaybol", "kaybet", "yenile")
    ) and ("kayb" in normalize(sentence) or "yenile" in normalize(sentence)):
        score += 8.0
    if detect_intent(question) == "academic_calendar":
        normalized_sentence = normalize(sentence)
        normalized_question = normalize(question)
        if any(marker in normalized_question for marker in ("dönem kay", "ders kay", "kayıt yenile")) and "kayıt" in normalized_sentence:
            score += 8.0
        if any(marker in normalized_question for marker in ("ekleme", "bırakma", "add drop")) and (
            "ekleme" in normalized_sentence or "bırakma" in normalized_sentence
        ):
            score += 8.0
    return score


def _unique_source_matches(matches: list[Match], limit: int = 5) -> list[Match]:
    unique: list[Match] = []
    seen_source_keys = set()
    for match in matches:
        source_key = match.source.get("source_url") or match.source["id"]
        if source_key in seen_source_keys:
            continue
        unique.append(match)
        seen_source_keys.add(source_key)
        if len(unique) == limit:
            break
    return unique


def _wants_direct_fact(question: str) -> bool:
    normalized_question = normalize(question)
    return any(
        cue in normalized_question
        for cue in (
            "kaç", "ne kadar", "ne zaman", "tarih",
            "son gün", "ortalama", "yüzde", "puan", "ücret",
        )
    )


def _prefers_grounded_extract(question: str) -> bool:
    normalized_question = normalize(question)
    return _wants_direct_fact(question) or any(
        cue in normalized_question
        for cue in ("süreci", "hakkında bilgi", "anlatır mısın", "özetler misin")
    )


def extractive_answer(question: str, matches: list[Match]) -> str:
    if not matches or matches[0].score < 0.9:
        return (
            "Yüklenen kaynaklarda bu soruya güvenilir bir yanıt bulamadım. "
            "Güncel ve kesin bilgi için öğrenci işleri birimiyle iletişime geçmeni öneririm."
        )

    wants_direct_fact = _wants_direct_fact(question)
    if "saat" in normalize(question):
        clock_pattern = re.compile(r"\b(?:[01]?\d|2[0-3])[:.]\d{2}\b")
        has_clock_value = False
        for match in matches[:5]:
            for sentence in re.split(r"(?<=[.!?])\s+", match.chunk):
                normalized_sentence = normalize(sentence)
                if (
                    clock_pattern.search(sentence)
                    and "kütüphane" in normalized_sentence
                    and any(marker in normalized_sentence for marker in ("çalışma saat", "açılış", "kapanış", "açık"))
                ):
                    has_clock_value = True
                    break
            if has_clock_value:
                break
        if not has_clock_value:
            return (
                "Yüklenen kaynaklarda bu soruya güvenilir bir yanıt bulamadım. "
                "Güncel ve kesin bilgi için öğrenci işleri birimiyle iletişime geçmeni öneririm."
            )
    identity_loss_request = detect_intent(question) == "identity_card" and any(
        marker in normalize(question) for marker in ("kaybol", "kaybet", "yenile")
    )
    selected = _unique_source_matches(
        matches,
        limit=1 if _prefers_grounded_extract(question) or identity_loss_request else 2,
    )
    paragraphs = []
    for index, match in enumerate(selected, start=1):
        sentences = re.split(r"(?<=[.!?])\s+", match.chunk)
        if wants_direct_fact and detect_intent(question) == "academic_calendar":
            sentences = [
                (
                    f"{sentence} {sentences[position + 1]}"
                    if not re.search(r"\d", sentence)
                    and position + 1 < len(sentences)
                    and re.search(r"\d", sentences[position + 1])
                    else sentence
                )
                for position, sentence in enumerate(sentences)
            ]
            normalized_question = normalize(question)
            if "bahar" in normalized_question:
                preferred_term = "bahar"
            elif "güz" in normalized_question:
                preferred_term = "güz"
            else:
                preferred_term = "güz" if datetime.now(timezone.utc).month >= 7 else "bahar"
            preferred_sentences = [
                sentence for sentence in sentences
                if preferred_term in normalize(sentence)
            ]
            if preferred_sentences:
                sentences = preferred_sentences
        ranked_sentences = sorted(
            enumerate(sentences),
            key=lambda item: (_sentence_relevance(question, item[1]), -item[0]),
            reverse=True,
        )
        if identity_loss_request:
            ranked_sentences = [
                item for item in ranked_sentences
                if "kayb" in normalize(item[1]) or "yenile" in normalize(item[1])
            ]
        academic_direct_fact = wants_direct_fact and detect_intent(question) == "academic_calendar"
        sentence_limit = 3 if academic_direct_fact else (1 if wants_direct_fact else (2 if identity_loss_request else 3))
        if wants_direct_fact:
            relevant = [
                (position, sentence)
                for position, sentence in ranked_sentences[:sentence_limit]
                if _sentence_relevance(question, sentence) > 0
            ]
        else:
            relevant = ranked_sentences[:sentence_limit]
        if not relevant:
            relevant = list(enumerate(sentences[:sentence_limit]))
        excerpt = " ".join(sentence for _, sentence in sorted(relevant)).strip()
        paragraphs.append(excerpt)
    return "Resmî bilgilere göre:\n\n" + "\n\n".join(paragraphs)


def remove_inline_source_markers(answer: str) -> str:
    cleaned = re.sub(r"\s*\[Kaynak\s*\d+[^\]]*\]", "", answer, flags=re.IGNORECASE)
    cleaned = re.sub(r"(?m)^[·•]\s*", "", cleaned)
    cleaned = re.sub(r"\.{2,}", ".", cleaned)
    return re.sub(r"[ \t]+\n", "\n", cleaned).strip()


def answer_question(question: str, sources: list[dict], provider: FoundryLocalProvider) -> dict:
    matches = lexical_retrieve(question, sources, top_k=5)
    mode = "yerel-arama"
    if not matches or matches[0].score < 0.9:
        return {
            "answer": (
                "Yüklenen kaynaklarda bu soruya güvenilir bir yanıt bulamadım. "
                "Güncel ve kesin bilgi için öğrenci işleri birimiyle iletişime geçmeni öneririm."
            ),
            "sources": [],
            "mode": mode,
        }
    if provider.enabled:
        try:
            matches = provider.semantic_rerank(question, matches)
            matches = _unique_source_matches(matches)
            identity_loss_request = detect_intent(question) == "identity_card" and any(
                marker in normalize(question) for marker in ("kaybol", "kaybet", "yenile")
            )
            if _prefers_grounded_extract(question) or identity_loss_request:
                answer = extractive_answer(question, matches)
                mode = "foundry-local-vector"
            else:
                generated = provider.answer(question, matches[:2])
                if generated:
                    answer = generated
                    mode = "foundry-local-rag"
                else:
                    answer = extractive_answer(question, matches)
        except Exception as error:
            provider.last_error = str(error)
            matches = _unique_source_matches(matches)
            answer = extractive_answer(question, matches)
            mode = "yerel-arama-yedek"
    else:
        matches = _unique_source_matches(matches)
        answer = extractive_answer(question, matches)

    answer = remove_inline_source_markers(answer)
    cited = []
    if answer.startswith("Yüklenen kaynaklarda bu soruya güvenilir bir yanıt bulamadım"):
        matches = []
    identity_loss_request = detect_intent(question) == "identity_card" and any(
        marker in normalize(question) for marker in ("kaybol", "kaybet", "yenile")
    )
    citation_matches = (
        matches[:1]
        if (mode.startswith("yerel-arama") or mode == "foundry-local-vector")
        and (_prefers_grounded_extract(question) or identity_loss_request)
        else matches[:3]
    )
    for match in citation_matches:
        if match.score < 0.9:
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
