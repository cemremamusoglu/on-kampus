from __future__ import annotations

import hashlib
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
import xml.etree.ElementTree as ET
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from html.parser import HTMLParser
from io import BytesIO
from pathlib import PurePosixPath

import db


USER_AGENT = "OnKampus/1.0 (public IKU source synchronizer)"
OFFICIAL_SITEMAPS = (
    "https://www.iku.edu.tr/sitemap.xml",
    "https://oidb.iku.edu.tr/sitemap.xml",
    "https://uib.iku.edu.tr/sitemap.xml",
    "https://aday.iku.edu.tr/sitemap.xml",
)
SEED_URLS = (
    "https://www.iku.edu.tr/tr/akademik-takvim",
    "https://www.iku.edu.tr/tr/yonetmelikler",
    "https://www.iku.edu.tr/tr/yonergeler",
    "https://www.iku.edu.tr/tr/duyurular",
    "https://oidb.iku.edu.tr/tr",
    "https://oidb.iku.edu.tr/tr/belge-islemleri",
    "https://uib.iku.edu.tr/tr",
    "https://aday.iku.edu.tr/cift-anadal-cap-ve-yandal-programi",
    "https://yenikayit.iku.edu.tr/",
)
MAX_DOCUMENT_BYTES = 15 * 1024 * 1024
MAX_TEXT_LENGTH = 300_000
SKIPPED_EXTENSIONS = {
    ".7z", ".avi", ".css", ".csv", ".gif", ".ico", ".jpeg", ".jpg", ".js",
    ".m4a", ".mov", ".mp3", ".mp4", ".mpeg", ".png", ".rar", ".svg", ".tar",
    ".webm", ".webp", ".xls", ".xlsx", ".zip",
}
BLOCK_TAGS = {
    "article", "aside", "blockquote", "br", "dd", "div", "dl", "dt", "figcaption",
    "figure", "h1", "h2", "h3", "h4", "h5", "h6", "li", "main", "p", "section",
    "table", "tbody", "td", "tfoot", "th", "thead", "tr", "ul", "ol",
}
SKIP_TAGS = {"script", "style", "svg", "noscript", "form", "nav", "header", "footer"}
RELEVANCE_TERMS = (
    "akademik", "ogrenci", "öğrenci", "kayit", "kayıt", "ders", "sinav", "sınav",
    "belge", "transkript", "diploma", "mezun", "cap", "çap", "yandal", "yan-dal",
    "erasmus", "degisim", "değişim", "burs", "ucret", "ücret", "harc", "harç",
    "yatay", "yonetmelik", "yönetmelik", "yonerge", "yönerge", "duyuru", "haber",
    "yurt", "kutuphane", "kütüphane", "kulup", "kulüp", "kariyer", "staj",
)


class OfficialRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urllib.parse.urljoin(req.full_url, newurl)
        if not is_official_url(target):
            raise urllib.error.HTTPError(target, code, "Official-domain redirect rejected", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, target)


_opener = urllib.request.build_opener(OfficialRedirectHandler())
_robots_cache: dict[str, urllib.robotparser.RobotFileParser] = {}
_robots_lock = threading.Lock()


def is_official_url(url: str) -> bool:
    try:
        parsed = urllib.parse.urlsplit(url)
        hostname = (parsed.hostname or "").lower().rstrip(".")
        if parsed.scheme not in {"http", "https"} or parsed.username or parsed.password:
            return False
        if parsed.port not in {None, 80, 443}:
            return False
        return hostname == "iku.edu.tr" or hostname.endswith(".iku.edu.tr")
    except ValueError:
        return False


