import os
import uuid
import hashlib
import hmac
import secrets
import base64
import difflib
import json
from io import BytesIO
from datetime import datetime, timezone, timedelta
from pathlib import Path

from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import (
    create_engine, Column, Integer, String, DateTime, ForeignKey, Text,
    UniqueConstraint, update,
)
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from cryptography.fernet import Fernet

ROOT = Path(__file__).resolve().parent.parent
STORAGE = Path(os.getenv("VAIDH_STORAGE_DIR", str(ROOT / "storage")))
STORAGE.mkdir(exist_ok=True)

DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{ROOT / 'vaidh.db'}")
SECRET = os.getenv("VAIDH_SECRET", "dev-only-change-this-secret")
FERNET_KEY = base64.urlsafe_b64encode(
    hashlib.sha256(SECRET.encode()).digest()
)
cipher = Fernet(FERNET_KEY)

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    email = Column(String, unique=True, nullable=False)
    password_hash = Column(String, nullable=False)
    role = Column(String, nullable=False)


class Firm(Base):
    __tablename__ = "firms"
    id = Column(Integer, primary_key=True)
    name = Column(String, unique=True, nullable=False)


class Membership(Base):
    __tablename__ = "memberships"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    firm_id = Column(Integer, ForeignKey("firms.id"), nullable=False)
    role = Column(String, nullable=False)


class Case(Base):
    __tablename__ = "cases"
    id = Column(Integer, primary_key=True)
    firm_id = Column(Integer, ForeignKey("firms.id"), nullable=False)
    name = Column(String, nullable=False)
    client_name = Column(String, nullable=False)
    description = Column(Text, default="")


class CaseAccess(Base):
    __tablename__ = "case_access"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    case_id = Column(Integer, ForeignKey("cases.id"), nullable=False)
    role = Column(String, nullable=False)


class Document(Base):
    __tablename__ = "documents"
    id = Column(Integer, primary_key=True)
    case_id = Column(Integer, ForeignKey("cases.id"), nullable=False)
    filename = Column(String, nullable=False)
    stored_name = Column(String, nullable=False)
    uploaded_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    version = Column(Integer, default=1)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class DocumentFolder(Base):
    __tablename__ = "document_folders"
    __table_args__ = (UniqueConstraint("case_id", "parent_id", "name", name="uq_folder_name"),)
    id = Column(Integer, primary_key=True)
    case_id = Column(Integer, ForeignKey("cases.id"), nullable=False)
    name = Column(String, nullable=False)
    parent_id = Column(Integer, ForeignKey("document_folders.id"), nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)


class DocumentPlacement(Base):
    __tablename__ = "document_placements"
    document_id = Column(Integer, ForeignKey("documents.id"), primary_key=True)
    folder_id = Column(Integer, ForeignKey("document_folders.id"), nullable=True)
    updated_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)


class SourceDocument(Base):
    __tablename__ = "source_documents"
    __table_args__ = (
        UniqueConstraint("source_id", "source_revision", name="uq_source_revision"),
    )
    id = Column(Integer, primary_key=True)
    document_id = Column(Integer, ForeignKey("documents.id"), unique=True, nullable=False)
    source_id = Column(String, nullable=False)
    source_revision = Column(Integer, nullable=False)
    sha256 = Column(String(64), nullable=False)
    matter_id = Column(String, nullable=False)
    replaces_source_revision = Column(Integer, nullable=True)
    original_filename = Column(String, nullable=False)
    uploaded_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    imported_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)


class EvidenceCorrection(Base):
    __tablename__ = "evidence_corrections"
    id = Column(Integer, primary_key=True)
    case_id = Column(Integer, ForeignKey("cases.id"), nullable=False)
    field_key = Column(String, nullable=False)
    value = Column(String, nullable=False)
    note = Column(Text, default="")
    entered_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)


class AIRewriteAttempt(Base):
    __tablename__ = "ai_rewrite_attempts"
    __table_args__ = (
        UniqueConstraint("request_id", "attempt_number", name="uq_ai_attempt"),
    )
    id = Column(Integer, primary_key=True)
    request_id = Column(String, nullable=False)
    attempt_number = Column(Integer, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    case_id = Column(Integer, ForeignKey("cases.id"), nullable=False)
    branch_id = Column(Integer, ForeignKey("branches.id"), nullable=False)
    selected_text = Column(Text, nullable=False)
    instruction = Column(Text, nullable=False)
    context = Column(Text, default="")
    branch_version = Column(Integer, nullable=False)
    status = Column(String, nullable=False, default="ready")
    suggestion = Column(Text, nullable=False)
    accepted_branch_version = Column(Integer, nullable=True)
    ready_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)


class CaseInvitation(Base):
    __tablename__ = "case_invitations"
    id = Column(Integer, primary_key=True)
    token_hash = Column(String(64), unique=True, nullable=False)
    case_id = Column(Integer, ForeignKey("cases.id"), nullable=False)
    email = Column(String, nullable=False)
    role = Column(String, nullable=False)
    invited_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    expires_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)


class Activity(Base):
    __tablename__ = "activities"
    id = Column(Integer, primary_key=True)
    case_id = Column(Integer, ForeignKey("cases.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    action = Column(String, nullable=False)
    details = Column(Text, default="")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


def password_hash(password):
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200000)
    return base64.b64encode(salt + digest).decode()


def verify_password(password, stored):
    raw = base64.b64decode(stored.encode())
    salt, expected = raw[:16], raw[16:]
    actual = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200000)
    return hmac.compare_digest(actual, expected)


