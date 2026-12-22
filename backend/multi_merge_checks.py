import os
import tempfile
from pathlib import Path

tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = f"sqlite:///{Path(tmp.name) / 'multi-merge.db'}"
os.environ["VAIDH_SECRET"] = "vaidh-multi-merge-test-secret"

from fastapi.testclient import TestClient
from app.main import app

with TestClient(app) as client:
    def login(email, password):
        response = client.post("/auth/login", json={"email": email, "password": password})
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    maya = login("maya@vaidh.demo", "maya123")
    arjun = login("arjun@vaidh.demo", "arjun123")
    nisha = login("nisha@vaidh.demo", "nisha123")
    case_id = next(c["id"] for c in client.get("/cases", headers=maya).json() if "Sahyadri" in c["name"])
    base = "Effective date: 15 June 2027\nLiability cap: INR 3,000,000\nNotice: not agreed\n"

    draft = client.post(f"/cases/{case_id}/drafts", headers=maya, json={"title": "Independent merge", "content": base}).json()
    left = client.post(f"/drafts/{draft['id']}/branches", headers=arjun, json={"name": "Date change"}).json()
    right = client.post(f"/drafts/{draft['id']}/branches", headers=nisha, json={"name": "Notice change"}).json()
    assert client.put(f"/branches/{left['id']}", headers=arjun, json={
        "content": base.replace("15 June 2027", "1 July 2027"), "expected_version": 1
    }).status_code == 200
    assert client.put(f"/branches/{right['id']}", headers=nisha, json={
        "content": base.replace("not agreed", "30 days"), "expected_version": 1
    }).status_code == 200
    preview = client.post(f"/cases/{case_id}/multi-merges", headers=arjun, json={
        "left_branch_id": left["id"], "right_branch_id": right["id"]
    })
    assert preview.status_code == 200, preview.text
    merge = preview.json()
    assert not merge["conflicts"]
    assert "1 July 2027" in merge["combined_content"] and "30 days" in merge["combined_content"]
    denied = client.post(f"/multi-merges/{merge['id']}/approve", headers=arjun)
    assert denied.status_code == 403
    approved = client.post(f"/multi-merges/{merge['id']}/approve", headers=maya)
    assert approved.status_code == 200
    merged = client.post(f"/multi-merges/{merge['id']}/merge", headers=maya)
    assert merged.status_code == 200 and merged.json()["status"] == "merged"
    assert client.post(f"/multi-merges/{merge['id']}/merge", headers=maya).json()["status"] == "already_merged"

    conflict_draft = client.post(f"/cases/{case_id}/drafts", headers=maya, json={"title": "Conflict merge", "content": base}).json()
    a = client.post(f"/drafts/{conflict_draft['id']}/branches", headers=arjun, json={"name": "Arjun cap"}).json()
    b = client.post(f"/drafts/{conflict_draft['id']}/branches", headers=nisha, json={"name": "Nisha cap"}).json()
    assert client.put(f"/branches/{a['id']}", headers=arjun, json={"content": base.replace("3,000,000", "4,000,000"), "expected_version": 1}).status_code == 200
    assert client.put(f"/branches/{b['id']}", headers=nisha, json={"content": base.replace("3,000,000", "5,000,000"), "expected_version": 1}).status_code == 200
    conflicted = client.post(f"/cases/{case_id}/multi-merges", headers=maya, json={"left_branch_id": a["id"], "right_branch_id": b["id"]}).json()
    assert conflicted["status"] == "needs_resolution" and len(conflicted["conflicts"]) == 1
    assert "<<<<<<<" in conflicted["combined_content"]
    resolved_text = "Effective date: 15 June 2027\nLiability cap: INR 4,500,000 (partner resolution)\nNotice: not agreed\n"
    resolved = client.put(f"/multi-merges/{conflicted['id']}/resolve", headers=arjun, json={
        "expected_revision": conflicted["revision"], "combined_content": resolved_text
    })
    assert resolved.status_code == 200 and resolved.json()["status"] == "ready_for_approval"
    assert client.post(f"/multi-merges/{conflicted['id']}/approve", headers=maya).status_code == 200
    edited_after_approval = client.put(f"/multi-merges/{conflicted['id']}/resolve", headers=arjun, json={
        "expected_revision": resolved.json()["revision"],
        "combined_content": resolved_text + "Partner review note retained.\n",
    })
    assert edited_after_approval.status_code == 200
    assert client.post(f"/multi-merges/{conflicted['id']}/merge", headers=maya).status_code == 409
    assert client.put(f"/branches/{b['id']}", headers=nisha, json={"content": base.replace("3,000,000", "6,000,000"), "expected_version": 2}).status_code == 200
    assert client.post(f"/multi-merges/{conflicted['id']}/merge", headers=maya).status_code == 409

tmp.cleanup()
