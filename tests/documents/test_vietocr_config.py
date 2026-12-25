import sys
from types import ModuleType

import pytest


def test_default_config_is_read_from_the_bundle_not_downloaded(monkeypatch):
    pytest.importorskip("docling")
    from document_processing.docling_adapter.scanned import vietocr
    import yaml

    class Cfg(dict):
        load_config_from_file = staticmethod(lambda path: Cfg(yaml.safe_load(open(path, encoding="utf-8"))))
        load_config_from_name = staticmethod(lambda name: pytest.fail("downloads from vocr.vn"))

    module = ModuleType("vietocr.tool.config")
    module.Cfg = Cfg
    monkeypatch.setitem(sys.modules, "vietocr", ModuleType("vietocr"))
    monkeypatch.setitem(sys.modules, "vietocr.tool", ModuleType("vietocr.tool"))
    monkeypatch.setitem(sys.modules, "vietocr.tool.config", module)
    config = vietocr._load_config("vgg_seq2seq")
    assert config["seq_modeling"] == "seq2seq" and config["vocab"]
