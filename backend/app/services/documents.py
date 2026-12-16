"""Document validation, safe UUID storage, PyMuPDF text/page-offset extraction, and optional OCR check."""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import uuid
from dataclasses import dataclass
from pathlib import Path

from PIL import Image
import io

try:
    import pymupdf  # type: ignore[import-not-found]
except ImportError:
    pymupdf = None  # type: ignore[assignment]

from app.core.config import get_settings
from app.core.errors import CareIQError

ALLOWED_EXTENSIONS = {".pdf", ".txt", ".png", ".jpg", ".jpeg"}
EXTENSION_MIME_MAP = {
    ".pdf": "application/pdf",
    ".txt": "text/plain",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}


@dataclass
class ExtractedPageData:
    page_number: int
    text_content: str
    char_offset_start: int
    char_offset_end: int
    ocr_used: bool
    needs_manual_review: bool


@dataclass
class IngestionResult:
    sanitized_filename: str
    storage_key: str
    mime_type: str
    size_bytes: int
    sha256: str
    page_count: int
    extraction_status: str
    extraction_error: str | None
    pages: list[ExtractedPageData]


def sanitize_filename(raw_name: str) -> str:
    if not raw_name or "\x00" in raw_name:
        raise CareIQError("INVALID_FILENAME", "Filename is empty or contains null bytes.", 422)
    # Strip any directory segments (Windows or POSIX)
    base = raw_name.replace("\\", "/").split("/")[-1].strip()
    if not base or base in {".", ".."}:
        raise CareIQError("INVALID_FILENAME", "Filename is invalid.", 422)
    if ".." in raw_name or raw_name.startswith(("/", "\\")):
        raise CareIQError("PATH_TRAVERSAL_BLOCKED", "Path traversal sequences are not allowed in filenames.", 422)
    cleaned = re.sub(r"[^A-Za-z0-9._\- ]+", "_", base).strip(" ._")
    if not cleaned:
        raise CareIQError("INVALID_FILENAME", "Filename contains no safe characters.", 422)
    return cleaned[:180]


def _detect_and_verify_bytes(ext: str, content: bytes) -> str:
    if ext == ".pdf":
        if not content.startswith(b"%PDF-"):
            raise CareIQError("INVALID_FILE_CONTENT", "File extension is .pdf but content is not a valid PDF header.", 415)
        return "application/pdf"
    if ext == ".png":
        if not content.startswith(b"\x89PNG\r\n\x1a\n"):
            raise CareIQError("INVALID_FILE_CONTENT", "File content is not a valid PNG image.", 415)
        try:
            with Image.open(io.BytesIO(content)) as img:
                img.verify()
        except Exception as exc:
            raise CareIQError("CORRUPT_IMAGE", f"PNG image could not be verified: {exc}", 422) from exc
        return "image/png"
    if ext in {".jpg", ".jpeg"}:
        if not content.startswith(b"\xff\xd8\xff"):
            raise CareIQError("INVALID_FILE_CONTENT", "File content is not a valid JPEG image.", 415)
        try:
            with Image.open(io.BytesIO(content)) as img:
                img.verify()
        except Exception as exc:
            raise CareIQError("CORRUPT_IMAGE", f"JPEG image could not be verified: {exc}", 422) from exc
        return "image/jpeg"
    if ext == ".txt":
        if b"\x00" in content:
            raise CareIQError("INVALID_FILE_CONTENT", "Text upload contains binary null bytes.", 415)
        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise CareIQError("INVALID_FILE_CONTENT", "Text file must be UTF-8 encoded.", 415) from exc
        lowered = text.lower()
        if "<script" in lowered or "<svg" in lowered or "<!doctype html" in lowered:
            raise CareIQError("UNSAFE_CONTENT", "HTML/SVG/script content is not allowed in clinical text uploads.", 415)
        return "text/plain"
    raise CareIQError("UNSUPPORTED_MEDIA_TYPE", f"Unsupported file extension '{ext}'.", 415)


