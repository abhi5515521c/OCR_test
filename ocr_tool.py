#!/usr/bin/env python3
"""
Unlimited OCR Tool -- CLI + optional API server
================================================
Built on Baidu's Unlimited-OCR model (baidu/Unlimited-OCR, HuggingFace).

Usage examples
--------------
# Single image (gundam mode -- default, great for dense/complex docs)
python ocr_tool.py image.jpg

# Single image, base mode (better for full-page clean layouts)
python ocr_tool.py image.jpg --mode base

# Folder of images (concurrent, 4 workers)
python ocr_tool.py ./my_images/ --workers 4

# Multi-page PDF (one-shot long-document parsing, keeps cross-page context)
python ocr_tool.py document.pdf

# PDF with custom DPI for image extraction
python ocr_tool.py document.pdf --dpi 300

# Custom output directory
python ocr_tool.py document.pdf --output ./results/

# Start optional REST API server
python ocr_tool.py --serve
python ocr_tool.py --serve --port 9000
"""

import argparse
import json
import logging
import os
import shutil
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import List

# ── Fix Windows console encoding so log messages never crash on non-ASCII ─────
if sys.platform == "win32":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
    stream=sys.stderr,
)
log = logging.getLogger("unlimited-ocr")

# ── Constants ─────────────────────────────────────────────────────────────────
DEFAULT_MODEL      = "baidu/Unlimited-OCR"
DEFAULT_OUTPUT_DIR = Path("ocr_output")
DEFAULT_DPI        = 200      # PDF-to-image DPI (200 balances speed vs quality)
DEFAULT_WORKERS    = 2        # concurrent threads for folder mode
MAX_LENGTH         = 32768
NGRAM_SIZE         = 35
IMAGE_EXTENSIONS   = {".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif", ".webp"}

# ── Model singleton ───────────────────────────────────────────────────────────
_model     = None
_tokenizer = None


def load_model(model_name: str = DEFAULT_MODEL):
    """Load (and cache) the Unlimited-OCR model + tokenizer.

    On first call this downloads the model weights from HuggingFace and moves
    everything to the best available device (CUDA > CPU).  Subsequent calls
    return the cached objects.
    """
    global _model, _tokenizer
    if _model is not None:
        return _model, _tokenizer

    try:
        import torch
        from transformers import AutoModel, AutoTokenizer
    except ImportError:
        log.error(
            "Required packages missing. "
            "Run:  pip install torch torchvision transformers"
        )
        sys.exit(1)

    # Pick the best available device
    if torch.cuda.is_available():
        device = "cuda"
        dtype  = torch.bfloat16
        log.info("CUDA GPU detected: %s", torch.cuda.get_device_name(0))
    else:
        device = "cpu"
        # bfloat16 is not supported on plain CPU for all ops; use float32
        dtype  = torch.float32
        log.warning(
            "No CUDA GPU found (detected: CPU only). "
            "The model will run on CPU -- expect MUCH slower inference. "
            "For best results use an NVIDIA GPU with CUDA."
        )

    log.info("Loading tokenizer from '%s' ...", model_name)
    _tokenizer = AutoTokenizer.from_pretrained(model_name, trust_remote_code=True)

    log.info(
        "Loading model from '%s'  "
        "(first run downloads weights -- may take several minutes) ...",
        model_name,
    )
    _model = AutoModel.from_pretrained(
        model_name,
        trust_remote_code=True,
        use_safetensors=True,
        torch_dtype=dtype,
    )
    _model = _model.eval().to(device)
    log.info("Model ready on device: %s", device)
    return _model, _tokenizer


# ── PDF to images ─────────────────────────────────────────────────────────────