def canonicalize_url(url: str, base_url: str | None = None) -> str | None:
    joined = urllib.parse.urljoin(base_url or "", url.strip())
    if not is_official_url(joined):
        return None
    parsed = urllib.parse.urlsplit(joined)
    hostname = (parsed.hostname or "").lower().rstrip(".")
    path = re.sub(r"/{2,}", "/", parsed.path or "/")
    path = re.sub(r"^/index\.php(?=/|$)", "", path) or "/"
    path = urllib.parse.quote(urllib.parse.unquote(path), safe="/:@-._~!$&'()*+,;=")
    if path != "/":
        path = path.rstrip("/")
    return urllib.parse.urlunsplit(("https", hostname, path, "", ""))


def _is_indexable_url(url: str, include_english: bool) -> bool:
    parsed = urllib.parse.urlsplit(url)
    path = urllib.parse.unquote(parsed.path).lower()
    suffix = PurePosixPath(path).suffix
    if suffix in SKIPPED_EXTENSIONS:
        return False
    if not include_english and (path.startswith("/en/") or path == "/en"):
        return False
    return not any(
        marker in path
        for marker in (
            "/admin", "/user/login", "/user/register", "/search/", "/node/",
            "/taxonomy/", "/rss", "/feed", "/jsonapi", "/api/",
        )
    )


