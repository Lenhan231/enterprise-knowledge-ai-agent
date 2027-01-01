"""Reuse loaded Docling pipelines across documents with the same options."""

from collections import OrderedDict
from functools import wraps
from threading import Lock

_converters = OrderedDict()
_lock = Lock()


def _check_between_tables():
    """A page full of dense tables takes minutes: let a stopped or too slow upload leave after the current table."""
    from docling_ibm_models.tableformer.data_management.tf_predictor import TFPredictor

    from document_processing.cancellation import check

    predict = TFPredictor.multi_table_predict
    if hasattr(predict, "__wrapped__"):
        return

    @wraps(predict)
    def checked(*args, **kwargs):
        check()
        return predict(*args, **kwargs)

    TFPredictor.multi_table_predict = checked


def get_converter(options):
    from docling.datamodel.base_models import InputFormat
    from docling.document_converter import DocumentConverter, ImageFormatOption, PdfFormatOption

    # PdfPipelineOptions serialization can omit fields defined only on a custom
    # OCR options subclass. Include its own serialization so those settings
    # (such as VietOCR recognition batch size) cannot reuse a stale pipeline.
    key = (
        type(options.ocr_options),
        options.model_dump_json(),
        options.ocr_options.model_dump_json(),
        options.layout_options.model_dump_json(),
    )
    with _lock:
        if key not in _converters:
            _check_between_tables()
            _converters[key] = DocumentConverter(format_options={
                InputFormat.PDF: PdfFormatOption(pipeline_options=options),
                InputFormat.IMAGE: ImageFormatOption(pipeline_options=options),
            })
            # Bound retained model sets when callers supply custom parser options.
            if len(_converters) > 4:
                _converters.popitem(last=False)
        _converters.move_to_end(key)
        return _converters[key]
