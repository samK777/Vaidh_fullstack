import os
import tempfile
import time
from pathlib import Path

tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = f"sqlite:///{Path(tmp.name) / 'latency.db'}"
os.environ["VAIDH_SECRET"] = "vaidh-latency-test-secret"

from fastapi.testclient import TestClient
from app.main import app

POLL_SECONDS = 2.5

with TestClient(app) as client:
    def login(email, password):
        response = client.post("/auth/login", json={"email": email, "password": password})
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    maya = login("maya@vaidh.demo", "maya123")
    arjun = login("arjun@vaidh.demo", "arjun123")
    nisha = login("nisha@vaidh.demo", "nisha123")
    case_id = next(c["id"] for c in client.get("/cases", headers=maya).json() if "Sahyadri" in c["name"])
    draft = client.post(f"/cases/{case_id}/drafts", headers=maya, json={"title": "Sync timing", "content": "Before edit"}).json()
    branch = client.post(f"/drafts/{draft['id']}/branches", headers=maya, json={"name": "Shared branch"}).json()
    initial = client.get(f"/branches/{branch['id']}", headers=nisha).json()
    next_poll = time.perf_counter() + POLL_SECONDS
    started = time.perf_counter()
    saved = client.put(f"/branches/{branch['id']}", headers=arjun, json={
        "content": "Visible after polling", "expected_version": initial["version"],
        "save_id": "latency-save-1", "change_note": "Measured edit"
    })
    assert saved.status_code == 200, saved.text
    while True:
        time.sleep(max(0, next_poll - time.perf_counter()))
        visible = client.get(f"/branches/{branch['id']}", headers=nisha).json()
        if visible["version"] == saved.json()["version"]:
            break
        next_poll += POLL_SECONDS
    latency_ms = round((time.perf_counter() - started) * 1000)
    assert visible["content"] == "Visible after polling"
    print(f"EDIT_TO_VISIBLE_MS={latency_ms}")

tmp.cleanup()
