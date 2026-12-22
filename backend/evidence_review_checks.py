import os
import tempfile
from pathlib import Path

tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = f"sqlite:///{Path(tmp.name) / 'evidence.db'}"
os.environ["VAIDH_SECRET"] = "vaidh-evidence-test-secret"

from fastapi.testclient import TestClient
from app.main import app, SessionLocal
import seed

seed.STORAGE = Path(tmp.name) / "storage"
seed.STORAGE.mkdir()


def login(client, email, password):
    response = client.post("/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


with TestClient(app) as client:
    db = SessionLocal()
    try:
        seed.import_sources(db)
    finally:
        db.close()
    maya = login(client, "maya@vaidh.demo", "maya123")
    nisha = login(client, "nisha@vaidh.demo", "nisha123")
    kabir = login(client, "kabir@vaidh.demo", "kabir123")
    cases = client.get("/cases", headers=maya).json()
    sahyadri_id = next(c["id"] for c in cases if "Sahyadri" in c["name"])

    review = client.get(f"/cases/{sahyadri_id}/evidence-review", headers=maya)
    assert review.status_code == 200, review.text
    fields = {item["key"]: item for item in review.json()["fields"]}
    assert fields["effective_date"]["sources"][0]["value"] == "15 June 2027"
    assert fields["effective_date"]["sources"][1]["value"] == "1 July 2027 (proposed)"
    assert fields["liability_cap"]["sources"][0]["value"] == "INR 3,000,000"
    assert fields["liability_cap"]["sources"][1]["value"] == "INR 5,000,000 (proposed)"
    assert "unknown" in fields["notice_period"]["sources"][1]["value"].lower()
    versions = [s for s in fields["effective_date"]["sources"] if s["source_id"] == "SRC-AGREEMENT"]
    assert [s["source_revision"] for s in versions] == [1, 2]
    assert versions[0]["document_id"] != versions[1]["document_id"]

    correction = client.post(f"/cases/{sahyadri_id}/evidence-corrections", headers=nisha, json={
        "field_key": "liability_cap", "value": "INR 4,000,000", "note": "Client amendment request"
    })
    assert correction.status_code == 200, correction.text
    assert correction.json()["label"] == "Lawyer correction"
    assert correction.json()["partner_approval"] is False
    review = client.get(f"/cases/{sahyadri_id}/evidence-review", headers=maya).json()
    corrected = next(item for item in review["fields"] if item["key"] == "liability_cap")
    assert corrected["current_correction"]["value"] == "INR 4,000,000"
    assert corrected["sources"][0]["value"] == "INR 3,000,000"
    denied = client.post(f"/cases/{sahyadri_id}/evidence-corrections", headers=kabir, json={
        "field_key": "notice_period", "value": "0 days"
    })
    assert denied.status_code == 403, denied.text

tmp.cleanup()
