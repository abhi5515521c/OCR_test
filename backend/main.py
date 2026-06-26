import uuid
import logging
import shutil
import tempfile
from pathlib import Path
from typing import List

import fitz  # PyMuPDF
from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from services.ocr_service import OCRService

# ── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ── App ────────────────────────────────────────────────────────────────────────
app = FastAPI(
    title="OCR Text Extractor API",
    description="Extract text from images and PDFs using PaddleOCR",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Directories ────────────────────────────────────────────────────────────────
UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

IMAGE_TYPES      = {"image/png", "image/jpeg", "image/jpg", "image/webp"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
PDF_TYPES        = {"application/pdf"}
PDF_EXTENSION    = ".pdf"

# ── Lazy-load OCR service ─────────────────────────────────────────────────────
_ocr_service: OCRService | None = None


def get_ocr_service() -> OCRService:
    global _ocr_service
    if _ocr_service is None:
        logger.info("Initialising PaddleOCR (first request)…")
        _ocr_service = OCRService()
    return _ocr_service


# ── Helpers ────────────────────────────────────────────────────────────────────

def _build_response(ocr_results: list, page_count: int = 1) -> dict:
    """Build the standard JSON response shape."""
    full_text = "\n".join(r["text"] for r in ocr_results)
    return {
        "success":    True,
        "text":       full_text,
        "results":    ocr_results,
        "word_count": len(full_text.split()),
        "page_count": page_count,
    }


def _pdf_to_images(pdf_path: Path, dpi: int = 200) -> List[Path]:
    """Render every PDF page to a PNG and return their paths."""
    doc    = fitz.open(str(pdf_path))
    mat    = fitz.Matrix(dpi / 72.0, dpi / 72.0)
    tmp    = Path(tempfile.mkdtemp(prefix="ocr_pdf_"))
    paths: List[Path] = []

    logger.info("Converting %d PDF page(s) at %d DPI …", len(doc), dpi)
    for i, page in enumerate(doc):
        out = tmp / f"page_{i:04d}.png"
        page.get_pixmap(matrix=mat).save(str(out))
        paths.append(out)

    doc.close()
    return paths


# ── Routes ─────────────────────────────────────────────────────────────────────

@app.get("/")
def root():
    return {"message": "OCR Text Extractor API is running", "version": "2.0.0"}


@app.get("/health")
def health():
    return {"status": "healthy"}


@app.post("/extract-text")
async def extract_text(file: UploadFile = File(...)):
    """
    Extract text from an image file (PNG / JPG / JPEG / WEBP).

    Response:
        { success, text, results:[{text, confidence, bbox}], word_count, page_count }
    """
    ct = file.content_type or ""
    if ct not in IMAGE_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported type '{ct}'. Use /extract-pdf for PDFs.",
        )

    suffix = Path(file.filename or "upload").suffix.lower()
    if suffix not in IMAGE_EXTENSIONS:
        suffix = ".jpg"

    file_path = UPLOAD_DIR / f"{uuid.uuid4()}{suffix}"
    try:
        contents = await file.read()
        if not contents:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")

        file_path.write_bytes(contents)
        logger.info("Image upload saved: %s (%d bytes)", file_path.name, len(contents))

        service = get_ocr_service()
        ocr_results = service.extract_text(str(file_path))
        return JSONResponse(content=_build_response(ocr_results, page_count=1))

    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Image OCR failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"OCR processing failed: {exc}")
    finally:
        try:
            file_path.unlink(missing_ok=True)
        except Exception:
            pass


@app.post("/extract-pdf")
async def extract_pdf(file: UploadFile = File(...), dpi: int = 200):
    """
    Extract text from a PDF by converting each page to an image, then running
    PaddleOCR on every page and concatenating the results.

    Query params:
        dpi  — render quality (default 200; increase for better accuracy on small text)

    Response:
        { success, text, results:[{text, confidence, bbox, page}], word_count, page_count }
    """
    ct = file.content_type or ""
    filename = (file.filename or "document.pdf").lower()

    if ct not in PDF_TYPES and not filename.endswith(".pdf"):
        raise HTTPException(
            status_code=400,
            detail=f"Expected a PDF file, got content-type '{ct}'.",
        )

    pdf_path = UPLOAD_DIR / f"{uuid.uuid4()}.pdf"
    tmp_dir: Path | None = None

    try:
        contents = await file.read()
        if not contents:
            raise HTTPException(status_code=400, detail="Uploaded PDF is empty.")

        pdf_path.write_bytes(contents)
        logger.info("PDF upload saved: %s (%d bytes)", pdf_path.name, len(contents))

        # Convert pages to images
        img_paths = _pdf_to_images(pdf_path, dpi=dpi)
        tmp_dir   = img_paths[0].parent if img_paths else None
        page_count = len(img_paths)

        service     = get_ocr_service()
        all_results = []

        for page_num, img_path in enumerate(img_paths, start=1):
            logger.info("OCR page %d / %d …", page_num, page_count)
            page_results = service.extract_text(str(img_path))
            # Tag each result with its page number
            for r in page_results:
                r["page"] = page_num
            all_results.extend(page_results)

        return JSONResponse(content=_build_response(all_results, page_count=page_count))

    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("PDF OCR failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"PDF OCR failed: {exc}")
    finally:
        try:
            pdf_path.unlink(missing_ok=True)
        except Exception:
            pass
        if tmp_dir:
            shutil.rmtree(tmp_dir, ignore_errors=True)
