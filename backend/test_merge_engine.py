import os
import tempfile
from pathlib import Path

tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = f"sqlite:///{Path(tmp.name) / 'merge_test.db'}"
os.environ["VAIDH_SECRET"] = "vaidh-merge-test-secret"

from fastapi.testclient import TestClient
from app.main import app

def login(client, email, password):
    r = client.post("/auth/login", json={
        "email": email, "password": password
    })
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}

with TestClient(app) as client:
    maya = login(client, "maya@vaidh.demo", "maya123")
    arjun = login(client, "arjun@vaidh.demo", "arjun123")

    cases = client.get("/cases", headers=maya).json()
    case_id = next(c["id"] for c in cases if "Sahyadri" in c["name"])

    r = client.post(f"/cases/{case_id}/drafts", headers=maya, json={
        "title": "Merge Engine Test",
        "content": "Original draft text."
    })
    assert r.status_code == 200, r.text
    draft_id = r.json()["id"]
    print("PASS: Main draft created")

    r = client.post(f"/drafts/{draft_id}/branches", headers=arjun, json={
        "name": "Approved revision"
    })
    assert r.status_code == 200, r.text
    branch_id = r.json()["id"]

    r = client.put(f"/branches/{branch_id}", headers=arjun, json={
        "content": "Approved revised wording.",
        "expected_version": 1
    })
    assert r.status_code == 200, r.text
    print("PASS: Branch revision saved")

    r = client.post(f"/branches/{branch_id}/approve", headers=maya)
    assert r.status_code == 200, r.text

    preview = client.get(
        f"/branches/{branch_id}/merge-preview", headers=maya
    )
    assert preview.status_code == 200, preview.text
    assert preview.json()["can_merge"] is True
    print("PASS: Approved branch merge preview")

    denied = client.post(
        f"/branches/{branch_id}/merge",
        headers=arjun,
        json={"expected_draft_version": 1, "expected_branch_version": 2}
    )
    assert denied.status_code == 403, denied.text
    print("PASS: Non-partner merge blocked")

    merged = client.post(
        f"/branches/{branch_id}/merge",
        headers=maya,
        json={"expected_draft_version": 1, "expected_branch_version": 2}
    )
    assert merged.status_code == 200, merged.text
    assert merged.json()["status"] == "merged"
    assert merged.json()["draft_version"] == 2
    print("PASS: Partner merge succeeds")

    draft = client.get(f"/drafts/{draft_id}", headers=maya).json()
    assert draft["content"] == "Approved revised wording."
    assert draft["version"] == 2
    print("PASS: Merged content saved to main draft")

    retry = client.post(
        f"/branches/{branch_id}/merge",
        headers=maya,
        json={"expected_draft_version": 1, "expected_branch_version": 2}
    )
    assert retry.status_code == 200, retry.text
    assert retry.json()["status"] == "already_merged"
    assert retry.json()["draft_version"] == 2
    print("PASS: Duplicate merge retry is idempotent")

    r = client.post(f"/drafts/{draft_id}/branches", headers=arjun, json={
        "name": "Branch with stale base"
    })
    assert r.status_code == 200, r.text
    stale_branch_id = r.json()["id"]

    r = client.put(f"/drafts/{draft_id}", headers=arjun, json={
        "content": "Main draft independently updated.",
        "expected_version": 2
    })
    assert r.status_code == 200, r.text

    r = client.post(
        f"/branches/{stale_branch_id}/approve", headers=maya
    )
    assert r.status_code == 200, r.text

    preview = client.get(
        f"/branches/{stale_branch_id}/merge-preview", headers=maya
    )
    assert preview.status_code == 200, preview.text
    assert preview.json()["has_conflict"] is True
    assert preview.json()["can_merge"] is False
    print("PASS: Stale parent draft detected in preview")

    conflict = client.post(
        f"/branches/{stale_branch_id}/merge",
        headers=maya,
        json={"expected_draft_version": 3, "expected_branch_version": 1}
    )
    assert conflict.status_code == 409, conflict.text
    print("PASS: Stale parent draft merge rejected")

print("\nALL MERGE ENGINE CHECKS PASSED")
tmp.cleanup()
