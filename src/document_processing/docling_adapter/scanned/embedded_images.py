"""OCR embedded document images through the scanned-page pipeline."""

from __future__ import annotations

import hashlib
import logging
import tempfile
import time
import zipfile
from io import BytesIO
from typing import Any

from PIL import Image

_log = logging.getLogger(__name__)

# The caller gives up on the whole file after 600 s, and 8 pictures were measured at 180-270 s on the server CPU.
# shortcut: later pictures stay unread, upgrade to one job step per picture batch if their text is needed.
PICTURE_OCR_SECONDS = 200


def _pixels_key(image: Any) -> bytes:
    return hashlib.sha256(f"{image.size}".encode() + image.tobytes()).digest()


def _picture_names(source_bytes: bytes) -> dict[bytes, str]:
    """Where each picture is inside the Office file, found by its pixels: Docling does not keep the name."""
    names = {}
    with zipfile.ZipFile(BytesIO(source_bytes)) as archive:
        for name in archive.namelist():
            if "/media/" not in name:
                continue
            try:
                with Image.open(BytesIO(archive.read(name))) as image:
                    names.setdefault(_pixels_key(image.convert("RGB")), name)
            except (OSError, Image.DecompressionBombError):
                continue  # a video, or a format Docling cannot show either
    return names


def process_embedded_images(
    *,
    result: Any,
    source_format: str,
    formats_to_scan: set[str],
    picture_item_type: type,
    pipeline_options: Any,
    input_format: Any,
    pdf_format_option: Any,
    document_converter: Any,
    processor_config: dict[str, Any],
    table_item_type: type,
    ocr_enabled: bool,
    docling_version: str | None,
    source_bytes: bytes | None = None,
) -> dict[int, dict[str, Any]]:
    """Extract selected document pictures and send only those through OCR."""
    if not ocr_enabled or source_format not in formats_to_scan:
        return {}

    from ..result_mapper import map_result

    picture_items: list[tuple[Any, int, bytes]] = []
    unique_images: dict[bytes, Any] = {}
    image_index = 0
    for item, _level in result.document.iterate_items():
        if not isinstance(item, picture_item_type):
            continue
        image = item.get_image(result.document)
        if image is None:
            continue
        normalized_image = image.convert("RGB")
        image_key = _pixels_key(normalized_image)
        if image_key in unique_images:
            normalized_image.close()
        else:
            unique_images[image_key] = normalized_image
        picture_items.append((item, image_index, image_key))
        image_index += 1

    image_outputs: dict[bytes, dict[str, Any]] = {}
    if processor_config.get("vision_captioning") and source_bytes:
        # The caller puts these into words: leave an empty element that says which picture stands here.
        for image_key, name in _picture_names(source_bytes).items():
            if image_key in unique_images:
                image = unique_images.pop(image_key)
                image_outputs[image_key] = {"image_size": list(image.size), "output": {"tables": [], "elements": [
                    {"element_type": "figure", "text": "", "metadata": {"element_type": "figure", "picture": name}}]}}
                image.close()

    unique_items = list(unique_images.items())
    image_options = pipeline_options.model_copy(update={
        "do_ocr": True,
        "generate_page_images": False,
    })
    converter = document_converter(
        format_options={
            input_format.PDF: pdf_format_option(pipeline_options=image_options),
        }
    )
    deadline = time.monotonic() + PICTURE_OCR_SECONDS
    for batch_start in range(0, len(unique_items), 8):
        if time.monotonic() >= deadline:
            _log.warning(
                "Picture OCR time is up in %s: %s of %s pictures were not read",
                source_format, len(unique_items) - batch_start, len(unique_items),
            )
            for _image_key, image in unique_items[batch_start:]:
                image.close()
            break
        batch = unique_items[batch_start:batch_start + 8]
        try:
            images = [entry[1] for entry in batch]
            with tempfile.NamedTemporaryFile(suffix=".pdf") as temporary:
                images[0].save(
                    temporary,
                    format="PDF",
                    save_all=True,
                    append_images=images[1:],
                    resolution=72,
                )
                temporary.flush()
                image_result = converter.convert(temporary.name)
            if "FAILURE" in str(image_result.status).upper():
                raise RuntimeError(str(image_result.status))
            image_output = map_result(
                image_result,
                processor_config,
                table_item_type,
                True,
                docling_version,
                "pdf",
            )
            for page_index, (image_key, _image) in enumerate(batch, 1):
                image_outputs[image_key] = {
                    "image_size": list(_image.size),
                    "output": {
                        "elements": [
                            element for element in image_output["elements"]
                            if (element.get("metadata") or {}).get("page_number") == page_index
                        ],
                        "tables": [
                            table for table in image_output["tables"]
                            if table.get("page_number", (table.get("metadata") or {}).get("page_number")) == page_index
                        ],
                    },
                }
        except Exception as error:
            _log.warning(
                "Could not OCR embedded images %s-%s in %s: %s",
                batch_start,
                batch_start + len(batch) - 1,
                source_format,
                error,
            )
        finally:
            for _image_key, image in batch:
                image.close()

    return {
        id(item): {"image_index": image_index, **image_outputs[image_key]}
        for item, image_index, image_key in picture_items
        if image_key in image_outputs
    }