def pdf_to_images(pdf_path: Path, dpi: int = DEFAULT_DPI) -> List[Path]:
    """Convert every page of *pdf_path* to a PNG in a temp directory.

    Returns an ordered list of image paths.  The caller must clean up
    ``paths[0].parent`` when finished.
    """
    try:
        import fitz  # PyMuPDF
    except ImportError:
        log.error("PyMuPDF is not installed.  Run:  pip install pymupdf")
        sys.exit(1)

    doc   = fitz.open(str(pdf_path))
    scale = dpi / 72.0
    mat   = fitz.Matrix(scale, scale)
    tmp   = Path(tempfile.mkdtemp(prefix="unlimited_ocr_pdf_"))
    paths: List[Path] = []

    log.info(
        "Converting %d PDF page(s) to images at %d DPI ...",
        len(doc), dpi,
    )
    for i, page in enumerate(doc):
        out_path = tmp / f"page_{i:04d}.png"
        pix = page.get_pixmap(matrix=mat)
        pix.save(str(out_path))
        paths.append(out_path)

    doc.close()
    log.info("PDF converted: %d image(s) written to %s", len(paths), tmp)
    return paths


# ── Output helpers ────────────────────────────────────────────────────────────

def ensure_output_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def collect_results(output_dir: Path) -> dict:
    """Gather every .txt / .md / .json file the model wrote into a dict."""
    results: dict = {}
    if not output_dir.exists():
        return {"error": "No output produced"}

    for f in sorted(output_dir.rglob("*")):
        if not f.is_file():
            continue
        rel = str(f.relative_to(output_dir))
        if f.suffix == ".json":
            try:
                results[rel] = json.loads(f.read_text(encoding="utf-8"))
            except Exception:
                results[rel] = f.read_text(encoding="utf-8", errors="replace")
        elif f.suffix in {".txt", ".md"}:
            results[rel] = f.read_text(encoding="utf-8", errors="replace")

    return results


# ── Core OCR functions ────────────────────────────────────────────────────────

def run_single_image(
    image_path: Path,
    output_dir: Path,
    mode: str = "gundam",
    model_name: str = DEFAULT_MODEL,
) -> Path:
    """Run OCR on one image and save results to *output_dir*.

    mode='gundam'
        base_size=1024, image_size=640, crop_mode=True
        Best for dense, complex documents (invoices, forms, handwritten notes).

    mode='base'
        base_size=1024, image_size=1024, crop_mode=False
        Best for clean full-page layouts (books, scanned pages).
    """
    model, tokenizer = load_model(model_name)
    ensure_output_dir(output_dir)

    if mode == "gundam":
        base_size, image_size, crop_mode = 1024, 640, True
    else:  # base
        base_size, image_size, crop_mode = 1024, 1024, False

    log.info("[single/%s]  %s", mode, image_path.name)
    t0 = time.perf_counter()

    model.infer(
        tokenizer,
        prompt="<image>document parsing.",
        image_file=str(image_path),
        output_path=str(output_dir),
        base_size=base_size,
        image_size=image_size,
        crop_mode=crop_mode,
        max_length=MAX_LENGTH,
        no_repeat_ngram_size=NGRAM_SIZE,
        ngram_window=128,
        save_results=True,
    )

    elapsed = time.perf_counter() - t0
    log.info("[single/%s]  done in %.1fs", mode, elapsed)
    return output_dir


def run_multi_page(
    image_paths: List[Path],
    output_dir: Path,
    model_name: str = DEFAULT_MODEL,
) -> Path:
    """Run one-shot multi-page OCR -- all pages processed together.

    The model maintains cross-page context (ngram_window=1024), giving
    coherent output for long documents rather than disconnected per-page chunks.
    """
    model, tokenizer = load_model(model_name)
    ensure_output_dir(output_dir)

    log.info(
        "[multi]  Processing %d page(s) as a single long document ...",
        len(image_paths),
    )
    t0 = time.perf_counter()

    model.infer_multi(
        tokenizer,
        prompt="<image>Multi page parsing.",
        image_files=[str(p) for p in image_paths],
        output_path=str(output_dir),
        image_size=1024,
        max_length=MAX_LENGTH,
        no_repeat_ngram_size=NGRAM_SIZE,
        ngram_window=1024,
        save_results=True,
    )

    elapsed = time.perf_counter() - t0
    log.info("[multi]  done in %.1fs", elapsed)
    return output_dir