def _try_tesseract_on_image_bytes(image_bytes: bytes) -> str | None:
    cmd = get_settings().resolved_tesseract_cmd
    if not cmd:
        return None
    try:
        proc = subprocess.run(
            [cmd, "stdin", "stdout", "--psm", "6"],
            input=image_bytes,
            capture_output=True,
            timeout=15,
            check=False,
        )
        if proc.returncode == 0:
            return proc.stdout.decode("utf-8", errors="replace").strip()
    except Exception:
        return None
    return None


def validate_and_extract_document(raw_filename: str, content: bytes) -> IngestionResult:
    settings = get_settings()
    if not content:
        raise CareIQError("EMPTY_FILE", "Uploaded file is empty.", 422)
    if len(content) > settings.max_upload_bytes:
        raise CareIQError(
            "PAYLOAD_TOO_LARGE",
            f"File exceeds maximum allowed size of {settings.careiq_max_upload_mb} MB.",
            413,
        )

    sanitized = sanitize_filename(raw_filename)
    ext = Path(sanitized).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise CareIQError(
            "UNSUPPORTED_MEDIA_TYPE",
            f"Unsupported file type '{ext or 'none'}'. Allowed: PDF, TXT, PNG, JPG, JPEG.",
            415,
        )

    mime_type = _detect_and_verify_bytes(ext, content)
    sha256 = hashlib.sha256(content).hexdigest()
    storage_key = f"{uuid.uuid4().hex}{ext}"

    pages: list[ExtractedPageData] = []
    extraction_status = "EXTRACTED"
    extraction_error: str | None = None
    running_offset = 0

    if ext == ".pdf":
        if pymupdf is not None:
            try:
                doc = pymupdf.open(stream=content, filetype="pdf")
            except Exception as exc:
                raise CareIQError("CORRUPT_PDF", "PDF file is corrupted or unreadable.", 422) from exc

            try:
                if doc.is_encrypted:
                    raise CareIQError(
                        "ENCRYPTED_PDF",
                        "Encrypted or password-protected PDFs cannot be ingested. Please upload an unencrypted synthetic PDF.",
                        422,
                    )
                if doc.page_count == 0:
                    raise CareIQError("CORRUPT_PDF", "PDF contains zero pages.", 422)
                if doc.page_count > 100:
                    raise CareIQError("TOO_MANY_PAGES", "PDF exceeds maximum allowed page limit (100 pages).", 422)

                any_empty = False
                any_text = False
                for idx in range(doc.page_count):
                    page = doc.load_page(idx)
                    text = (page.get_text("text") or "").strip()
                    ocr_used = False
                    needs_review = False
                    if len(text) < 10:
                        # Attempt optional OCR ONLY when Tesseract is actually installed (avoids pixmap DoS)
                        if get_settings().resolved_tesseract_cmd is not None:
                            pix = page.get_pixmap(dpi=150)
                            ocr_text = _try_tesseract_on_image_bytes(pix.tobytes("png"))
                        else:
                            ocr_text = None
                        if ocr_text:
                            text = ocr_text
                            ocr_used = True
                            needs_review = True
                            any_text = True
                        else:
                            any_empty = True
                            needs_review = True
                    else:
                        any_text = True

                    start = running_offset
                    end = start + len(text)
                    running_offset = end + 1
                    pages.append(
                        ExtractedPageData(
                            page_number=idx + 1,
                            text_content=text,
                            char_offset_start=start,
                            char_offset_end=end,
                            ocr_used=ocr_used,
                            needs_manual_review=needs_review,
                        )
                    )

                if not any_text and any_empty:
                    extraction_status = "OCR_UNAVAILABLE"
                    extraction_error = (
                        "Scanned/image-only PDF detected, and Tesseract OCR is not installed on this host. "
                        "Please enter observations manually or install Tesseract."
                    )
                elif any_empty:
                    extraction_status = "PARTIAL"
                    extraction_error = "One or more pages had insufficient embedded text and require manual review."
            finally:
                doc.close()
        else:
            from pypdf import PdfReader

            try:
                reader = PdfReader(io.BytesIO(content))
            except Exception as exc:
                raise CareIQError("CORRUPT_PDF", "PDF file is corrupted or unreadable.", 422) from exc

            if reader.is_encrypted:
                raise CareIQError(
                    "ENCRYPTED_PDF",
                    "Encrypted or password-protected PDFs cannot be ingested. Please upload an unencrypted synthetic PDF.",
                    422,
                )
            page_count = len(reader.pages)
            if page_count == 0:
                raise CareIQError("CORRUPT_PDF", "PDF contains zero pages.", 422)
            if page_count > 100:
                raise CareIQError("TOO_MANY_PAGES", "PDF exceeds maximum allowed page limit (100 pages).", 422)

            any_empty = False
            any_text = False
            for idx, page in enumerate(reader.pages):
                try:
                    text = (page.extract_text() or "").strip()
                except Exception:
                    text = ""
                needs_review = False
                if len(text) < 10:
                    any_empty = True
                    needs_review = True
                else:
                    any_text = True

                start = running_offset
                end = start + len(text)
                running_offset = end + 1
                pages.append(
                    ExtractedPageData(
                        page_number=idx + 1,
                        text_content=text,
                        char_offset_start=start,
                        char_offset_end=end,
                        ocr_used=False,
                        needs_manual_review=needs_review,
                    )
                )

            if not any_text and any_empty:
                extraction_status = "OCR_UNAVAILABLE"
                extraction_error = (
                    "Scanned/image-only PDF detected, and OCR is unavailable in this runtime. "
                    "Please enter observations manually."
                )
            elif any_empty:
                extraction_status = "PARTIAL"
                extraction_error = "One or more pages had insufficient embedded text and require manual review."

    elif ext == ".txt":
        text = content.decode("utf-8").strip()
        if not text:
            raise CareIQError("EMPTY_FILE", "Text document contains no readable content.", 422)
        pages.append(
            ExtractedPageData(
                page_number=1,
                text_content=text,
                char_offset_start=0,
                char_offset_end=len(text),
                ocr_used=False,
                needs_manual_review=False,
            )
        )

    else:
        # PNG / JPG
        ocr_text = _try_tesseract_on_image_bytes(content)
        if ocr_text:
            pages.append(
                ExtractedPageData(
                    page_number=1,
                    text_content=ocr_text,
                    char_offset_start=0,
                    char_offset_end=len(ocr_text),
                    ocr_used=True,
                    needs_manual_review=True,
                )
            )
            extraction_status = "PARTIAL"
            extraction_error = "Text extracted via OCR; clinician verification required."
        else:
            pages.append(
                ExtractedPageData(
                    page_number=1,
                    text_content="",
                    char_offset_start=0,
                    char_offset_end=0,
                    ocr_used=False,
                    needs_manual_review=True,
                )
            )
            extraction_status = "OCR_UNAVAILABLE"
            extraction_error = (
                "Image stored safely, but Tesseract OCR is not installed on this host. "
                "Please enter findings manually."
            )

    # Persist bytes under private storage (Vercel Blob when configured, else local upload_dir)
    from app.services.storage import put_stored_bytes

    put_stored_bytes(storage_key, content, content_type=mime_type)

    return IngestionResult(
        sanitized_filename=sanitized,
        storage_key=storage_key,
        mime_type=mime_type,
        size_bytes=len(content),
        sha256=sha256,
        page_count=len(pages),
        extraction_status=extraction_status,
        extraction_error=extraction_error,
        pages=pages,
    )


def resolve_stored_file(storage_key: str) -> Path:
    if "/" in storage_key or "\\" in storage_key or ".." in storage_key or "\x00" in storage_key:
        raise CareIQError("INVALID_STORAGE_KEY", "Invalid document storage identifier.", 400)
    upload_root = get_settings().upload_dir.resolve()
    target = (upload_root / storage_key).resolve()
    if not str(target).startswith(str(upload_root) + os.sep) or not target.is_file():
        raise CareIQError("NOT_FOUND", "Stored document file not found.", 404)
    return target
