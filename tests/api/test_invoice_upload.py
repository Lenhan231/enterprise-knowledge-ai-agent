from fastapi.testclient import TestClient

from app import main
from core.database import invoice_repository


def test_vietnamese_invoice_name_is_stored_under_an_ascii_path(monkeypatch):
    stored, records = [], []

    class Repository:
        def create_upload(self, invoice):
            records.append(invoice)

        def close(self):
            pass

    class Bucket:
        def upload(self, path, content, options):
            stored.append(path)

    client_storage = type("S", (), {"storage": type("T", (), {"from_": lambda self, name: Bucket()})()})()
    monkeypatch.setattr(invoice_repository, "InvoiceRepository", Repository)
    monkeypatch.setattr(main, "_storage_client", lambda: (client_storage, "docs"))
    monkeypatch.setattr(main, "_require_same_origin", lambda request: None)
    monkeypatch.setattr(main, "_process_invoice_upload", lambda *args: None)
    route = next(r for r in main.app.routes if getattr(r, "path", "") == "/api/invoices/upload")
    dependency = route.dependant.dependencies[0].call
    main.app.dependency_overrides[dependency] = lambda: {"sub": "admin", "role": "admin"}
    try:
        response = TestClient(main.app).post(
            "/api/invoices/upload",
            files={"file": ("Hóa đơn tháng 12.pdf", b"%PDF-1.7", "application/pdf")},
        )
    finally:
        main.app.dependency_overrides.pop(dependency)
    assert response.status_code == 200
    invoice_id = response.json()["invoice_id"]
    assert stored == [f"invoices/{invoice_id}/Hoa_don_thang_12.pdf"]
    assert records[0]["storage_path"] == stored[0]
    assert records[0]["source_filename"] == "Hóa đơn tháng 12.pdf"  # the page still shows the real name