def make_token(user_id):
    expires = int((datetime.now(timezone.utc) + timedelta(hours=12)).timestamp())
    payload = f"{user_id}:{expires}"
    signature = hmac.new(SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return base64.urlsafe_b64encode(f"{payload}:{signature}".encode()).decode()


def read_token(token):
    try:
        decoded = base64.urlsafe_b64decode(token.encode()).decode()
        user_id, expires, signature = decoded.split(":")
        payload = f"{user_id}:{expires}"
        expected = hmac.new(SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected):
            raise ValueError()
        if int(expires) < int(datetime.now(timezone.utc).timestamp()):
            raise ValueError()
        return int(user_id)
    except Exception:
        raise HTTPException(401, "Invalid or expired session")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def current_user(authorization: str = Header(None), db: Session = Depends(get_db)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Authentication required")
    user_id = read_token(authorization[7:])
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(401, "User not found")
    return user


def require_case_access(case_id, user, db, write=False):
    case = db.query(Case).filter(Case.id == case_id).first()
    if not case:
        raise HTTPException(404, "Case not found")

    membership = db.query(Membership).filter_by(
        user_id=user.id, firm_id=case.firm_id
    ).first()
    access = db.query(CaseAccess).filter_by(
        user_id=user.id, case_id=case_id
    ).first()

    if not membership or not access:
        raise HTTPException(403, "You do not have access to this case")

    if write and access.role not in ("editor", "partner"):
        raise HTTPException(403, "Your role cannot modify this case")

    return case, access


def folder_path(db, folder_id):
    names = []
    visited = set()
    while folder_id:
        if folder_id in visited:
            raise HTTPException(409, "Folder hierarchy contains a cycle")
        visited.add(folder_id)
        folder = db.query(DocumentFolder).filter_by(id=folder_id).first()
        if not folder:
            break
        names.append(folder.name)
        folder_id = folder.parent_id
    return "/".join(reversed(names))


def extract_document_text(filename, content):
    suffix = Path(filename).suffix.lower()
    if suffix == ".pdf":
        import pymupdf
        document = pymupdf.open(stream=content, filetype="pdf")
        return "\n\n".join(f"[Page {index + 1}]\n{page.get_text()}" for index, page in enumerate(document))
    if suffix == ".docx":
        from docx import Document as WordDocument
        word = WordDocument(BytesIO(content))
        texts = [paragraph.text for paragraph in word.paragraphs]
        for table in word.tables:
            texts.extend(cell.text for row in table.rows for cell in row.cells)
        return "\n".join(texts)
    if suffix == ".txt":
        return content.decode("utf-8", errors="replace")
    return ""


def seed_database(db):
    if db.query(User).first():
        return

    firms = {
        "mehta": Firm(name="Mehta & Rao Legal"),
        "iyer": Firm(name="Iyer & Menon Associates"),
    }
    db.add_all(firms.values())
    db.flush()

    users = {}
    accounts = [
        ("Maya Sen", "maya@vaidh.demo", "maya123", "partner"),
        ("Arjun Rao", "arjun@vaidh.demo", "arjun123", "lawyer"),
        ("Nisha Verma", "nisha@vaidh.demo", "nisha123", "lawyer"),
        ("Kabir Das", "kabir@vaidh.demo", "kabir123", "reviewer"),
        ("Leena Shah", "leena@vaidh.demo", "leena123", "partner"),
    ]
    for name, email, password, role in accounts:
        user = User(
            name=name, email=email,
            password_hash=password_hash(password), role=role
        )
        db.add(user)
        db.flush()
        users[email] = user

    db.flush()
    for email in ("maya@vaidh.demo", "arjun@vaidh.demo",
                  "nisha@vaidh.demo", "kabir@vaidh.demo"):
        db.add(Membership(
            user_id=users[email].id, firm_id=firms["mehta"].id,
            role=users[email].role
        ))
    db.add(Membership(
        user_id=users["leena@vaidh.demo"].id,
        firm_id=firms["iyer"].id, role="partner"
    ))

    sahyadri = Case(
        firm_id=firms["mehta"].id,
        name="Sahyadri Components Acquisition",
        client_name="Sahyadri Components"
    )
    aravali = Case(
        firm_id=firms["mehta"].id,
        name="Aravali Research Dispute",
        client_name="Aravali Research"
    )
    malabar = Case(
        firm_id=firms["iyer"].id,
        name="Malabar Supplier Dispute",
        client_name="Malabar Trading"
    )
    db.add_all([sahyadri, aravali, malabar])
    db.flush()

    permissions = [
        ("maya@vaidh.demo", sahyadri, "partner"),
        ("maya@vaidh.demo", aravali, "partner"),
        ("arjun@vaidh.demo", sahyadri, "editor"),
        ("arjun@vaidh.demo", aravali, "editor"),
        ("nisha@vaidh.demo", sahyadri, "editor"),
        ("kabir@vaidh.demo", sahyadri, "reviewer"),
        ("leena@vaidh.demo", malabar, "partner"),
    ]
    for email, case, role in permissions:
        db.add(CaseAccess(user_id=users[email].id, case_id=case.id, role=role))

    db.commit()


app = FastAPI(title="Vaidh Workspace API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup():
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()


class LoginRequest(BaseModel):
    email: str
    password: str


class EvidenceCorrectionRequest(BaseModel):
    field_key: str
    value: str
    note: str = ""


class FolderCreate(BaseModel):
    name: str
    parent_id: int | None = None


class FolderUpdate(BaseModel):
    name: str | None = None
    parent_id: int | None = None


class DocumentLocationUpdate(BaseModel):
    folder_id: int | None = None
    filename: str | None = None


class DocxEdit(BaseModel):
    paragraph_index: int
    text: str


class DocxExportRequest(BaseModel):
    edits: list[DocxEdit] = Field(default_factory=list)


class AIRequest(BaseModel):
    selected_text: str
    instruction: str = "Improve clarity and professionalism"
    case_id: int | None = None
    branch_id: int | None = None
    branch_version: int | None = None
    request_id: str | None = None
    attempt_number: int = 1
    context: str = ""
    demo_behavior: str = "normal"


class InvitationCreate(BaseModel):
    email: str
    role: str
    expires_in_hours: int = 24


class InvitationAccept(BaseModel):
    token: str
    name: str
    password: str


@app.get("/")
def health():
    return {"app": "Vaidh", "status": "running", "version": "0.1.0"}


@app.get("/health")
def health_check():
    return {"status": "healthy"}


@app.post("/auth/login")
def login(data: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == data.email.lower()).first()
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, "Incorrect email or password")
    return {
        "access_token": make_token(user.id),
        "token_type": "bearer",
        "user": {"id": user.id, "name": user.name, "email": user.email}
    }


@app.get("/auth/me")
def me(user: User = Depends(current_user)):
    return {"id": user.id, "name": user.name, "email": user.email, "role": user.role}


@app.get("/cases")
def list_cases(user: User = Depends(current_user), db: Session = Depends(get_db)):
    accesses = db.query(CaseAccess).filter_by(user_id=user.id).all()
    result = []
    for access in accesses:
        case = db.query(Case).filter_by(id=access.case_id).first()
        if case:
            result.append({
                "id": case.id,
                "name": case.name,
                "client_name": case.client_name,
                "role": access.role
            })
    return result


@app.get("/cases/{case_id}")
def get_case(case_id: int, user: User = Depends(current_user),
             db: Session = Depends(get_db)):
    case, access = require_case_access(case_id, user, db)
    return {
        "id": case.id, "name": case.name,
        "client_name": case.client_name, "role": access.role
    }


@app.get("/cases/{case_id}/documents")
def list_documents(case_id: int, user: User = Depends(current_user),
                   db: Session = Depends(get_db)):
    require_case_access(case_id, user, db)
    docs = db.query(Document).filter_by(case_id=case_id).all()
    source_rows = {
        row.document_id: row
        for row in db.query(SourceDocument).filter(
            SourceDocument.document_id.in_([doc.id for doc in docs])
        ).all()
    } if docs else {}
    placements = {item.document_id: item for item in db.query(DocumentPlacement).filter(
        DocumentPlacement.document_id.in_([doc.id for doc in docs])
    ).all()} if docs else {}
    return [{
        "id": d.id, "filename": d.filename, "version": d.version,
        "created_at": d.created_at.isoformat(),
        "folder_id": placements[d.id].folder_id if d.id in placements else None,
        "folder_path": folder_path(db, placements[d.id].folder_id) if d.id in placements and placements[d.id].folder_id else "",
        "source": ({
            "source_id": source_rows[d.id].source_id,
            "source_revision": source_rows[d.id].source_revision,
            "sha256": source_rows[d.id].sha256,
            "matter_id": source_rows[d.id].matter_id,
            "replaces_source_revision": source_rows[d.id].replaces_source_revision,
            "original_filename": source_rows[d.id].original_filename,
            "imported_at": source_rows[d.id].imported_at.isoformat(),
        } if d.id in source_rows else None)
    } for d in docs]


@app.post("/cases/{case_id}/folders")
def create_document_folder(case_id: int, data: FolderCreate,
                           user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_case_access(case_id, user, db, write=True)
    name = data.name.strip()
    if not name or "/" in name or "\\" in name:
        raise HTTPException(400, "Enter a folder name without path separators")
    if data.parent_id:
        parent = db.query(DocumentFolder).filter_by(id=data.parent_id, case_id=case_id).first()
        if not parent:
            raise HTTPException(404, "Parent folder not found")
    if db.query(DocumentFolder).filter_by(case_id=case_id, parent_id=data.parent_id, name=name).first():
        raise HTTPException(409, "A folder with this name already exists here")
    folder = DocumentFolder(case_id=case_id, name=name, parent_id=data.parent_id, created_by=user.id)
    db.add(folder)
    db.commit()
    db.refresh(folder)
    return {"id": folder.id, "case_id": case_id, "name": folder.name,
            "parent_id": folder.parent_id, "path": folder_path(db, folder.id)}


@app.get("/cases/{case_id}/folders")
def list_document_folders(case_id: int, user: User = Depends(current_user),
                          db: Session = Depends(get_db)):
    require_case_access(case_id, user, db)
    folders = db.query(DocumentFolder).filter_by(case_id=case_id).order_by(DocumentFolder.name).all()
    return [{"id": folder.id, "name": folder.name, "parent_id": folder.parent_id,
             "path": folder_path(db, folder.id)} for folder in folders]


@app.patch("/folders/{folder_id}")
def update_document_folder(folder_id: int, data: FolderUpdate,
                           user: User = Depends(current_user), db: Session = Depends(get_db)):
    folder = db.query(DocumentFolder).filter_by(id=folder_id).first()
    if not folder:
        raise HTTPException(404, "Folder not found")
    require_case_access(folder.case_id, user, db, write=True)
    new_name = data.name.strip() if data.name is not None else folder.name
    new_parent_id = data.parent_id if "parent_id" in data.model_fields_set else folder.parent_id
    if not new_name or "/" in new_name or "\\" in new_name:
        raise HTTPException(400, "Enter a folder name without path separators")
    if new_parent_id == folder.id:
        raise HTTPException(409, "A folder cannot contain itself")
    if new_parent_id:
        parent = db.query(DocumentFolder).filter_by(id=new_parent_id, case_id=folder.case_id).first()
        if not parent:
            raise HTTPException(404, "Parent folder not found")
        ancestor_id = parent.id
        while ancestor_id:
            if ancestor_id == folder.id:
                raise HTTPException(409, "A folder cannot be moved inside its descendant")
            ancestor = db.query(DocumentFolder).filter_by(id=ancestor_id).first()
            ancestor_id = ancestor.parent_id if ancestor else None
    duplicate = db.query(DocumentFolder).filter_by(case_id=folder.case_id,
        parent_id=new_parent_id, name=new_name).filter(DocumentFolder.id != folder.id).first()
    if duplicate:
        raise HTTPException(409, "A folder with this name already exists here")
    folder.name, folder.parent_id = new_name, new_parent_id
    db.commit()
    return {"id": folder.id, "name": folder.name, "parent_id": folder.parent_id,
            "path": folder_path(db, folder.id)}


@app.patch("/documents/{document_id}/location")
def update_document_location(document_id: int, data: DocumentLocationUpdate,
                             user: User = Depends(current_user), db: Session = Depends(get_db)):
    doc = db.query(Document).filter_by(id=document_id).first()
    if not doc:
        raise HTTPException(404, "Document not found")
    require_case_access(doc.case_id, user, db, write=True)
    placement = db.query(DocumentPlacement).filter_by(document_id=doc.id).first()
    if data.folder_id:
        folder = db.query(DocumentFolder).filter_by(id=data.folder_id, case_id=doc.case_id).first()
        if not folder:
            raise HTTPException(404, "Destination folder not found")
    if data.filename is not None:
        filename = Path(data.filename.strip()).name
        if not filename:
            raise HTTPException(400, "Filename is required")
        doc.filename = filename
    if not placement:
        placement = DocumentPlacement(document_id=doc.id, updated_by=user.id)
        db.add(placement)
    if "folder_id" in data.model_fields_set:
        placement.folder_id = data.folder_id
    placement.updated_by = user.id
    placement.updated_at = datetime.now(timezone.utc)
    db.add(Activity(case_id=doc.case_id, user_id=user.id, action="document_moved_or_renamed",
                    details="Document location updated"))
    db.commit()
    return {"id": doc.id, "filename": doc.filename, "folder_id": placement.folder_id,
            "folder_path": folder_path(db, placement.folder_id) if placement.folder_id else ""}


@app.get("/cases/{case_id}/evidence-review")
def evidence_review(case_id: int, user: User = Depends(current_user),
                    db: Session = Depends(get_db)):
    require_case_access(case_id, user, db)
    matter_ids = {"Sahyadri": "A-ACQ-001"}
    case = db.query(Case).filter_by(id=case_id).first()
    matter_id = next((value for hint, value in matter_ids.items() if hint in case.name), None)
    if matter_id is None:
        return {"matter_id": None, "fields": []}

    sources = db.query(SourceDocument, Document).join(
        Document, SourceDocument.document_id == Document.id
    ).filter(SourceDocument.matter_id == matter_id).all()
    by_revision = {
        (source.source_id, source.source_revision): (source, document)
        for source, document in sources
    }
    citations = {
        "effective_date": [
            ("SRC-AGREEMENT", 1, "Agreement v1, clause 1 (paragraph 5)", "15 June 2027"),
            ("SRC-TERMS", 1, "Commercial terms, page 1, proposed effective date", "1 July 2027 (proposed)"),
            ("SRC-AGREEMENT", 2, "Agreement v2, clause 1 (paragraph 5)", "1 July 2027"),
        ],
        "liability_cap": [
            ("SRC-AGREEMENT", 1, "Agreement v1, clause 2 (paragraph 7)", "INR 3,000,000"),
            ("SRC-TERMS", 1, "Commercial terms, page 1, proposed liability cap", "INR 5,000,000 (proposed)"),
            ("SRC-AGREEMENT", 2, "Agreement v2, clause 3 (paragraph 9)", "INR 4,000,000"),
        ],
        "notice_period": [
            ("SRC-DILIGENCE", 1, "Due diligence note, page 1, finding 3", "No notice-period clause in agreement v1"),
            ("SRC-TERMS", 1, "Commercial terms, page 1, notice period", "Unknown; none agreed"),
            ("SRC-CLIENT-NOTE", 1, "Bilingual client note, paragraph 5", "Undecided"),
            ("SRC-AGREEMENT", 2, "Agreement v2, clause 4 (paragraph 11)", "30 calendar days"),
        ],
    }
    corrections = db.query(EvidenceCorrection).filter_by(case_id=case_id).order_by(
        EvidenceCorrection.created_at, EvidenceCorrection.id
    ).all()
    correction_by_field = {}
    for correction in corrections:
        correction_by_field.setdefault(correction.field_key, []).append({
            "id": correction.id, "value": correction.value, "note": correction.note,
            "entered_by": correction.entered_by,
            "created_at": correction.created_at.isoformat(),
            "label": "Lawyer correction",
        })
    fields = []
    labels = {"effective_date": "Effective date", "liability_cap": "Liability cap", "notice_period": "Notice period"}
    for key, references in citations.items():
        evidence = []
        for source_id, revision, reference, value in references:
            pair = by_revision.get((source_id, revision))
            if not pair:
                evidence.append({"source_id": source_id, "source_revision": revision,
                                 "reference": reference, "value": value,
                                 "status": "Source unavailable", "document_id": None})
                continue
            source, document = pair
            evidence.append({"source_id": source.source_id,
                             "source_revision": source.source_revision,
                             "reference": reference, "value": value,
                             "status": "available", "document_id": document.id,
                             "filename": source.original_filename,
                             "sha256": source.sha256})
        fields.append({"key": key, "label": labels[key], "sources": evidence,
                       "corrections": correction_by_field.get(key, []),
                       "current_correction": (correction_by_field.get(key) or [None])[-1]})
    return {"matter_id": matter_id, "fields": fields}


@app.post("/cases/{case_id}/evidence-corrections")
def add_evidence_correction(case_id: int, data: EvidenceCorrectionRequest,
                            user: User = Depends(current_user),
                            db: Session = Depends(get_db)):
    require_case_access(case_id, user, db, write=True)
    allowed = {"effective_date", "liability_cap", "notice_period"}
    if data.field_key not in allowed or not data.value.strip():
        raise HTTPException(400, "Choose a review field and enter a correction")
    correction = EvidenceCorrection(
        case_id=case_id, field_key=data.field_key, value=data.value.strip(),
        note=data.note.strip(), entered_by=user.id,
    )
    db.add(correction)
    db.add(Activity(case_id=case_id, user_id=user.id, action="evidence_correction",
                    details=f"Lawyer correction recorded for {data.field_key}"))
    db.commit()
    db.refresh(correction)
    return {"id": correction.id, "field_key": correction.field_key,
            "value": correction.value, "note": correction.note,
            "label": "Lawyer correction", "partner_approval": False,
            "created_at": correction.created_at.isoformat()}


@app.post("/cases/{case_id}/documents")
async def upload_document(case_id: int, file: UploadFile = File(...),
                          user: User = Depends(current_user),
                          db: Session = Depends(get_db)):
    require_case_access(case_id, user, db, write=True)
    allowed = {".pdf", ".docx", ".doc", ".txt"}
    suffix = Path(file.filename).suffix.lower()
    if suffix not in allowed:
        raise HTTPException(400, "Unsupported document type")
    content = await file.read()
    if len(content) > 20 * 1024 * 1024:
        raise HTTPException(413, "File exceeds 20 MB limit")

    stored_name = f"{uuid.uuid4().hex}.enc"
    (STORAGE / stored_name).write_bytes(cipher.encrypt(content))

    doc = Document(
        case_id=case_id, filename=Path(file.filename).name,
        stored_name=stored_name, uploaded_by=user.id
    )
    db.add(doc)
    db.flush()
    db.add(DocumentPlacement(document_id=doc.id, folder_id=None, updated_by=user.id))
    db.add(Activity(
        case_id=case_id, user_id=user.id,
        action="document_uploaded", details="Document uploaded"
    ))
    db.commit()
    db.refresh(doc)
    return {"id": doc.id, "filename": doc.filename, "version": doc.version}


@app.get("/documents/{document_id}/download")
def download_document(document_id: int, user: User = Depends(current_user),
                      db: Session = Depends(get_db)):
    from fastapi.responses import Response
    doc = db.query(Document).filter_by(id=document_id).first()
    if not doc:
        raise HTTPException(404, "Document not found")
    require_case_access(doc.case_id, user, db)
    path = STORAGE / doc.stored_name
    if not path.exists():
        raise HTTPException(404, "Stored document unavailable")
    content = cipher.decrypt(path.read_bytes())
    return Response(
        content=content,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{doc.filename}"'}
    )


@app.get("/documents/{document_id}/preview")
def preview_document(document_id: int, user: User = Depends(current_user),
                     db: Session = Depends(get_db)):
    doc = db.query(Document).filter_by(id=document_id).first()
    if not doc:
        raise HTTPException(404, "Document not found")
    require_case_access(doc.case_id, user, db)
    path = STORAGE / doc.stored_name
    if not path.exists():
        raise HTTPException(404, "Source unavailable")
    content = cipher.decrypt(path.read_bytes())
    return {"id": doc.id, "filename": doc.filename,
            "text": extract_document_text(doc.filename, content)}


@app.get("/cases/{case_id}/search")
def search_case_documents(case_id: int, q: str = "",
                          user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_case_access(case_id, user, db)
    term = q.strip().casefold()
    if len(term) < 2:
        raise HTTPException(400, "Enter at least two search characters")
    results = []
    docs = db.query(Document).filter_by(case_id=case_id).all()
    for doc in docs:
        path = STORAGE / doc.stored_name
        if not path.exists():
            continue
        content = cipher.decrypt(path.read_bytes())
        text = extract_document_text(doc.filename, content)
        candidate = f"{doc.filename}\n{text}"
        position = candidate.casefold().find(term)
        if position < 0:
            continue
        start = max(0, position - 100)
        end = min(len(candidate), position + len(term) + 160)
        placement = db.query(DocumentPlacement).filter_by(document_id=doc.id).first()
        results.append({"document_id": doc.id, "filename": doc.filename,
                        "folder_path": folder_path(db, placement.folder_id) if placement and placement.folder_id else "",
                        "snippet": candidate[start:end].replace("\n", " "),
                        "source": db.query(SourceDocument).filter_by(document_id=doc.id).first().source_revision
                        if db.query(SourceDocument).filter_by(document_id=doc.id).first() else None})
    return results


@app.post("/documents/{document_id}/docx-export")
def export_edited_docx(document_id: int, data: DocxExportRequest,
                       user: User = Depends(current_user), db: Session = Depends(get_db)):
    from docx import Document as WordDocument
    from fastapi.responses import Response
    doc = db.query(Document).filter_by(id=document_id).first()
    if not doc:
        raise HTTPException(404, "Document not found")
    require_case_access(doc.case_id, user, db, write=True)
    if Path(doc.filename).suffix.lower() != ".docx":
        raise HTTPException(400, "DOCX export requires a DOCX source")
    path = STORAGE / doc.stored_name
    if not path.exists():
        raise HTTPException(404, "Source unavailable")
    content = cipher.decrypt(path.read_bytes())
    word = WordDocument(BytesIO(content))
    seen = set()
    for edit in data.edits:
        if edit.paragraph_index in seen:
            raise HTTPException(400, "Edit each paragraph at most once")
        seen.add(edit.paragraph_index)
        if not 0 <= edit.paragraph_index < len(word.paragraphs):
            raise HTTPException(400, f"Paragraph index {edit.paragraph_index} is outside the document")
        paragraph = word.paragraphs[edit.paragraph_index]
        if paragraph.runs:
            paragraph.runs[0].text = edit.text
            for run in paragraph.runs[1:]:
                run.text = ""
        else:
            paragraph.add_run(edit.text)
    output = BytesIO()
    word.save(output)
    return Response(
        content=output.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="edited-{Path(doc.filename).name}"'},
    )


@app.get("/cases/{case_id}/activity")
def case_activity(case_id: int, user: User = Depends(current_user),
                  db: Session = Depends(get_db)):
    require_case_access(case_id, user, db)
    events = db.query(Activity).filter_by(case_id=case_id).order_by(
        Activity.created_at.desc()
    ).limit(100).all()
    return [{
        "action": e.action, "details": e.details,
        "created_at": e.created_at.isoformat()
    } for e in events]


@app.post("/ai/suggest")
def ai_suggest(data: AIRequest, user: User = Depends(current_user)):
    if not data.selected_text.strip():
        raise HTTPException(400, "Select text before requesting a suggestion")
    return {
        "mode": "demo",
        "suggestion": (
            "DEMO SUGGESTION: "
            + data.selected_text.strip()
            + "\n\n[Review this proposed wording before accepting it.]"
        ),
        "instruction": data.instruction
    }


def serialize_ai_attempt(attempt):
    return {
        "request_id": attempt.request_id,
        "attempt_number": attempt.attempt_number,
        "user_id": attempt.user_id,
        "case_id": attempt.case_id,
        "branch_id": attempt.branch_id,
        "selected_text": attempt.selected_text,
        "instruction": attempt.instruction,
        "context": attempt.context,
        "branch_version": attempt.branch_version,
        "status": attempt.status,
        "suggestion": attempt.suggestion if attempt.status != "failed" else None,
        "accepted_branch_version": attempt.accepted_branch_version,
        "ready_at": attempt.ready_at.isoformat() if attempt.ready_at else None,
    }


def ai_attempt_is_pending(attempt):
    if not attempt.ready_at:
        return False
    ready_at = attempt.ready_at
    if ready_at.tzinfo is None:
        ready_at = ready_at.replace(tzinfo=timezone.utc)
    return ready_at > datetime.now(timezone.utc)


@app.post("/ai/rewrite")
def create_ai_rewrite(data: AIRequest, user: User = Depends(current_user),
                      db: Session = Depends(get_db)):
    if not data.case_id or not data.branch_id or not data.branch_version or not data.request_id:
        raise HTTPException(400, "Matter, branch, branch version and request ID are required")
    if data.attempt_number < 1 or data.demo_behavior not in {"normal", "delayed", "failed"}:
        raise HTTPException(400, "Invalid attempt number or demo behavior")
    branch = db.query(Branch).filter_by(id=data.branch_id, case_id=data.case_id).first()
    if not branch:
        raise HTTPException(404, "Branch not found")
    require_case_access(data.case_id, user, db, write=True)
    if branch.version != data.branch_version:
        raise HTTPException(409, {"message": "Branch changed before the rewrite was requested.",
                                  "current_version": branch.version})
    if not data.selected_text.strip() or data.selected_text not in branch.content:
        raise HTTPException(400, "Selected text must be present in the current branch")
    prior = db.query(AIRewriteAttempt).filter_by(
        request_id=data.request_id, attempt_number=data.attempt_number
    ).first()
    if prior:
        if prior.user_id != user.id or prior.branch_id != branch.id:
            raise HTTPException(404, "Rewrite attempt not found")
        return serialize_ai_attempt(prior)
    latest = db.query(AIRewriteAttempt).filter_by(request_id=data.request_id).order_by(
        AIRewriteAttempt.attempt_number.desc()
    ).first()
    expected_attempt = (latest.attempt_number + 1) if latest else 1
    if data.attempt_number != expected_attempt:
        raise HTTPException(409, "Attempt number is out of sequence")
    if data.demo_behavior == "failed":
        status, suggestion, ready_at = "failed", "", None
    else:
        status = "ready"
        if data.selected_text == "The Seller’s aggregate liability under this agreement shall not exceed INR 3,000,000.":
            suggestion = "The Seller’s total liability under this agreement is limited to INR 3,000,000."
        elif "clear" in data.instruction.lower() or "clar" in data.instruction.lower():
            suggestion = data.selected_text.replace("shall not exceed", "is limited to").replace("aggregate liability", "total liability")
        else:
            suggestion = data.selected_text.strip()
        ready_at = datetime.now(timezone.utc) + timedelta(seconds=2 if data.demo_behavior == "delayed" else 0)
    attempt = AIRewriteAttempt(
        request_id=data.request_id, attempt_number=data.attempt_number,
        user_id=user.id, case_id=data.case_id, branch_id=branch.id,
        selected_text=data.selected_text, instruction=data.instruction,
        context=data.context, branch_version=branch.version, status=status,
        suggestion=suggestion, ready_at=ready_at,
    )
    db.add(attempt)
    db.commit()
    db.refresh(attempt)
    return serialize_ai_attempt(attempt)


@app.get("/ai/rewrite/{request_id}/{attempt_number}")
def get_ai_rewrite(request_id: str, attempt_number: int,
                   user: User = Depends(current_user), db: Session = Depends(get_db)):
    attempt = db.query(AIRewriteAttempt).filter_by(
        request_id=request_id, attempt_number=attempt_number, user_id=user.id
    ).first()
    if not attempt:
        raise HTTPException(404, "Rewrite attempt not found")
    require_case_access(attempt.case_id, user, db)
    if attempt.status == "ready" and ai_attempt_is_pending(attempt):
        return {**serialize_ai_attempt(attempt), "status": "pending", "suggestion": None}
    return serialize_ai_attempt(attempt)


@app.post("/ai/rewrite/{request_id}/{attempt_number}/cancel")
def cancel_ai_rewrite(request_id: str, attempt_number: int,
                      user: User = Depends(current_user), db: Session = Depends(get_db)):
    attempt = db.query(AIRewriteAttempt).filter_by(
        request_id=request_id, attempt_number=attempt_number, user_id=user.id
    ).first()
    if not attempt:
        raise HTTPException(404, "Rewrite attempt not found")
    require_case_access(attempt.case_id, user, db, write=True)
    if attempt.status != "accepted":
        attempt.status = "cancelled"
        db.commit()
    return serialize_ai_attempt(attempt)


@app.post("/ai/rewrite/{request_id}/{attempt_number}/accept")
def accept_ai_rewrite(request_id: str, attempt_number: int,
                      user: User = Depends(current_user), db: Session = Depends(get_db)):
    attempt = db.query(AIRewriteAttempt).filter_by(
        request_id=request_id, attempt_number=attempt_number, user_id=user.id
    ).first()
    if not attempt:
        raise HTTPException(404, "Rewrite attempt not found")
    require_case_access(attempt.case_id, user, db, write=True)
    if attempt.status == "accepted":
        return {"status": "already_accepted", "branch_id": attempt.branch_id,
                "branch_version": attempt.accepted_branch_version}
    if attempt.status != "ready":
        raise HTTPException(409, f"Cannot accept a {attempt.status} suggestion")
    latest = db.query(AIRewriteAttempt).filter_by(request_id=request_id).order_by(
        AIRewriteAttempt.attempt_number.desc()
    ).first()
    if not latest or latest.attempt_number != attempt_number:
        raise HTTPException(409, "This is an old attempt; review the latest attempt")
    if ai_attempt_is_pending(attempt):
        raise HTTPException(409, "Suggestion is still pending")
    branch = db.query(Branch).filter_by(id=attempt.branch_id, case_id=attempt.case_id).first()
    if not branch or branch.version != attempt.branch_version:
        raise HTTPException(409, "Branch changed while the suggestion was pending")
    if attempt.selected_text not in branch.content:
        raise HTTPException(409, "Selected text changed while the suggestion was pending")
    updated_content = branch.content.replace(attempt.selected_text, attempt.suggestion, 1)
    result = db.execute(update(Branch).where(
        Branch.id == branch.id, Branch.version == attempt.branch_version
    ).values(content=updated_content, version=Branch.version + 1,
             updated_at=datetime.now(timezone.utc)))
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Branch changed while applying the suggestion")
    attempt.status = "accepted"
    attempt.accepted_branch_version = attempt.branch_version + 1
    db.add(BranchRevision(
        branch_id=branch.id, version=attempt.branch_version + 1,
        parent_version=attempt.branch_version, content=updated_content,
        author_id=user.id,
        change_note=f"Accepted AI rewrite attempt {attempt.attempt_number}",
        save_id=f"ai:{attempt.request_id}:{attempt.attempt_number}",
    ))
    db.add(Activity(case_id=attempt.case_id, user_id=user.id, action="ai_rewrite_accepted",
                    details=f"AI rewrite {attempt.request_id} attempt {attempt.attempt_number} accepted"))
    db.commit()
    return {"status": "accepted", "branch_id": branch.id,
            "branch_version": attempt.accepted_branch_version}

# -------------------------------------------------------------------
# Collaboration: drafts, branches and anchored review comments
# -------------------------------------------------------------------

class Draft(Base):
    __tablename__ = "drafts"

    id = Column(Integer, primary_key=True)
    case_id = Column(Integer, ForeignKey("cases.id"), nullable=False)
    title = Column(String, nullable=False)
    content = Column(Text, default="")
    version = Column(Integer, default=1, nullable=False)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    updated_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class Branch(Base):
    __tablename__ = "branches"

    id = Column(Integer, primary_key=True)
    case_id = Column(Integer, ForeignKey("cases.id"), nullable=False)
    draft_id = Column(Integer, ForeignKey("drafts.id"), nullable=False)
    name = Column(String, nullable=False)
    content = Column(Text, default="")
    base_version = Column(Integer, nullable=False)
    version = Column(Integer, default=1, nullable=False)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class BranchRevision(Base):
    __tablename__ = "branch_revisions"
    __table_args__ = (
        UniqueConstraint("branch_id", "version", name="uq_branch_revision_version"),
        UniqueConstraint("branch_id", "save_id", name="uq_branch_revision_save_id"),
    )
    id = Column(Integer, primary_key=True)
    branch_id = Column(Integer, ForeignKey("branches.id"), nullable=False)
    version = Column(Integer, nullable=False)
    parent_version = Column(Integer, nullable=False)
    content = Column(Text, nullable=False)
    author_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    change_note = Column(Text, nullable=False)
    save_id = Column(String, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)


class BranchPresence(Base):
    __tablename__ = "branch_presence"
    __table_args__ = (UniqueConstraint("branch_id", "user_id", name="uq_branch_presence_user"),)
    id = Column(Integer, primary_key=True)
    branch_id = Column(Integer, ForeignKey("branches.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    last_seen = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)


class ReviewComment(Base):
    __tablename__ = "review_comments"

    id = Column(Integer, primary_key=True)
    branch_id = Column(Integer, ForeignKey("branches.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    body = Column(Text, nullable=False)
    anchor_text = Column(Text, default="")
    status = Column(String, default="open")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class BranchApproval(Base):
    __tablename__ = "branch_approvals"

    id = Column(Integer, primary_key=True)
    branch_id = Column(Integer, ForeignKey("branches.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    approved_version = Column(Integer, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class BranchApprovalSnapshot(Base):
    __tablename__ = "branch_approval_snapshots"
    id = Column(Integer, primary_key=True)
    approval_id = Column(Integer, ForeignKey("branch_approvals.id"), unique=True, nullable=False)
    branch_version = Column(Integer, nullable=False)
    content_sha256 = Column(String(64), nullable=False)
    approved_content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)


Base.metadata.create_all(engine)


class DraftCreate(BaseModel):
    title: str
    content: str = ""


class DraftUpdate(BaseModel):
    content: str
    expected_version: int


class BranchCreate(BaseModel):
    name: str
    change_note: str = "Branch created"


class BranchUpdate(BaseModel):
    content: str
    expected_version: int
    change_note: str = "Branch edit"
    save_id: str | None = None


class CommentCreate(BaseModel):
    body: str
    anchor_text: str = ""


def collaboration_role(case_id, user, db):
    case, access = require_case_access(case_id, user, db)
    return case, access


def serialize_branch(branch):
    return {
        "id": branch.id,
        "case_id": branch.case_id,
        "draft_id": branch.draft_id,
        "name": branch.name,
        "content": branch.content,
        "base_version": branch.base_version,
        "version": branch.version,
        "created_by": branch.created_by,
        "updated_at": branch.updated_at.isoformat() if branch.updated_at else None,
    }


@app.post("/cases/{case_id}/drafts")
def create_draft(
    case_id: int,
    data: DraftCreate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    require_case_access(case_id, user, db, write=True)
    if not data.title.strip():
        raise HTTPException(400, "Draft title is required")

    draft = Draft(
        case_id=case_id,
        title=data.title.strip(),
        content=data.content,
        created_by=user.id,
        updated_by=user.id,
    )
    db.add(draft)
    db.commit()
    db.refresh(draft)

    db.add(Activity(
        case_id=case_id,
        user_id=user.id,
        action="draft_created",
        details="Draft created",
    ))
    db.commit()

    return {
        "id": draft.id,
        "title": draft.title,
        "content": draft.content,
        "version": draft.version,
    }


@app.get("/cases/{case_id}/drafts")
def list_drafts(
    case_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    require_case_access(case_id, user, db)
    drafts = db.query(Draft).filter_by(case_id=case_id).order_by(
        Draft.updated_at.desc()
    ).all()
    return [{
        "id": d.id,
        "title": d.title,
        "version": d.version,
        "updated_at": d.updated_at.isoformat() if d.updated_at else None,
    } for d in drafts]


@app.get("/drafts/{draft_id}")
def get_draft(
    draft_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    draft = db.query(Draft).filter_by(id=draft_id).first()
    if not draft:
        raise HTTPException(404, "Draft not found")
    require_case_access(draft.case_id, user, db)
    return {
        "id": draft.id,
        "case_id": draft.case_id,
        "title": draft.title,
        "content": draft.content,
        "version": draft.version,
    }


@app.put("/drafts/{draft_id}")
def update_draft(
    draft_id: int,
    data: DraftUpdate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    draft = db.query(Draft).filter_by(id=draft_id).with_for_update().first()
    if not draft:
        raise HTTPException(404, "Draft not found")

    require_case_access(draft.case_id, user, db, write=True)

    if draft.version != data.expected_version:
        raise HTTPException(
            409,
            detail={
                "message": "Draft changed since you last loaded it.",
                "current_version": draft.version,
                "current_content": draft.content,
            },
        )

    draft.content = data.content
    draft.version += 1
    draft.updated_by = user.id
    draft.updated_at = datetime.now(timezone.utc)

    db.add(Activity(
        case_id=draft.case_id,
        user_id=user.id,
        action="draft_saved",
        details=f"Draft {draft.id} saved at version {draft.version}",
    ))
    db.commit()
    db.refresh(draft)

    return {"id": draft.id, "content": draft.content, "version": draft.version}


@app.post("/drafts/{draft_id}/branches")
def create_branch(
    draft_id: int,
    data: BranchCreate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    draft = db.query(Draft).filter_by(id=draft_id).first()
    if not draft:
        raise HTTPException(404, "Draft not found")

    require_case_access(draft.case_id, user, db, write=True)
    if not data.name.strip():
        raise HTTPException(400, "Branch name is required")

    branch = Branch(
        case_id=draft.case_id,
        draft_id=draft.id,
        name=data.name.strip(),
        content=draft.content,
        base_version=draft.version,
        created_by=user.id,
    )
    db.add(branch)
    db.flush()
    db.add(BranchRevision(
        branch_id=branch.id, version=1, parent_version=draft.version,
        content=branch.content, author_id=user.id,
        change_note=data.change_note.strip() or "Branch created",
    ))
    db.commit()
    db.refresh(branch)
    return serialize_branch(branch)


@app.get("/cases/{case_id}/branches")
def list_branches(
    case_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    require_case_access(case_id, user, db)
    branches = db.query(Branch).filter_by(case_id=case_id).order_by(
        Branch.id.desc()
    ).all()
    return [serialize_branch(b) for b in branches]


@app.get("/branches/{branch_id}")
def get_branch(
    branch_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    branch = db.query(Branch).filter_by(id=branch_id).first()
    if not branch:
        raise HTTPException(404, "Branch not found")
    require_case_access(branch.case_id, user, db)
    return serialize_branch(branch)


@app.put("/branches/{branch_id}")
def update_branch(
    branch_id: int,
    data: BranchUpdate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    branch = db.query(Branch).filter_by(id=branch_id).first()
    if not branch:
        raise HTTPException(404, "Branch not found")

    require_case_access(branch.case_id, user, db, write=True)

    if data.save_id:
        retry = db.query(BranchRevision).filter_by(branch_id=branch_id, save_id=data.save_id).first()
        if retry:
            return {**serialize_branch(branch), "saved_version": retry.version,
                    "retry": True, "saved_content": retry.content}

    if branch.version != data.expected_version:
        raise HTTPException(
            409,
            detail={
                "message": "Branch changed since you last loaded it.",
                "current_version": branch.version,
                "current_content": branch.content,
            },
        )

    parent_version = branch.version
    new_version = parent_version + 1
    result = db.execute(update(Branch).where(
        Branch.id == branch.id, Branch.version == parent_version
    ).values(content=data.content, version=new_version, updated_at=datetime.now(timezone.utc)))
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Branch changed while this save was being applied")
    branch.version = new_version
    branch.content = data.content
    branch.updated_at = datetime.now(timezone.utc)
    revision = BranchRevision(
        branch_id=branch.id, version=new_version, parent_version=parent_version,
        content=data.content, author_id=user.id,
        change_note=data.change_note.strip() or "Branch edit", save_id=data.save_id,
    )
    db.add(revision)

    db.add(Activity(
        case_id=branch.case_id,
        user_id=user.id,
        action="branch_saved",
        details=f"Branch {branch.id} saved at version {branch.version}",
    ))
    db.commit()
    db.refresh(branch)

    return {**serialize_branch(branch), "saved_version": branch.version, "retry": False}


@app.get("/branches/{branch_id}/versions")
def list_branch_versions(branch_id: int, user: User = Depends(current_user),
                         db: Session = Depends(get_db)):
    branch = db.query(Branch).filter_by(id=branch_id).first()
    if not branch:
        raise HTTPException(404, "Branch not found")
    require_case_access(branch.case_id, user, db)
    versions = db.query(BranchRevision).filter_by(branch_id=branch_id).order_by(
        BranchRevision.version.desc()
    ).all()
    return [{"id": item.id, "version": item.version, "parent_version": item.parent_version,
             "author_id": item.author_id, "change_note": item.change_note,
             "created_at": item.created_at.isoformat(), "content": item.content}
            for item in versions]


class BranchRestore(BaseModel):
    revision_id: int
    expected_version: int
    change_note: str = "Restored earlier wording"


@app.post("/branches/{branch_id}/restore")
def restore_branch_version(branch_id: int, data: BranchRestore,
                           user: User = Depends(current_user),
                           db: Session = Depends(get_db)):
    branch = db.query(Branch).filter_by(id=branch_id).first()
    if not branch:
        raise HTTPException(404, "Branch not found")
    require_case_access(branch.case_id, user, db, write=True)
    revision = db.query(BranchRevision).filter_by(id=data.revision_id, branch_id=branch_id).first()
    if not revision:
        raise HTTPException(404, "Branch version not found")
    if branch.version != data.expected_version:
        raise HTTPException(409, {"message": "Branch changed before restore.",
                                  "current_version": branch.version, "current_content": branch.content})
    parent_version = branch.version
    new_version = parent_version + 1
    result = db.execute(update(Branch).where(
        Branch.id == branch_id, Branch.version == parent_version
    ).values(content=revision.content, version=new_version,
             updated_at=datetime.now(timezone.utc)))
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Branch changed while restoring")
    db.add(BranchRevision(
        branch_id=branch_id, version=new_version, parent_version=parent_version,
        content=revision.content, author_id=user.id,
        change_note=data.change_note.strip() or f"Restored version {revision.version}",
    ))
    db.commit()
    db.refresh(branch)
    return serialize_branch(branch)


@app.post("/branches/{branch_id}/presence")
def heartbeat_branch_presence(branch_id: int, user: User = Depends(current_user),
                              db: Session = Depends(get_db)):
    branch = db.query(Branch).filter_by(id=branch_id).first()
    if not branch:
        raise HTTPException(404, "Branch not found")
    require_case_access(branch.case_id, user, db)
    now = datetime.now(timezone.utc)
    presence = db.query(BranchPresence).filter_by(branch_id=branch_id, user_id=user.id).first()
    if presence:
        presence.last_seen = now
    else:
        db.add(BranchPresence(branch_id=branch_id, user_id=user.id, last_seen=now))
    db.commit()
    return {"online": True, "last_seen": now.isoformat()}


@app.get("/branches/{branch_id}/presence")
def get_branch_presence(branch_id: int, user: User = Depends(current_user),
                        db: Session = Depends(get_db)):
    branch = db.query(Branch).filter_by(id=branch_id).first()
    if not branch:
        raise HTTPException(404, "Branch not found")
    require_case_access(branch.case_id, user, db)
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=60)
    entries = db.query(BranchPresence, User).join(
        User, User.id == BranchPresence.user_id
    ).filter(BranchPresence.branch_id == branch_id).all()
    result = []
    for presence, member in entries:
        last_seen = presence.last_seen
        if last_seen.tzinfo is None:
            last_seen = last_seen.replace(tzinfo=timezone.utc)
        if last_seen >= cutoff:
            result.append({"user_id": member.id, "name": member.name,
                           "last_seen": last_seen.isoformat()})
    return result


@app.get("/branches/{branch_id}/comments")
def list_branch_comments(
    branch_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    branch = db.query(Branch).filter_by(id=branch_id).first()
    if not branch:
        raise HTTPException(404, "Branch not found")
    require_case_access(branch.case_id, user, db)

    comments = db.query(ReviewComment).filter_by(
        branch_id=branch_id
    ).order_by(ReviewComment.created_at.asc()).all()

    return [{
        "id": c.id,
        "user_id": c.user_id,
        "body": c.body,
        "anchor_text": c.anchor_text,
        "status": c.status,
        "created_at": c.created_at.isoformat(),
    } for c in comments]


@app.post("/branches/{branch_id}/comments")
def add_branch_comment(
    branch_id: int,
    data: CommentCreate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    branch = db.query(Branch).filter_by(id=branch_id).first()
    if not branch:
        raise HTTPException(404, "Branch not found")

    _, access = collaboration_role(branch.case_id, user, db)
    if access.role not in ("partner", "editor", "reviewer"):
        raise HTTPException(403, "Your role cannot comment")
    if not data.body.strip():
        raise HTTPException(400, "Comment cannot be empty")

    comment = ReviewComment(
        branch_id=branch_id,
        user_id=user.id,
        body=data.body.strip(),
        anchor_text=data.anchor_text,
    )
    db.add(comment)
    db.commit()
    db.refresh(comment)

    return {
        "id": comment.id,
        "user_id": comment.user_id,
        "body": comment.body,
        "anchor_text": comment.anchor_text,
        "status": comment.status,
    }


@app.post("/branches/{branch_id}/approve")
def approve_branch(
    branch_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    branch = db.query(Branch).filter_by(id=branch_id).first()
    if not branch:
        raise HTTPException(404, "Branch not found")

    _, access = collaboration_role(branch.case_id, user, db)
    if access.role != "partner":
        raise HTTPException(403, "Only a partner can approve a branch")

    approval = BranchApproval(
        branch_id=branch.id,
        user_id=user.id,
        approved_version=branch.version,
    )
    db.add(approval)
    db.flush()
    db.add(BranchApprovalSnapshot(
        approval_id=approval.id, branch_version=branch.version,
        content_sha256=hashlib.sha256(branch.content.encode()).hexdigest(),
        approved_content=branch.content,
    ))
    db.commit()
    db.refresh(approval)

    return {
        "status": "approved",
        "branch_id": branch.id,
        "approved_version": branch.version,
        "approval_id": approval.id,
    }


@app.get("/branches/{branch_id}/approval")
def get_branch_approval(
    branch_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    branch = db.query(Branch).filter_by(id=branch_id).first()
    if not branch:
        raise HTTPException(404, "Branch not found")
    require_case_access(branch.case_id, user, db)

    approval = db.query(BranchApproval).filter_by(
        branch_id=branch_id
    ).order_by(BranchApproval.id.desc()).first()

    if not approval:
        return {"status": "not_approved"}

    snapshot = db.query(BranchApprovalSnapshot).filter_by(approval_id=approval.id).first()
    content_hash = hashlib.sha256(branch.content.encode()).hexdigest()
    if (approval.approved_version != branch.version or not snapshot
            or snapshot.branch_version != branch.version
            or snapshot.content_sha256 != content_hash):
        return {
            "status": "stale",
            "approved_version": approval.approved_version,
            "current_version": branch.version,
        }

    return {
        "status": "approved",
        "approved_version": approval.approved_version,
        "current_version": branch.version,
    }


# --- Safe branch merge engine ---

class MergeRecord(Base):
    __tablename__ = "merge_records"

    id = Column(Integer, primary_key=True)
    branch_id = Column(Integer, ForeignKey("branches.id"), nullable=False)
    branch_version = Column(Integer, nullable=False)
    draft_version_after = Column(Integer, nullable=False)
    merged_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class MultiMerge(Base):
    __tablename__ = "multi_merges"
    id = Column(Integer, primary_key=True)
    case_id = Column(Integer, ForeignKey("cases.id"), nullable=False)
    draft_id = Column(Integer, ForeignKey("drafts.id"), nullable=False)
    left_branch_id = Column(Integer, ForeignKey("branches.id"), nullable=False)
    right_branch_id = Column(Integer, ForeignKey("branches.id"), nullable=False)
    left_version = Column(Integer, nullable=False)
    right_version = Column(Integer, nullable=False)
    base_version = Column(Integer, nullable=False)
    draft_version = Column(Integer, nullable=False)
    base_content = Column(Text, nullable=False)
    left_content = Column(Text, nullable=False)
    right_content = Column(Text, nullable=False)
    combined_content = Column(Text, nullable=False)
    conflicts_json = Column(Text, nullable=False, default="[]")
    content_sha256 = Column(String(64), nullable=False)
    revision = Column(Integer, nullable=False, default=1)
    status = Column(String, nullable=False, default="needs_resolution")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)


class MultiMergeApproval(Base):
    __tablename__ = "multi_merge_approvals"
    id = Column(Integer, primary_key=True)
    merge_id = Column(Integer, ForeignKey("multi_merges.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    left_version = Column(Integer, nullable=False)
    right_version = Column(Integer, nullable=False)
    content_sha256 = Column(String(64), nullable=False)
    approved_content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)


class MultiMergeRecord(Base):
    __tablename__ = "multi_merge_records"
    id = Column(Integer, primary_key=True)
    merge_id = Column(Integer, ForeignKey("multi_merges.id"), unique=True, nullable=False)
    draft_version_after = Column(Integer, nullable=False)
    merged_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    content_sha256 = Column(String(64), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)


Base.metadata.create_all(engine)


class MergeRequest(BaseModel):
    expected_draft_version: int
    expected_branch_version: int


class MultiMergeCreate(BaseModel):
    left_branch_id: int
    right_branch_id: int


class MultiMergeResolve(BaseModel):
    expected_revision: int
    combined_content: str


def _line_edits(base_text, changed_text):
    base = base_text.splitlines(keepends=True)
    changed = changed_text.splitlines(keepends=True)
    matcher = difflib.SequenceMatcher(a=base, b=changed, autojunk=False)
    return base, [
        (i1, i2, changed[j1:j2])
        for tag, i1, i2, j1, j2 in matcher.get_opcodes() if tag != "equal"
    ]


def _edits_overlap(left, right):
    a1, a2, _ = left
    b1, b2, _ = right
    if a1 == a2 and b1 == b2:
        return a1 == b1
    if a1 == a2:
        return b1 <= a1 < b2
    if b1 == b2:
        return a1 <= b1 < a2
    return max(a1, b1) < min(a2, b2)


def three_way_text_merge(base_text, left_text, right_text, left_name, right_name):
    base, left_edits = _line_edits(base_text, left_text)
    _, right_edits = _line_edits(base_text, right_text)
    edits = []
    conflicts = []
    used_right = set()
    for left in left_edits:
        overlaps = [(index, right) for index, right in enumerate(right_edits)
                    if index not in used_right and _edits_overlap(left, right)]
        if not overlaps:
            edits.append(left)
            continue
        if len(overlaps) == 1 and left[:2] == overlaps[0][1][:2] and left[2] == overlaps[0][1][2]:
            used_right.add(overlaps[0][0])
            edits.append(left)
            continue
        first_start = min([left[0], *[right[0] for _, right in overlaps]])
        final_end = max([left[1], *[right[1] for _, right in overlaps]])
        base_section = "".join(base[first_start:final_end])
        left_section = "".join(left[2])
        right_section = "".join("".join(part[2]) for _, part in overlaps)
        marker = (f"<<<<<<< {left_name}\n{left_section}=======\n"
                  f"{right_section}>>>>>>> {right_name}\n")
        edits.append((first_start, final_end, [marker]))
        conflicts.append({"line_start": first_start + 1, "base": base_section,
                          "left": left_section, "right": right_section})
        for index, _ in overlaps:
            used_right.add(index)
    edits.extend(edit for index, edit in enumerate(right_edits) if index not in used_right)
    edits.sort(key=lambda edit: (edit[0], edit[1]))
    output = []
    cursor = 0
    for start, end, replacement in edits:
        if start < cursor:
            continue
        output.extend(base[cursor:start])
        output.extend(replacement)
        cursor = end
    output.extend(base[cursor:])
    return "".join(output), conflicts


def serialize_multi_merge(record):
    return {
        "id": record.id, "case_id": record.case_id, "draft_id": record.draft_id,
        "left_branch_id": record.left_branch_id, "right_branch_id": record.right_branch_id,
        "left_version": record.left_version, "right_version": record.right_version,
        "base_version": record.base_version, "draft_version": record.draft_version,
        "base_content": record.base_content, "left_content": record.left_content,
        "right_content": record.right_content, "combined_content": record.combined_content,
        "conflicts": json.loads(record.conflicts_json),
        "content_sha256": record.content_sha256, "revision": record.revision,
        "status": record.status,
    }


@app.get("/branches/{branch_id}/merge-preview")
def merge_preview(
    branch_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    branch = db.query(Branch).filter_by(id=branch_id).first()
    if not branch:
        raise HTTPException(404, "Branch not found")

    _, access = require_case_access(branch.case_id, user, db)
    draft = db.query(Draft).filter_by(id=branch.draft_id).first()

    if not draft:
        raise HTTPException(404, "Parent draft not found")

    approval = db.query(BranchApproval).filter_by(
        branch_id=branch.id
    ).order_by(BranchApproval.id.desc()).first()

    approval_snapshot = db.query(BranchApprovalSnapshot).filter_by(
        approval_id=approval.id
    ).first() if approval else None

    approved = bool(
        approval and approval.approved_version == branch.version
        and approval_snapshot and approval_snapshot.branch_version == branch.version
        and approval_snapshot.content_sha256 == hashlib.sha256(branch.content.encode()).hexdigest()
    )

    already_merged = db.query(MergeRecord).filter_by(
        branch_id=branch.id,
        branch_version=branch.version,
    ).first()

    conflict = draft.version != branch.base_version

    return {
        "branch_id": branch.id,
        "draft_id": draft.id,
        "branch_name": branch.name,
        "draft_title": draft.title,
        "draft_content": draft.content,
        "branch_content": branch.content,
        "draft_version": draft.version,
        "branch_version": branch.version,
        "base_version": branch.base_version,
        "has_conflict": conflict,
        "approved": approved,
        "already_merged": already_merged is not None,
        "can_merge": (
            access.role == "partner"
            and approved
            and not conflict
            and already_merged is None
        ),
    }


@app.post("/branches/{branch_id}/merge")
def merge_branch(
    branch_id: int,
    data: MergeRequest,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    branch = db.query(Branch).filter_by(id=branch_id).first()
    if not branch:
        raise HTTPException(404, "Branch not found")

    _, access = require_case_access(branch.case_id, user, db)

    if access.role != "partner":
        raise HTTPException(403, "Only a partner can merge a branch")

    # An identical retry must never apply the same merge twice.
    previous = db.query(MergeRecord).filter_by(
        branch_id=branch.id,
        branch_version=data.expected_branch_version,
    ).first()

    if previous:
        return {
            "status": "already_merged",
            "branch_id": branch.id,
            "draft_version": previous.draft_version_after,
        }

    draft = db.query(Draft).filter_by(id=branch.draft_id).first()
    if not draft:
        raise HTTPException(404, "Parent draft not found")

    if branch.version != data.expected_branch_version:
        raise HTTPException(409, {
            "message": "Branch changed after merge preview.",
            "current_branch_version": branch.version,
        })

    if draft.version != data.expected_draft_version:
        raise HTTPException(409, {
            "message": "Draft changed after merge preview.",
            "current_draft_version": draft.version,
        })

    if draft.version != branch.base_version:
        raise HTTPException(409, {
            "message": "Merge conflict: parent draft has changed since this branch was created.",
            "base_version": branch.base_version,
            "current_draft_version": draft.version,
        })

    approval = db.query(BranchApproval).filter_by(
        branch_id=branch.id
    ).order_by(BranchApproval.id.desc()).first()

    approval_snapshot = db.query(BranchApprovalSnapshot).filter_by(
        approval_id=approval.id
    ).first() if approval else None
    if (not approval or approval.approved_version != branch.version or not approval_snapshot
            or approval_snapshot.branch_version != branch.version
            or approval_snapshot.content_sha256 != hashlib.sha256(branch.content.encode()).hexdigest()):
        raise HTTPException(409, "Branch needs fresh partner approval before merging")

    # Atomic compare-and-swap: update only if the draft still has
    # the exact version checked above.
    updated = db.query(Draft).filter(
        Draft.id == draft.id,
        Draft.version == data.expected_draft_version,
    ).update({
        Draft.content: branch.content,
        Draft.version: Draft.version + 1,
        Draft.updated_by: user.id,
        Draft.updated_at: datetime.now(timezone.utc),
    }, synchronize_session=False)

    if updated != 1:
        db.rollback()
        raise HTTPException(409, "Draft changed during merge. Refresh and preview again.")

    new_version = data.expected_draft_version + 1

    db.add(MergeRecord(
        branch_id=branch.id,
        branch_version=branch.version,
        draft_version_after=new_version,
        merged_by=user.id,
    ))

    db.add(Activity(
        case_id=branch.case_id,
        user_id=user.id,
        action="branch_merged",
        details=f"Branch {branch.id} merged into draft {draft.id} at version {new_version}",
    ))

    db.commit()

    return {
        "status": "merged",
        "branch_id": branch.id,
        "draft_id": draft.id,
        "draft_version": new_version,
        "merged_branch_version": branch.version,
    }


@app.get("/cases/{case_id}/team")
def get_case_team(
    case_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    require_case_access(case_id, user, db)

    accesses = db.query(CaseAccess).filter_by(case_id=case_id).all()
    team = []

    for access in accesses:
        member = db.query(User).filter_by(id=access.user_id).first()
        if member:
            team.append({
                "id": member.id,
                "name": member.name,
                "email": member.email,
                "role": access.role,
            })

    return team


@app.post("/cases/{case_id}/invites")
def create_case_invitation(case_id: int, data: InvitationCreate,
                           user: User = Depends(current_user),
                           db: Session = Depends(get_db)):
    _, access = require_case_access(case_id, user, db)
    if access.role != "partner":
        raise HTTPException(403, "Only a matter partner can invite team members")
    email = data.email.strip().lower()
    if "@" not in email or data.role not in {"editor", "reviewer"}:
        raise HTTPException(400, "Enter an email and choose editor or reviewer")
    if not 1 <= data.expires_in_hours <= 168:
        raise HTTPException(400, "Invitation expiry must be between 1 and 168 hours")
    raw_token = secrets.token_urlsafe(32)
    invitation = CaseInvitation(
        token_hash=hashlib.sha256(raw_token.encode()).hexdigest(),
        case_id=case_id, email=email, role=data.role, invited_by=user.id,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=data.expires_in_hours),
    )
    db.add(invitation)
    db.commit()
    db.refresh(invitation)
    return {"id": invitation.id, "email": invitation.email, "role": invitation.role,
            "expires_at": invitation.expires_at.isoformat(), "invite_token": raw_token,
            "accept_endpoint": "/invites/accept"}


@app.post("/invites/accept")
def accept_case_invitation(data: InvitationAccept, db: Session = Depends(get_db)):
    if len(data.password) < 8 or not data.name.strip():
        raise HTTPException(400, "Enter your name and a password of at least 8 characters")
    token_hash = hashlib.sha256(data.token.encode()).hexdigest()
    invitation = db.query(CaseInvitation).filter_by(token_hash=token_hash).first()
    if not invitation:
        raise HTTPException(404, "Invitation not found")
    if invitation.used_at:
        raise HTTPException(409, "Invitation has already been used")
    expires_at = invitation.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    if expires_at <= now:
        raise HTTPException(410, "Invitation has expired")
    case = db.query(Case).filter_by(id=invitation.case_id).first()
    if not case:
        raise HTTPException(404, "Matter no longer exists")
    user = db.query(User).filter(User.email == invitation.email).first()
    if user:
        if not verify_password(data.password, user.password_hash):
            raise HTTPException(401, "Sign in with the invited account password")
        membership = db.query(Membership).filter_by(user_id=user.id, firm_id=case.firm_id).first()
        other_membership = db.query(Membership).filter_by(user_id=user.id).first()
        if other_membership and not membership:
            raise HTTPException(403, "An account from another firm cannot accept this invitation")
        if db.query(CaseAccess).filter_by(user_id=user.id, case_id=case.id).first():
            raise HTTPException(409, "This user already has matter access")
        if not membership:
            db.add(Membership(user_id=user.id, firm_id=case.firm_id, role=invitation.role))
    else:
        other_membership = None
        user = User(name=data.name.strip(), email=invitation.email,
                    password_hash=password_hash(data.password), role=invitation.role)
        db.add(user)
        db.flush()
        db.add(Membership(user_id=user.id, firm_id=case.firm_id, role=invitation.role))
    claim = db.execute(update(CaseInvitation).where(
        CaseInvitation.id == invitation.id,
        CaseInvitation.used_at.is_(None),
        CaseInvitation.expires_at > now.replace(tzinfo=None),
    ).values(used_at=now))
    if claim.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Invitation was already claimed or expired")
    db.add(CaseAccess(user_id=user.id, case_id=case.id, role=invitation.role))
    db.add(Activity(case_id=case.id, user_id=invitation.invited_by,
                    action="case_member_invited", details=f"A {invitation.role} accepted an invitation"))
    db.commit()
    return {"accepted": True, "case_id": case.id, "role": invitation.role,
            "email": user.email}


@app.delete("/cases/{case_id}/access/{user_id}")
def revoke_case_access(case_id: int, user_id: int,
                       user: User = Depends(current_user),
                       db: Session = Depends(get_db)):
    _, actor_access = require_case_access(case_id, user, db)
    if actor_access.role != "partner":
        raise HTTPException(403, "Only a matter partner can revoke access")
    target = db.query(CaseAccess).filter_by(case_id=case_id, user_id=user_id).first()
    if not target:
        raise HTTPException(404, "Matter access not found")
    if target.role == "partner":
        remaining = db.query(CaseAccess).filter_by(case_id=case_id, role="partner").count()
        if remaining <= 1:
            raise HTTPException(409, "A matter must retain at least one partner")
    db.delete(target)
    db.add(Activity(case_id=case_id, user_id=user.id, action="case_access_revoked",
                    details="Matter access revoked"))
    db.commit()
    return {"revoked": True, "case_id": case_id, "user_id": user_id}


@app.post("/cases/{case_id}/multi-merges")
def create_multi_merge(case_id: int, data: MultiMergeCreate,
                       user: User = Depends(current_user),
                       db: Session = Depends(get_db)):
    require_case_access(case_id, user, db, write=True)
    if data.left_branch_id == data.right_branch_id:
        raise HTTPException(400, "Choose two different branches")
    left = db.query(Branch).filter_by(id=data.left_branch_id, case_id=case_id).first()
    right = db.query(Branch).filter_by(id=data.right_branch_id, case_id=case_id).first()
    if not left or not right:
        raise HTTPException(404, "Branch not found")
    if left.draft_id != right.draft_id or left.base_version != right.base_version:
        raise HTTPException(409, "Branches must share the same parent draft and base version")
    left_base = db.query(BranchRevision).filter_by(branch_id=left.id, version=1).first()
    right_base = db.query(BranchRevision).filter_by(branch_id=right.id, version=1).first()
    if not left_base or not right_base or left_base.content != right_base.content:
        raise HTTPException(409, "A shared immutable base version is unavailable")
    draft = db.query(Draft).filter_by(id=left.draft_id).first()
    combined, conflicts = three_way_text_merge(
        left_base.content, left.content, right.content, left.name, right.name
    )
    record = MultiMerge(
        case_id=case_id, draft_id=draft.id, left_branch_id=left.id,
        right_branch_id=right.id, left_version=left.version, right_version=right.version,
        base_version=left.base_version, draft_version=draft.version,
        base_content=left_base.content, left_content=left.content,
        right_content=right.content, combined_content=combined,
        conflicts_json=json.dumps(conflicts),
        content_sha256=hashlib.sha256(combined.encode()).hexdigest(),
        status="needs_resolution" if conflicts else "ready_for_approval",
        created_by=user.id,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return serialize_multi_merge(record)


@app.get("/multi-merges/{merge_id}")
def get_multi_merge(merge_id: int, user: User = Depends(current_user),
                    db: Session = Depends(get_db)):
    record = db.query(MultiMerge).filter_by(id=merge_id).first()
    if not record:
        raise HTTPException(404, "Merge preview not found")
    require_case_access(record.case_id, user, db)
    return serialize_multi_merge(record)


@app.put("/multi-merges/{merge_id}/resolve")
def resolve_multi_merge(merge_id: int, data: MultiMergeResolve,
                        user: User = Depends(current_user),
                        db: Session = Depends(get_db)):
    record = db.query(MultiMerge).filter_by(id=merge_id).first()
    if not record:
        raise HTTPException(404, "Merge preview not found")
    require_case_access(record.case_id, user, db, write=True)
    if record.status == "merged":
        raise HTTPException(409, "A completed merge cannot be changed")
    if record.revision != data.expected_revision:
        raise HTTPException(409, {"message": "Merge preview changed.", "current_revision": record.revision,
                                  "combined_content": record.combined_content})
    if "<<<<<<< " in data.combined_content or "=======" in data.combined_content or ">>>>>>> " in data.combined_content:
        raise HTTPException(400, "Remove every conflict marker before approval")
    record.combined_content = data.combined_content
    record.conflicts_json = "[]"
    record.content_sha256 = hashlib.sha256(data.combined_content.encode()).hexdigest()
    record.revision += 1
    record.status = "ready_for_approval"
    record.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(record)
    return serialize_multi_merge(record)


@app.post("/multi-merges/{merge_id}/approve")
def approve_multi_merge(merge_id: int, user: User = Depends(current_user),
                        db: Session = Depends(get_db)):
    record = db.query(MultiMerge).filter_by(id=merge_id).first()
    if not record:
        raise HTTPException(404, "Merge preview not found")
    _, access = require_case_access(record.case_id, user, db)
    if access.role != "partner":
        raise HTTPException(403, "Only a partner can approve a combined merge")
    left = db.query(Branch).filter_by(id=record.left_branch_id).first()
    right = db.query(Branch).filter_by(id=record.right_branch_id).first()
    draft = db.query(Draft).filter_by(id=record.draft_id).first()
    if (record.status != "ready_for_approval" or left.version != record.left_version
            or right.version != record.right_version or draft.version != record.draft_version):
        raise HTTPException(409, "Branches or parent draft changed; create a fresh merge preview")
    current_hash = hashlib.sha256(record.combined_content.encode()).hexdigest()
    approval = MultiMergeApproval(
        merge_id=record.id, user_id=user.id,
        left_version=record.left_version, right_version=record.right_version,
        content_sha256=current_hash, approved_content=record.combined_content,
    )
    db.add(approval)
    db.commit()
    db.refresh(approval)
    return {"status": "approved", "approval_id": approval.id,
            "left_version": approval.left_version, "right_version": approval.right_version,
            "content_sha256": approval.content_sha256}


@app.post("/multi-merges/{merge_id}/merge")
def merge_multi_branch(merge_id: int, user: User = Depends(current_user),
                       db: Session = Depends(get_db)):
    record = db.query(MultiMerge).filter_by(id=merge_id).first()
    if not record:
        raise HTTPException(404, "Merge preview not found")
    _, access = require_case_access(record.case_id, user, db)
    if access.role != "partner":
        raise HTTPException(403, "Only a partner can merge branches")
    previous = db.query(MultiMergeRecord).filter_by(merge_id=merge_id).first()
    if previous:
        return {"status": "already_merged", "draft_version": previous.draft_version_after}
    left = db.query(Branch).filter_by(id=record.left_branch_id).first()
    right = db.query(Branch).filter_by(id=record.right_branch_id).first()
    draft = db.query(Draft).filter_by(id=record.draft_id).first()
    if (record.status != "ready_for_approval" or left.version != record.left_version
            or right.version != record.right_version or draft.version != record.draft_version):
        raise HTTPException(409, "Branches or parent draft changed after preview")
    expected_hash = hashlib.sha256(record.combined_content.encode()).hexdigest()
    approval = db.query(MultiMergeApproval).filter_by(merge_id=merge_id).order_by(
        MultiMergeApproval.id.desc()
    ).first()
    if (not approval or approval.left_version != left.version
            or approval.right_version != right.version
            or approval.content_sha256 != expected_hash
            or approval.approved_content != record.combined_content):
        raise HTTPException(409, "Combined wording needs current partner approval")
    result = db.execute(update(Draft).where(
        Draft.id == draft.id, Draft.version == record.draft_version
    ).values(content=record.combined_content, version=Draft.version + 1,
             updated_by=user.id, updated_at=datetime.now(timezone.utc)))
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Parent draft changed during merge")
    merged_version = record.draft_version + 1
    db.add(MultiMergeRecord(merge_id=record.id, draft_version_after=merged_version,
                            merged_by=user.id, content_sha256=expected_hash))
    record.status = "merged"
    db.add(Activity(case_id=record.case_id, user_id=user.id, action="multi_branch_merged",
                    details=f"Branches {left.id} and {right.id} merged into draft {draft.id} v{merged_version}"))
    db.commit()
    return {"status": "merged", "draft_id": draft.id, "draft_version": merged_version,
            "content_sha256": expected_hash}
