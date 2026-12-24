import os
import sqlite3
import subprocess
import sys


def test_seed_import_is_repeatable_and_preserves_source_revisions(tmp_path):
    database = tmp_path / "seed-test.db"
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite:///{database}"
    env["VAIDH_SECRET"] = "isolated-seed-test-secret"
    env["VAIDH_STORAGE_DIR"] = str(tmp_path / "storage")
    for _ in range(2):
        result = subprocess.run(
            [sys.executable, "seed.py"], cwd=os.path.dirname(__file__),
            env=env, capture_output=True, text=True,
        )
        assert result.returncode == 0, result.stdout + result.stderr
    reset = subprocess.run(
        [sys.executable, "seed.py", "--reset"], cwd=os.path.dirname(__file__),
        env=env, capture_output=True, text=True,
    )
    assert reset.returncode == 0, reset.stdout + reset.stderr
    assert (tmp_path / "seed-test.db.pre-seed-backup").exists()
    with sqlite3.connect(database) as connection:
        assert connection.execute("select count(*) from source_documents").fetchone()[0] == 9
        revisions = connection.execute(
            "select source_id, source_revision, replaces_source_revision "
            "from source_documents where source_id = 'SRC-AGREEMENT' order by source_revision"
        ).fetchall()
        assert revisions == [("SRC-AGREEMENT", 1, None), ("SRC-AGREEMENT", 2, 1)]
        assert connection.execute("select count(*) from documents").fetchone()[0] == 9
