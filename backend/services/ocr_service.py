import os
# Disable oneDNN/MKLDNN before paddlepaddle initialization to prevent ConvertPirAttribute2RuntimeAttribute issues on CPU
os.environ["FLAGS_use_mkldnn"] = "0"
os.environ["PADDLE_PDX_ENABLE_MKLDNN_BYDEFAULT"] = "0"

import logging
from typing import Any

logger = logging.getLogger(__name__)


class OCRService:
    """
    Wrapper around PaddleOCR that handles both the legacy 2.x API
    and the new pipeline-based 3.x API transparently.
    """

    def __init__(self):
        self._ocr = None
        self._use_pipeline = False
        self._init_ocr()

    def _init_ocr(self):
        from paddleocr import PaddleOCR

        # Try progressively simpler constructor signatures until one works.
        # PaddleOCR 3.x removed many legacy kwargs (show_log, use_angle_cls, etc.)
        constructors = [
            # 3.x preferred
            lambda: PaddleOCR(lang="en", enable_mkldnn=False),
            # 2.x with angle classification
            lambda: PaddleOCR(use_angle_cls=True, lang="en", enable_mkldnn=False),
            # bare minimum fallback
            lambda: PaddleOCR(enable_mkldnn=False),
        ]

        last_err = None
        for ctor in constructors:
            try:
                self._ocr = ctor()
                break
            except TypeError as e:
                last_err = e
                continue

        if self._ocr is None:
            raise RuntimeError(f"Could not initialise PaddleOCR: {last_err}")

        # Detect which call API is available
        if hasattr(self._ocr, 'predict'):
            self._use_pipeline = True
            logger.info("PaddleOCR 3.x pipeline API initialised.")
        else:
            self._use_pipeline = False
            logger.info("PaddleOCR 2.x classic API initialised.")

    def extract_text(self, image_path: str) -> list[dict[str, Any]]:
        """
        Run OCR on *image_path* and return a list of detections.

        Each detection:
            {
                "text":       str,
                "confidence": float (0–1),
                "bbox":       [[x1,y1],[x2,y2],[x3,y3],[x4,y4]]
            }
        """
        if self._use_pipeline:
            return self._extract_pipeline(image_path)
        return self._extract_classic(image_path)

    # ── 3.x pipeline API ─────────────────────────────────────────────────────
    def _extract_pipeline(self, image_path: str) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        try:
            raw = self._ocr.predict(image_path)
        except Exception:
            # Fallback to classic call signature
            return self._extract_classic(image_path)

        if not raw:
            return results

        for item in raw:
            # 3.x returns a list of result dicts per image
            if isinstance(item, dict):
                rec_texts  = item.get("rec_texts", [])
                rec_scores = item.get("rec_scores", [])
                det_boxes  = item.get("det_polys") or item.get("dt_polys") or item.get("det_boxes", [])
                for i, text in enumerate(rec_texts):
                    conf  = rec_scores[i] if i < len(rec_scores) else 1.0
                    bbox  = det_boxes[i]  if i < len(det_boxes)  else []
                    results.append({
                        "text":       text,
                        "confidence": round(float(conf), 4),
                        "bbox":       bbox.tolist() if hasattr(bbox, "tolist") else bbox,
                    })
            elif isinstance(item, list):
                # Nested list — same structure as classic
                for line in item:
                    if line is None:
                        continue
                    bbox, (text, confidence) = line
                    results.append({
                        "text":       text,
                        "confidence": round(float(confidence), 4),
                        "bbox":       bbox.tolist() if hasattr(bbox, "tolist") else bbox,
                    })

        return results

    # ── 2.x classic API ──────────────────────────────────────────────────────
    def _extract_classic(self, image_path: str) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        raw = self._ocr.ocr(image_path, cls=True)
        if not raw:
            return results

        for page in raw:
            if page is None:
                continue
            for line in page:
                bbox, (text, confidence) = line
                results.append({
                    "text":       text,
                    "confidence": round(float(confidence), 4),
                    "bbox":       bbox.tolist() if hasattr(bbox, "tolist") else bbox,
                })

        return results