def run_batch_folder(
    folder: Path,
    output_dir: Path,
    mode: str = "gundam",
    workers: int = DEFAULT_WORKERS,
    model_name: str = DEFAULT_MODEL,
) -> None:
    """Process every image in *folder* with up to *workers* concurrent threads.

    The model is loaded once before the pool starts so all threads share the
    same GPU-resident weights without re-loading.
    """
    images = sorted(
        p for p in folder.iterdir()
        if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
    )
    if not images:
        log.warning("No supported image files found in '%s'", folder)
        return

    log.info(
        "Batch: %d image(s) in '%s',  mode=%s,  workers=%d",
        len(images), folder, mode, workers,
    )
    ensure_output_dir(output_dir)

    # Load model before spawning threads to avoid concurrent download races
    load_model(model_name)

    done = failed = 0

    def _process(img: Path) -> str:
        img_out = output_dir / img.stem
        run_single_image(img, img_out, mode=mode, model_name=model_name)
        return img.name

    with ThreadPoolExecutor(max_workers=workers) as exe:
        futures = {exe.submit(_process, img): img for img in images}
        for fut in as_completed(futures):
            img = futures[fut]
            try:
                fut.result()
                done += 1
                log.info("  OK  %s  (%d / %d)", img.name, done + failed, len(images))
            except Exception as exc:
                failed += 1
                log.error("  FAIL  %s  -- %s", img.name, exc)

    log.info("Batch finished.  OK: %d   Failed: %d", done, failed)


# ── Optional REST API server ──────────────────────────────────────────────────

def start_server(
    host: str = "0.0.0.0",
    port: int = 8765,
    model_name: str = DEFAULT_MODEL,
) -> None:
    """
    FastAPI REST server.

    Endpoints
    ---------
    GET  /health          -- liveness probe
    POST /ocr/single      -- single image    (form fields: file, mode=gundam|base)
    POST /ocr/multi       -- multiple images as one long document (form: files[])
    POST /ocr/pdf         -- PDF upload      (form fields: file, dpi=200)
    """
    try:
        from fastapi import FastAPI, File, Form, UploadFile
        from fastapi.middleware.cors import CORSMiddleware
        import uvicorn
    except ImportError:
        log.error(
            "Server deps missing.  "
            "Run:  pip install fastapi uvicorn python-multipart"
        )
        sys.exit(1)

    app = FastAPI(
        title="Unlimited OCR API",
        description=(
            "One-shot long-horizon document parsing "
            "powered by Baidu Unlimited-OCR (HuggingFace)."
        ),
        version="1.0.0",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Eager load so first HTTP request has no cold-start delay
    load_model(model_name)

    @app.get("/health")
    def health():
        return {"status": "ok", "model": model_name}

    @app.post("/ocr/single")
    async def ocr_single(
        file: UploadFile = File(...),
        mode: str = Form("gundam"),
    ):
        """OCR a single uploaded image. Returns all output files as a JSON dict."""
        tmp = Path(tempfile.mkdtemp(prefix="ulimitocr_"))
        try:
            img_path = tmp / (file.filename or "image.png")
            img_path.write_bytes(await file.read())
            out_dir  = tmp / "output"
            run_single_image(img_path, out_dir, mode=mode, model_name=model_name)
            return collect_results(out_dir)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    @app.post("/ocr/multi")
    async def ocr_multi(files: List[UploadFile] = File(...)):
        """OCR multiple images as a single long document (maintains cross-page context)."""
        tmp = Path(tempfile.mkdtemp(prefix="ulimitocr_"))
        try:
            img_paths: List[Path] = []
            for f in files:
                p = tmp / (f.filename or "image.png")
                p.write_bytes(await f.read())
                img_paths.append(p)
            img_paths.sort()
            out_dir = tmp / "output"
            run_multi_page(img_paths, out_dir, model_name=model_name)
            return collect_results(out_dir)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    @app.post("/ocr/pdf")
    async def ocr_pdf(
        file: UploadFile = File(...),
        dpi: int = Form(DEFAULT_DPI),
    ):
        """Upload a PDF, convert to images, run one-shot multi-page OCR."""
        tmp = Path(tempfile.mkdtemp(prefix="ulimitocr_"))
        try:
            pdf_path  = tmp / (file.filename or "document.pdf")
            pdf_path.write_bytes(await file.read())
            img_paths = pdf_to_images(pdf_path, dpi=dpi)
            out_dir   = tmp / "output"
            run_multi_page(img_paths, out_dir, model_name=model_name)
            return collect_results(out_dir)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    log.info("Starting Unlimited OCR API server on  http://%s:%d", host, port)
    log.info("  Docs available at:  http://localhost:%d/docs", port)
    uvicorn.run(app, host=host, port=port)


# ── CLI parser ────────────────────────────────────────────────────────────────

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="ocr_tool",
        description=(
            "Baidu Unlimited OCR -- one-shot long-document parsing on NVIDIA GPU.\n"
            "Handles single images, folders, and multi-page PDFs."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )

    p.add_argument(
        "input",
        nargs="?",
        metavar="FILE_OR_DIR",
        help=(
            "Path to an image file, a folder of images, or a PDF.  "
            "Omit when using --serve."
        ),
    )
    p.add_argument(
        "--mode", "-m",
        choices=["gundam", "base"],
        default="gundam",
        help=(
            "Single-image inference mode (ignored for PDFs).\n"
            "  gundam (default) -- dense/complex documents  "
            "(image_size=640, crop_mode=True)\n"
            "  base             -- clean full-page layouts  "
            "(image_size=1024, crop_mode=False)"
        ),
    )
    p.add_argument(
        "--output", "-o",
        default=str(DEFAULT_OUTPUT_DIR),
        metavar="DIR",
        help="Directory where results are saved  (default: ocr_output).",
    )
    p.add_argument(
        "--dpi",
        type=int,
        default=DEFAULT_DPI,
        help="DPI for PDF-to-image conversion  (default: 200).",
    )
    p.add_argument(
        "--workers", "-j",
        type=int,
        default=DEFAULT_WORKERS,
        help="Concurrent threads for folder batch mode  (default: 2).",
    )
    p.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        help="HuggingFace model ID or local path  (default: baidu/Unlimited-OCR).",
    )
    p.add_argument(
        "--serve",
        action="store_true",
        help="Start the REST API server instead of processing files.",
    )
    p.add_argument(
        "--host",
        default="0.0.0.0",
        help="API server host  (default: 0.0.0.0).",
    )
    p.add_argument(
        "--port",
        type=int,
        default=8765,
        help="API server port  (default: 8765).",
    )

    return p


