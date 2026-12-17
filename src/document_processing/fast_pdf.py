"""Extract page text for the upload-to-chunks path."""

from functools import lru_cache
import logging
import os
import subprocess

import fitz


FAST_PDF_ENGINE = "fast_pdf"
logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _reader():
    from rapidocr import LangRec, ModelType, OCRVersion, RapidOCR

    return RapidOCR(params={
        "Det.limit_type": "max",
        "Det.limit_side_len": 1600,
        "EngineConfig.onnxruntime.intra_op_num_threads": 2,
        "Rec.lang_type": LangRec.LATIN,
        "Rec.ocr_version": OCRVersion.PPOCRV5,
        "Rec.model_type": ModelType.MOBILE,
        "Rec.model_path": os.getenv("FAST_PDF_OCR_MODEL_PATH"),
    })


def _rapidocr_page(page):
    import cv2
    import numpy as np

    scale = min(2, 2000 / max(page.rect.width, page.rect.height))
    pixels = page.get_pixmap(matrix=fitz.Matrix(scale, scale), colorspace=fitz.csRGB, alpha=False)
    image = np.frombuffer(pixels.samples_mv, dtype=np.uint8).reshape(pixels.height, pixels.width, 3)
    result = _reader()(cv2.cvtColor(image, cv2.COLOR_RGB2BGR), use_cls=True)
    return "\n".join(result.txts or ())


def _tesseract_page(page, language):
    scale = min(150 / 72, 2200 / max(page.rect.width, page.rect.height))
    pixels = page.get_pixmap(matrix=fitz.Matrix(scale, scale), colorspace=fitz.csGRAY, alpha=False)
    dpi = max(1, round(scale * 72))
    pixels.set_dpi(dpi, dpi)
    result = subprocess.run(
        ["tesseract", "stdin", "stdout", "-l", language, "--psm", "3"],
        input=pixels.tobytes("png"),
        capture_output=True,
        check=True,
        timeout=25,
        env={**os.environ, "OMP_THREAD_LIMIT": "1"},
    )
    return result.stdout.decode("utf-8").strip()


def parse_fast_pdf(content, metadata, language):
    """Read embedded text or OCR the page when a scan dominates it."""
    elements, page_sizes = [], {}
    with fitz.open(stream=content, filetype="pdf") as document:
        if document.needs_pass:
            raise ValueError("Password-protected PDFs cannot be processed")
        for page_number, page in enumerate(document, 1):
            page_sizes[str(page_number)] = {"width": page.rect.width, "height": page.rect.height}
            native = page.get_text(sort=True).strip()
            scanned = not native or any(
                fitz.Rect(image["bbox"]).get_area() >= 0.5 * page.rect.get_area()
                for image in page.get_image_info()
            )
            if scanned:
                try:
                    text = _tesseract_page(page, language)
                except (OSError, subprocess.SubprocessError) as error:
                    logger.warning("Tesseract failed on PDF page %s: %s", page_number, type(error).__name__)
                    text = ""
                method = "tesseract"
                if not text:
                    text = _rapidocr_page(page).strip()
                    method = "rapidocr.latin"
                if not text and native:
                    text, method = native, "pymupdf"
            else:
                text, method = native, "pymupdf"
            if text:
                elements.append({
                    "text": text,
                    "element_type": "text",
                    "page_number": page_number,
                    "metadata": {
                        **metadata,
                        "page_number": page_number,
                        "page_count": document.page_count,
                        "element_type": "text",
                        "text_extraction_method": method,
                    },
                })
    return {
        "elements": elements,
        "tables": [],
        "page_sizes": page_sizes,
        "metadata": {**metadata, "pipeline_id": FAST_PDF_ENGINE, "page_count": len(page_sizes)},
    }
