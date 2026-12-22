"""Repeatable sample-data importer. Use --reset to back up and rebuild the local DB."""
import argparse
import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from app.main import (
    Activity, Base, Case, CaseAccess, Document, Firm, Membership, SourceDocument,
    User, STORAGE, SessionLocal, engine, cipher, seed_database,
)

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "sample_data"


def reset_database():
    if engine.dialect.name == "sqlite":
        db_path = Path(engine.url.database).resolve()
        if db_path.exists():
            backup = db_path.with_suffix(db_path.suffix + ".pre-seed-backup")
            shutil.copy2(db_path, backup)
            print(f"Database backup: {backup}")
    with engine.begin() as connection:
        for table in reversed(Base.metadata.sorted_tables):
            connection.execute(table.delete())
    for path in STORAGE.glob("*.enc"):
        path.unlink()


def import_sources(db):
    manifest = json.loads((SAMPLE / "source_manifest.json").read_text())
    case_map = {
        "A-ACQ-001": "Sahyadri",
        "A-RESTRICTED-002": "Aravali",
        "B-MATTER-001": "Malabar",
    }
    user_map = {user.name: user for user in db.query(User).all()}
    imported = 0
    for source in manifest["logical_source_revisions"]:
        case_hint = case_map[source["matter_id"]]
        case = db.query(Case).filter(Case.name.contains(case_hint)).first()
        if not case:
            raise RuntimeError(f"No local case maps to {source['matter_id']}")
        uploader = user_map["Leena Shah"] if case_hint == "Malabar" else user_map["Maya Sen"]
        for item in source["files"]:
            file_path = SAMPLE / item["path"]
            content = file_path.read_bytes()
            digest = hashlib.sha256(content).hexdigest()
            if digest != item["sha256"]:
                raise ValueError(f"SHA-256 mismatch for {file_path.name}: {digest}")
            existing = (
                db.query(SourceDocument)
                .filter_by(source_id=source["source_id"], source_revision=source["source_revision"])
                .first()
            )
            if existing:
                if existing.sha256 != digest or existing.matter_id != source["matter_id"]:
                    raise ValueError(f"Existing source revision changed: {source['source_id']} r{source['source_revision']}")
                imported += 1
                continue
            stored_name = hashlib.sha256(
                f"{source['source_id']}:{source['source_revision']}:{digest}".encode()
            ).hexdigest() + ".enc"
            stored_path = STORAGE / stored_name
            if stored_path.exists() and cipher.decrypt(stored_path.read_bytes()) != content:
                raise ValueError(f"Encrypted storage collision for {file_path.name}")
            stored_path.write_bytes(cipher.encrypt(content))
            document = Document(
                case_id=case.id, filename=file_path.name, stored_name=stored_name,
                uploaded_by=uploader.id, version=source["source_revision"],
            )
            db.add(document)
            db.flush()
            db.add(SourceDocument(
                document_id=document.id,
                source_id=source["source_id"],
                source_revision=source["source_revision"],
                sha256=digest,
                matter_id=source["matter_id"],
                replaces_source_revision=source.get("replaces_source_revision"),
                original_filename=file_path.name,
                uploaded_by=uploader.id,
                imported_at=datetime.now(timezone.utc),
            ))
            imported += 1
    db.commit()
    return imported


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reset", action="store_true", help="back up and reset the configured database before seeding")
    args = parser.parse_args()
    if args.reset:
        reset_database()
    db = SessionLocal()
    try:
        seed_database(db)
        count = import_sources(db)
        print(f"Verified and imported {count} source revisions (repeatable; no duplicate rows).")
    finally:
        db.close()


if __name__ == "__main__":
    main()