# ── Entry point ───────────────────────────────────────────────────────────────

def main() -> None:
    parser = build_parser()
    args   = parser.parse_args()

    # Server mode
    if args.serve:
        start_server(host=args.host, port=args.port, model_name=args.model)
        return

    # Require input when not serving
    if not args.input:
        parser.print_help()
        sys.exit(1)

    input_path = Path(args.input).expanduser().resolve()
    if not input_path.exists():
        log.error("Input path does not exist: %s", input_path)
        sys.exit(1)

    output_dir = Path(args.output).expanduser().resolve()

    # PDF
    if input_path.is_file() and input_path.suffix.lower() == ".pdf":
        log.info("PDF input: %s", input_path.name)
        img_paths = pdf_to_images(input_path, dpi=args.dpi)
        doc_out   = output_dir / input_path.stem
        run_multi_page(img_paths, doc_out, model_name=args.model)
        if img_paths:
            shutil.rmtree(img_paths[0].parent, ignore_errors=True)
        log.info("Results saved to: %s", doc_out)

    # Folder batch
    elif input_path.is_dir():
        log.info("Folder input: %s", input_path)
        run_batch_folder(
            input_path,
            output_dir / input_path.name,
            mode=args.mode,
            workers=args.workers,
            model_name=args.model,
        )
        log.info("All results saved under: %s", output_dir / input_path.name)

    # Single image
    elif input_path.is_file() and input_path.suffix.lower() in IMAGE_EXTENSIONS:
        log.info("Image input [%s]: %s", args.mode, input_path.name)
        img_out = output_dir / input_path.stem
        run_single_image(input_path, img_out, mode=args.mode, model_name=args.model)
        log.info("Results saved to: %s", img_out)

    else:
        log.error(
            "Unsupported input '%s'.  Expected an image file, a folder, or a PDF.",
            input_path,
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
