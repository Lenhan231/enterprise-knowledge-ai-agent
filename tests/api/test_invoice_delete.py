from fastapi.testclient import TestClient

from app import main
from core.database import invoice_repository


def test_delete_invoice_removes_record_and_file(monkeypatch):
    calls = []

    class Repository:
        def get_invoice(self, invoice_id, include_evidence=True):
            return {"processing_status": "approved", "storage_path": "invoices/INV-1/a.pdf"}

        def delete(self, invoice_id):
            calls.append(("row", invoice_id))

        def close(self):
            pass

    class Bucket:
        def remove(self, paths):
            calls.append(("file", paths))

    client_storage = type("S", (), {"storage": type("T", (), {"from_": lambda self, name: Bucket()})()})()
    monkeypatch.setattr(invoice_repository, "InvoiceRepository", Repository)
    monkeypatch.setattr(main, "_storage_client", lambda: (client_storage, "docs"))
    monkeypatch.setattr(main, "_require_same_origin", lambda request: None)
    route = next(r for r in main.app.routes if getattr(r, "path", "") == "/api/invoices/{invoice_id}" and "DELETE" in r.methods)
    dependency = route.dependant.dependencies[0].call
    main.app.dependency_overrides[dependency] = lambda: {"sub": "admin", "role": "admin"}
    try:
        response = TestClient(main.app).delete("/api/invoices/INV-1")
    finally:
        main.app.dependency_overrides.pop(dependency)
    assert response.status_code == 200
    assert calls == [("row", "INV-1"), ("file", ["invoices/INV-1/a.pdf"])]