def _read_url(url: str, timeout: int = 20) -> tuple[bytes, str, str]:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/pdf,application/xml,text/plain,*/*;q=0.5",
        },
    )
    with _opener.open(request, timeout=timeout) as response:
        final_url = canonicalize_url(response.geturl())
        if not final_url:
            raise ValueError("Response left the official IKU domain")
        content_type = response.headers.get_content_type().lower()
        raw = response.read(MAX_DOCUMENT_BYTES + 1)
        if len(raw) > MAX_DOCUMENT_BYTES:
            raise ValueError("Document exceeds the 15 MB synchronization limit")
        charset = response.headers.get_content_charset() or "utf-8"
        return raw, content_type, final_url + "\n" + charset


def _can_fetch(url: str) -> bool:
    parsed = urllib.parse.urlsplit(url)
    origin = f"https://{parsed.hostname}"
    with _robots_lock:
        parser = _robots_cache.get(origin)
        if parser is None:
            parser = urllib.robotparser.RobotFileParser(f"{origin}/robots.txt")
            try:
                request = urllib.request.Request(parser.url, headers={"User-Agent": USER_AGENT})
                with _opener.open(request, timeout=10) as response:
                    parser.parse(response.read(512_000).decode("utf-8", errors="replace").splitlines())
            except Exception:
                parser.parse([])
            _robots_cache[origin] = parser
    return parser.can_fetch(USER_AGENT, url)


def _clean_text(parts: list[str]) -> str:
    text = "".join(parts).replace("\xa0", " ")
    lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines()]
    cleaned = "\n".join(line for line in lines if line)
    return cleaned[:MAX_TEXT_LENGTH].strip()


class IKUHTMLParser(HTMLParser):
    def __init__(self, base_url: str):
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.title_parts: list[str] = []
        self.body_parts: list[str] = []
        self.main_parts: list[str] = []
        self.article_parts: list[str] = []
        self.links: set[str] = set()
        self.canonical_url: str | None = None
        self.description = ""
        self.published_time = ""
        self._in_title = False
        self._skip_stack: list[str] = []
        self._main_depth = 0
        self._article_depth = 0
        self.saw_main = False
        self.saw_article = False

    def handle_starttag(self, tag: str, attrs):
        tag = tag.lower()
        attributes = {key.lower(): value for key, value in attrs if key and value}
        if tag in SKIP_TAGS:
            self._skip_stack.append(tag)
            return
        if self._skip_stack:
            return
        if tag == "title":
            self._in_title = True
        is_main_container = (
            tag == "main"
            or attributes.get("role", "").lower() == "main"
            or attributes.get("id", "").lower() in {"main", "main-content", "content-main"}
        )
        if is_main_container and not self._main_depth:
            self.saw_main = True
            self._main_depth = 1
        elif self._main_depth:
            self._main_depth += 1
        is_article_container = (
            tag == "article"
            and attributes.get("role", "article").lower() == "article"
        )
        if is_article_container and not self._article_depth:
            self.saw_article = True
            self._article_depth = 1
        elif self._article_depth:
            self._article_depth += 1
        if tag in BLOCK_TAGS:
            self.body_parts.append("\n")
            if self._main_depth:
                self.main_parts.append("\n")
            if self._article_depth:
                self.article_parts.append("\n")
        if tag == "a" and attributes.get("href"):
            link = canonicalize_url(attributes["href"], self.base_url)
            if link:
                self.links.add(link)
        if tag == "link" and "canonical" in attributes.get("rel", "").lower():
            self.canonical_url = canonicalize_url(attributes.get("href", ""), self.base_url)
        if tag == "meta":
            key = (attributes.get("name") or attributes.get("property") or "").lower()
            if key in {"description", "og:description"} and not self.description:
                self.description = attributes.get("content", "")
            if key in {"article:published_time", "date", "datepublished"}:
                self.published_time = attributes.get("content", "")

    def handle_startendtag(self, tag: str, attrs):
        if tag.lower() == "br" and not self._skip_stack:
            self.body_parts.append("\n")
            if self._main_depth:
                self.main_parts.append("\n")
            if self._article_depth:
                self.article_parts.append("\n")

    def handle_endtag(self, tag: str):
        tag = tag.lower()
        if self._skip_stack:
            if tag in SKIP_TAGS:
                for index in range(len(self._skip_stack) - 1, -1, -1):
                    if self._skip_stack[index] == tag:
                        del self._skip_stack[index]
                        break
            return
        if tag == "title":
            self._in_title = False
        if tag in BLOCK_TAGS:
            self.body_parts.append("\n")
            if self._main_depth:
                self.main_parts.append("\n")
        if self._main_depth:
            self._main_depth -= 1
        if self._article_depth:
            self._article_depth -= 1

    def handle_data(self, data: str):
        if self._skip_stack or not data.strip():
            return
        if self._in_title:
            self.title_parts.append(data)
        self.body_parts.append(data + " ")
        if self._main_depth:
            self.main_parts.append(data + " ")
        if self._article_depth:
            self.article_parts.append(data + " ")


@dataclass
class WebDocument:
    title: str
    category: str
    content: str
    source_url: str
    effective_date: str | None
    links: set[str] = field(default_factory=set)


def _short_title(title: str) -> str:
    title = re.sub(r"\s+", " ", title).strip(" |–—-")
    if "|" in title:
        title = title.split("|", 1)[0].strip()
    title = re.sub(
        r"\s*[|–—-]\s*(?:T\.C\.\s*)?(?:İstanbul Kültür Üniversitesi|IKU|İKÜ).*$",
        "",
        title,
        flags=re.IGNORECASE,
    ).strip()
    return title[:180] or "İKÜ Resmî Kaynağı"


def _title_from_url(url: str) -> str:
    path = urllib.parse.unquote(urllib.parse.urlsplit(url).path)
    stem = PurePosixPath(path).stem or urllib.parse.urlsplit(url).hostname or "İKÜ kaynağı"
    return _short_title(stem.replace("-", " ").replace("_", " ").title())


def _normalize_turkish(text: str) -> str:
    return text.translate(str.maketrans({"I": "ı", "İ": "i"})).lower()


def classify_category(title: str, url: str, content: str = "") -> str:
    identity = _normalize_turkish(f"{title} {urllib.parse.unquote(url)}")
    categories = (
        ("Akademik Takvim", ("akademik takvim", "ders ekleme", "ders kaydı", "ders kaydi")),
        ("ÇAP ve Yandal", ("çift anadal", "çift ana dal", "yandal", "yan dal", " cap ", " çap ")),
        ("Erasmus ve Değişim", ("erasmus", "hareketlilik", "değişim program", "degisim program")),
        ("Belge İşlemleri", ("transkript", "öğrenci belgesi", "ogrenci belgesi", "belge işlemleri")),
        ("Yatay Geçiş", ("yatay geçiş", "yatay gecis", "kurumlararası geçiş")),
        ("Mezuniyet ve Diploma", ("mezuniyet", "diploma", "ilişik kes", "ilisik kes")),
        ("Harç, Ücret ve Burs", ("burs", "öğrenim ücreti", "ogrenim ucreti", "harç", "katkı pay", "iade talepleri")),
        ("Kayıt İşlemleri", ("kayıt yenile", "kayit yenile", "yeni kayıt", "yeni kayit", "kayıt dondur", "kayıt sild")),
        ("Ders ve Sınav", ("sınav", "sinav", "muafiyet", "intibak", "ders program", "nota itiraz", "mazeret")),
        ("Yönetmelik ve Yönergeler", ("yönetmelik", "yonetmelik", "yönerge", "yonerge", "usul ve esas")),
        ("Öğrenci Yaşamı", ("yurt", "kulüp", "kulup", "kütüphane", "kutuphane", "kariyer", "sağlık kültür spor")),
        ("Duyurular", ("/duyur", "/haber", "duyuru", "haberler")),
    )
    for category, markers in categories:
        if any(marker in identity for marker in markers):
            return category
    return "İKÜ Resmî Web"


def infer_effective_date(title: str, url: str, content: str, published_time: str = "") -> str | None:
    combined = f"{title} {urllib.parse.unquote(url)} {published_time} {content[:1600]}"
    academic_period = re.search(r"\b(20\d{2})\s*[-–/]\s*(20\d{2})\b", combined)
    if academic_period:
        return f"{academic_period.group(1)}-{academic_period.group(2)}"
    iso_date = re.search(r"\b(20\d{2})-(\d{2})-(\d{2})\b", combined)
    if iso_date:
        return iso_date.group(0)
    year = re.search(r"\b20\d{2}\b", combined)
    return year.group(0) if year else None


def _decode_html(raw: bytes, charset: str) -> str:
    try:
        return raw.decode(charset)
    except (LookupError, UnicodeDecodeError):
        return raw.decode("utf-8", errors="replace")


def fetch_document(url: str, include_english: bool = False) -> WebDocument | None:
    canonical = canonicalize_url(url)
    if not canonical or not _is_indexable_url(canonical, include_english) or not _can_fetch(canonical):
        return None
    raw, content_type, response_meta = _read_url(canonical)
    final_url, charset = response_meta.split("\n", 1)
    extension = PurePosixPath(urllib.parse.urlsplit(final_url).path).suffix.lower()

    if content_type == "application/pdf" or extension == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(BytesIO(raw))
        content = "\n".join(page.extract_text() or "" for page in reader.pages)
        content = _clean_text([content])
        title = _title_from_url(final_url)
        published_time = ""
        links: set[str] = set()
    elif content_type in {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/msword",
    } or extension == ".docx":
        from docx import Document

        document = Document(BytesIO(raw))
        content = _clean_text(["\n".join(paragraph.text for paragraph in document.paragraphs)])
        title = _title_from_url(final_url)
        published_time = ""
        links = set()
    elif content_type.startswith("text/plain") or extension in {".txt", ".md"}:
        content = _clean_text([_decode_html(raw, charset)])
        title = _title_from_url(final_url)
        published_time = ""
        links = set()
    elif content_type in {"text/html", "application/xhtml+xml"} or extension in {"", ".html", ".htm"}:
        parser = IKUHTMLParser(final_url)
        parser.feed(_decode_html(raw, charset))
        article_text = _clean_text(parser.article_parts)
        main_text = _clean_text(parser.main_parts)
        body_text = _clean_text(parser.body_parts)
        if len(article_text) >= 120:
            content = article_text
        elif len(main_text) >= 120:
            content = main_text
        elif parser.saw_main or parser.saw_article:
            content = main_text
        else:
            content = body_text
        if len(content) < 120 and parser.description:
            content = _clean_text([parser.description, "\n", content])
        title = _short_title(_clean_text(parser.title_parts)) or _title_from_url(final_url)
        final_url = parser.canonical_url or final_url
        published_time = parser.published_time
        links = parser.links
    else:
        return None

    if len(content) < 120:
        return None
    category = classify_category(title, final_url, content)
    effective_date = infer_effective_date(title, final_url, content, published_time)
    return WebDocument(title, category, content, final_url, effective_date, links)


def _parse_sitemap(url: str, seen: set[str] | None = None) -> set[str]:
    seen = seen or set()
    canonical = canonicalize_url(url)
    if not canonical or canonical in seen:
        return set()
    seen.add(canonical)
    try:
        raw, _, _ = _read_url(canonical)
        root = ET.fromstring(raw)
    except Exception:
        return set()
    locations = {
        element.text.strip()
        for element in root.iter()
        if element.tag.endswith("loc") and element.text and element.text.strip()
    }
    if root.tag.endswith("sitemapindex"):
        urls: set[str] = set()
        for location in locations:
            urls.update(_parse_sitemap(location, seen))
        return urls
    return {url for location in locations if (url := canonicalize_url(location))}


def discover_official_urls(include_english: bool = False) -> list[str]:
    urls = {url for seed in SEED_URLS if (url := canonicalize_url(seed))}
    for sitemap in OFFICIAL_SITEMAPS:
        urls.update(_parse_sitemap(sitemap))
    urls = {url for url in urls if _is_indexable_url(url, include_english)}

    def priority(url: str) -> tuple[int, int, str]:
        lowered = urllib.parse.unquote(url).lower()
        relevant = 0 if any(term in lowered for term in RELEVANCE_TERMS) else 1
        current = 0 if any(year in lowered for year in ("2026", "2027")) else 1
        return relevant, current, lowered

    return sorted(urls, key=priority)


def sync_official_sources(max_pages: int = 600, include_english: bool = False,
                          workers: int = 4) -> dict:
    started = time.monotonic()
    discovered = discover_official_urls(include_english)
    queue = deque(discovered)
    queued = set(discovered)
    processed: set[str] = set()
    counts = {"added": 0, "updated": 0, "unchanged": 0, "skipped": 0, "failed": 0}
    errors: list[dict[str, str]] = []

    with ThreadPoolExecutor(max_workers=max(1, min(workers, 6))) as executor:
        while queue and len(processed) < max_pages:
            batch: list[str] = []
            while queue and len(batch) < workers and len(processed) + len(batch) < max_pages:
                candidate = queue.popleft()
                if candidate not in processed:
                    batch.append(candidate)
                    processed.add(candidate)
            futures = [(url, executor.submit(fetch_document, url, include_english)) for url in batch]
            for url, future in futures:
                try:
                    document = future.result()
                    if not document:
                        db.deactivate_web_source(url)
                        counts["skipped"] += 1
                        continue
                    digest = hashlib.sha256(document.content.encode("utf-8")).hexdigest()
                    _, status = db.upsert_web_source(
                        document.title,
                        document.category,
                        document.content,
                        document.source_url,
                        document.effective_date,
                        digest,
                    )
                    counts[status] += 1
                    for link in document.links:
                        if (
                            link not in queued
                            and _is_indexable_url(link, include_english)
                            and len(queued) < max_pages * 4
                        ):
                            queue.append(link)
                            queued.add(link)
                except Exception as exc:
                    counts["failed"] += 1
                    if len(errors) < 12:
                        errors.append({"url": url, "error": f"{type(exc).__name__}: {exc}"[:240]})

    return {
        "official_domains": ["iku.edu.tr", "*.iku.edu.tr"],
        "discovered": len(queued),
        "processed": len(processed),
        **counts,
        "duration_seconds": round(time.monotonic() - started, 1),
        "errors": errors,
    }
