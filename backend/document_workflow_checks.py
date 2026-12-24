import os
import tempfile
from io import BytesIO
from pathlib import Path

tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = f"sqlite:///{Path(tmp.name) / 'documents.db'}"
os.environ["VAIDH_SECRET"] = "vaidh-documents-test-secret"

from docx import Document as WordDocument
from fastapi.testclient import TestClient
import app.main as main
from app.main import app
import seed

seed.STORAGE = Path(tmp.name) / "storage"
main.STORAGE = seed.STORAGE
seed.STORAGE.mkdir()

with TestClient(app) as client:
    def login(email, password):
        response = client.post("/auth/login", json={"email": email, "password": password})
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    maya = login("maya@vaidh.demo", "maya123")
    arjun = login("arjun@vaidh.demo", "arjun123")
    nisha = login("nisha@vaidh.demo", "nisha123")
    kabir = login("kabir@vaidh.demo", "kabir123")
    leena = login("leena@vaidh.demo", "leena123")
    db = seed.SessionLocal()
    try:
        seed.import_sources(db)
    finally:
        db.close()
    cases = client.get("/cases", headers=maya).json()
    sahyadri = next(c["id"] for c in cases if "Sahyadri" in c["name"])
    aravali = next(c["id"] for c in client.get("/cases", headers=maya).json() if "Aravali" in c["name"])
    malabar = next(c["id"] for c in client.get("/cases", headers=leena).json() if "Malabar" in c["name"])
    docs = client.get(f"/cases/{sahyadri}/documents", headers=maya).json()
    aravali_doc = client.get(f"/cases/{aravali}/documents", headers=maya).json()[0]
    malabar_doc = client.get(f"/cases/{malabar}/documents", headers=leena).json()[0]

    # Direct ID, preview, download, and case-scoped search use the same server access check.
    assert client.get(f"/documents/{aravali_doc['id']}/preview", headers=maya).status_code == 200
    assert client.get(f"/documents/{malabar_doc['id']}/preview", headers=leena).status_code == 200
    for user in (maya, arjun, nisha, kabir):
        assert client.get(f"/documents/{malabar_doc['id']}/preview", headers=user).status_code == 403
        assert client.get(f"/documents/{malabar_doc['id']}/download", headers=user).status_code == 403
    assert client.get(f"/documents/{aravali_doc['id']}/preview", headers=nisha).status_code == 403
    assert client.get(f"/documents/{aravali_doc['id']}/download", headers=nisha).status_code == 403
    assert client.get(f"/cases/{aravali}/search?q=Vindhya", headers=nisha).status_code == 403
    assert client.get(f"/documents/{docs[0]['id']}/preview", headers=leena).status_code == 403
    assert client.get(f"/documents/{docs[0]['id']}/download", headers=leena).status_code == 403
    assert client.get(f"/cases/{sahyadri}/search?q=Kaveri", headers=leena).status_code == 403
    assert client.get(f"/cases/{sahyadri}/search?q=Vindhya", headers=maya).json() == []
    assert client.get(f"/cases/{malabar}/search?q=Konkan", headers=leena).json()
    assert client.get(f"/cases/{sahyadri}/search?q=Vindhya", headers=leena).status_code == 403

    agreement = next(doc for doc in docs if doc["filename"] == "01_acquisition_agreement_v1.docx")
    note = next(doc for doc in docs if doc["filename"] == "03_bilingual_client_note.docx")
    preview = client.get(f"/documents/{note['id']}/preview", headers=maya).json()
    assert "हिन्दी" in preview["text"] and "सूचना की अवधि अभी तय नहीं हुई है" in preview["text"]
    edited = "Preserve the confidentiality clause. The partner must approve the final document. Submit the revised draft by 30 June 2027 at 17:00 Asia/Kolkata. The notice period is still undecided."
    exported = client.post(f"/documents/{note['id']}/docx-export", headers=arjun, json={
        "edits": [{"paragraph_index": 4, "text": edited}]
    })
    assert exported.status_code == 200, exported.text
    reopened = WordDocument(BytesIO(exported.content))
    assert reopened.paragraphs[1].style.name == "Title"
    assert reopened.paragraphs[3].style.name == "Heading 2"
    assert reopened.paragraphs[4].text == edited
    assert "गोपनीयता की धारा बनाए रखें" in reopened.paragraphs[6].text
    assert reopened.paragraphs[10].runs[0].bold is True
    assert reopened.paragraphs[10].runs[1].italic is True
    assert reopened.paragraphs[11].style.name == "List Bullet"
    assert reopened.paragraphs[13].style.name == "List Number"
    assert client.post(f"/documents/{note['id']}/docx-export", headers=kabir, json={"edits": []}).status_code == 403

    root = client.post(f"/cases/{sahyadri}/folders", headers=maya, json={"name": "Review"}).json()
    nested = client.post(f"/cases/{sahyadri}/folders", headers=maya, json={"name": "Sources", "parent_id": root["id"]}).json()
    moved = client.patch(f"/documents/{agreement['id']}/location", headers=maya, json={
        "folder_id": nested["id"], "filename": "Acquisition v1.docx"
    })
    assert moved.status_code == 200 and moved.json()["folder_path"] == "Review/Sources"
    assert client.get(f"/cases/{sahyadri}/search?q=3,000,000", headers=maya).json()[0]["folder_path"] == "Review/Sources"
    assert client.patch(f"/folders/{root['id']}", headers=maya, json={"parent_id": nested["id"]}).status_code == 409
    assert client.patch(f"/documents/{malabar_doc['id']}/location", headers=maya, json={"filename": "stolen.docx"}).status_code == 403

tmp.cleanup()
