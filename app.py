from __future__ import annotations

import hmac
import os
from io import BytesIO
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from dotenv import load_dotenv

import db
from rag import FoundryLocalProvider, answer_question, detect_intent

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
STATIC = ROOT / "static"
MAX_UPLOAD_BYTES = 8 * 1024 * 1024
ALLOWED_EXTENSIONS = {".txt", ".md", ".pdf", ".docx"}

app = FastAPI(
    title="On Kampüs API",
    description="Öğrenci işleri kaynaklarına dayalı yerel RAG asistanı",
    version="1.0.0",
)
provider = FoundryLocalProvider()


class ChatRequest(BaseModel):
    question: str = Field(min_length=2, max_length=800)


class SourceRequest(BaseModel):
    title: str = Field(min_length=2, max_length=180)
    category: str = Field(min_length=2, max_length=80)
    content: str = Field(min_length=20, max_length=300_000)
    source_url: str | None = Field(default=None, max_length=500)
    effective_date: str | None = Field(default=None, max_length=30)


class OfficialSyncRequest(BaseModel):
    max_pages: int = Field(default=2500, ge=1, le=3000)
    include_english: bool = False


class EmbeddingIndexRequest(BaseModel):
    max_sources: int = Field(default=24, ge=1, le=300)
    force_all_active: bool = False


def require_admin(x_admin_key: str = Header(default="")) -> None:
    expected = os.getenv("ON_KAMPUS_ADMIN_KEY", "on-kampus-demo")
    if not hmac.compare_digest(x_admin_key, expected):
        raise HTTPException(status_code=401, detail="Yönetici anahtarı geçersiz.")


@app.on_event("startup")
def startup() -> None:
    db.init_db()


@app.get("/api/health")
def health():
    foundry = provider.status()
    return {
        "status": "ok",
        "ai_mode": "foundry-local" if provider.enabled else "demo",
        "message": "On Kampüs hazır.",
        "foundry": foundry,
        "embedding_index": db.embedding_stats(foundry["embedding_model"]),
    }


@app.post("/api/chat")
def chat(payload: ChatRequest):
    question = payload.question.strip()
    result = answer_question(
        question,
        db.search_sources(question, limit=48, intent=detect_intent(question)),
        provider,
    )
    db.log_question(payload.question.strip(), result["answer"], [s["id"] for s in result["sources"]], result["mode"])
    return result


@app.get("/api/admin/overview", dependencies=[Depends(require_admin)])
def admin_overview():
    return {"stats": db.stats(), "sources": db.list_sources(limit=300)}


@app.post("/api/admin/sources", dependencies=[Depends(require_admin)])
def create_source(payload: SourceRequest):
    return db.add_source(**payload.model_dump())


@app.post("/api/admin/sync-official", dependencies=[Depends(require_admin)])
def sync_official(payload: OfficialSyncRequest):
    from iku_sources import sync_official_sources

    return sync_official_sources(
        max_pages=payload.max_pages,
        include_english=payload.include_english,
    )


@app.post("/api/admin/reindex-embeddings", dependencies=[Depends(require_admin)])
def reindex_embeddings(payload: EmbeddingIndexRequest):
    if not provider.enabled:
        raise HTTPException(status_code=503, detail="Foundry Local .env içinde etkin değil.")
    sources = db.list_sources(active_only=True)
    limit = None if payload.force_all_active else payload.max_sources
    if limit:
        sources = sources[:limit]
    try:
        return provider.index_sources(sources, limit=limit, strict=False)
    except Exception as error:
        provider.last_error = str(error)
        raise HTTPException(status_code=503, detail=f"Embedding indeksi oluşturulamadı: {error}") from error


def extract_text(filename: str, raw: bytes) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=415, detail="Yalnızca TXT, MD, PDF ve DOCX yüklenebilir.")
    if suffix in {".txt", ".md"}:
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            return raw.decode("latin-1")
    if suffix == ".pdf":
        from pypdf import PdfReader
        return "\n".join(page.extract_text() or "" for page in PdfReader(BytesIO(raw)).pages)
    from docx import Document
    return "\n".join(paragraph.text for paragraph in Document(BytesIO(raw)).paragraphs)


@app.post("/api/admin/upload", dependencies=[Depends(require_admin)])
async def upload_source(
    file: UploadFile = File(...),
    category: str = Form("Genel"),
    effective_date: str | None = Form(default=None),
    source_url: str | None = Form(default=None),
):
    raw = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Dosya 8 MB sınırını aşıyor.")
    content = extract_text(file.filename or "belge.txt", raw).strip()
    if len(content) < 20:
        raise HTTPException(status_code=422, detail="Belgeden yeterli metin çıkarılamadı.")
    return db.add_source(Path(file.filename or "Belge").stem, category, content, source_url, effective_date)


@app.patch("/api/admin/sources/{source_id}/toggle", dependencies=[Depends(require_admin)])
def toggle_source(source_id: int):
    source = db.toggle_source(source_id)
    if not source:
        raise HTTPException(status_code=404, detail="Kaynak bulunamadı.")
    return source


@app.delete("/api/admin/sources/{source_id}", dependencies=[Depends(require_admin)])
def remove_source(source_id: int):
    if not db.delete_source(source_id):
        raise HTTPException(status_code=404, detail="Kaynak bulunamadı.")
    return {"deleted": True}


app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC / "index.html")
