"""Text extraction per file format. Returns a list of (text, loc) units.

OCR uses Tesseract (eng+vie). This module is the single extraction boundary,
so another engine can be swapped in without touching callers.
"""

import asyncio
import csv
import io
from pathlib import Path

TEXT_EXTS = {".txt", ".md", ".csv"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".tiff", ".bmp"}
ALLOWED_EXTS = TEXT_EXTS | IMAGE_EXTS | {".pdf", ".docx"}

Unit = tuple[str, dict | None]


class ExtractionError(Exception):
    pass


def normalize_extracted_text(text: str) -> str:
    """Rebuild paragraphs from raw extractor output.

    pypdf and OCR often emit one word or fragment per line. Join lines into
    sentences and only break paragraphs on blank lines or sentence-ending
    punctuation at a plausible line length.
    """
    paragraphs: list[str] = []
    buf: list[str] = []

    def flush() -> None:
        if buf:
            paragraphs.append(" ".join(buf))
            buf.clear()

    for line in text.split("\n"):
        stripped = " ".join(line.split())
        if not stripped:
            flush()
            continue
        buf.append(stripped)
        if len(stripped) > 40 and stripped.endswith((".", "!", "?", ":", "。", "？", "！")):
            flush()
    flush()
    return "\n\n".join(paragraphs)


def text_to_blocks(text: str) -> list[dict]:
    """Convert plain text into BlockNote paragraph blocks (one per paragraph)."""
    blocks = []
    for para in text.split("\n\n"):
        para = para.strip()
        if para:
            blocks.append(
                {
                    "type": "paragraph",
                    "content": [{"type": "text", "text": para, "styles": {}}],
                }
            )
    return blocks


def _extract_pdf(path: Path) -> list[Unit]:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    units: list[Unit] = []
    for i, page in enumerate(reader.pages, start=1):
        text = normalize_extracted_text(page.extract_text() or "")
        if text.strip():
            units.append((text, {"page": i}))
    if not units:
        raise ExtractionError(
            "No extractable text found (scanned PDF?). Convert pages to images to OCR them."
        )
    return units


def _extract_docx(path: Path) -> list[Unit]:
    import docx

    doc = docx.Document(str(path))
    units: list[Unit] = []
    buf: list[str] = []
    para_start = 1
    for i, para in enumerate(doc.paragraphs, start=1):
        if para.text.strip():
            buf.append(para.text)
        # Group ~15 paragraphs per unit to keep loc ranges meaningful
        if len(buf) >= 15:
            units.append(("\n".join(buf), {"paragraphs": f"{para_start}-{i}"}))
            buf, para_start = [], i + 1
    if buf:
        units.append(("\n".join(buf), {"paragraphs": f"{para_start}+"}))
    return units


def _extract_text_file(path: Path) -> list[Unit]:
    raw = path.read_bytes()
    for enc in ("utf-8", "utf-16", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ExtractionError("Could not decode file as text")

    if path.suffix.lower() == ".csv":
        # Render CSV rows as readable lines so retrieval sees column context
        rows = list(csv.reader(io.StringIO(text)))
        if rows:
            header = rows[0]
            lines = [", ".join(header)]
            for row in rows[1:]:
                lines.append("; ".join(f"{h}: {v}" for h, v in zip(header, row)))
            text = "\n".join(lines)
    return [(text, None)]


def _extract_image(path: Path) -> list[Unit]:
    try:
        import pytesseract
        from PIL import Image
    except ImportError as e:
        raise ExtractionError(f"OCR dependencies missing: {e}") from e
    try:
        text = pytesseract.image_to_string(Image.open(path), lang="eng+vie")
    except pytesseract.TesseractNotFoundError as e:
        raise ExtractionError(
            "Tesseract binary not found. Install it: brew install tesseract tesseract-lang"
        ) from e
    if not text.strip():
        raise ExtractionError("OCR produced no text from this image")
    return [(normalize_extracted_text(text), {"source": "ocr"})]


def _extract_sync(path: Path) -> list[Unit]:
    ext = path.suffix.lower()
    if ext == ".pdf":
        return _extract_pdf(path)
    if ext == ".docx":
        return _extract_docx(path)
    if ext in TEXT_EXTS:
        return _extract_text_file(path)
    if ext in IMAGE_EXTS:
        return _extract_image(path)
    raise ExtractionError(f"Unsupported file type: {ext}")


async def extract_file(path: Path) -> list[Unit]:
    """Run extraction in a thread - OCR/PDF parsing is CPU-bound."""
    return await asyncio.to_thread(_extract_sync, path)


def extract_note_text(blocks: list | dict | None) -> str:
    """Flatten BlockNote JSON into plain text for indexing."""
    out: list[str] = []

    def walk(node) -> None:
        if isinstance(node, list):
            for item in node:
                walk(item)
        elif isinstance(node, dict):
            if isinstance(node.get("text"), str):
                out.append(node["text"])
            for key in ("content", "children"):
                if node.get(key):
                    walk(node[key])
            if node.get("type") in {"paragraph", "heading", "bulletListItem", "numberedListItem"}:
                out.append("\n")

    walk(blocks)
    return "".join(out).strip()
