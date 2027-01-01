"""Squad Titan website and small local project workspace API.

Set SQUAD_ADMIN_PASSWORD and SQUAD_MEMBER_PASSWORD before starting. The
workspace uses SQLite by default and stores its data in squad_titan.sqlite3.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import sqlite3
import time
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent
ON_VERCEL = os.getenv("VERCEL") == "1"
DEFAULT_DATA_DIR = Path("/tmp/squad-titan") if ON_VERCEL else ROOT
DATA_DIR = Path(os.getenv("SQUAD_DATA_DIR", str(DEFAULT_DATA_DIR)))
DB_PATH = Path(os.getenv("SQUAD_DB_PATH", str(DATA_DIR / "squad_titan.sqlite3")))
DOCS_DIR = Path(os.getenv("SQUAD_DOCUMENTS_DIR", str(DATA_DIR / "project_documents")))
MAX_UPLOAD = 12 * 1024 * 1024
ALLOWED_EXTENSIONS = {".pdf", ".pptx", ".docx", ".txt", ".png", ".jpg", ".jpeg"}
STAGES = [
    ("Problem Identification", "Describe the sand transfer problem and who experiences it."),
    ("Research & Planning", "Explore user needs and define what the concept should address."),
    ("Product Design", "Shape the handheld form and proposed airflow direction."),
    ("Component Selection", "Review the components shown in the product concept."),
    ("Prototype Development", "Build a prototype to make the idea tangible."),
    ("Testing & Validation", "Evaluate performance and safety before making product claims."),
    ("Final Presentation", "Share the concept, decisions and what was learned."),
]

app = FastAPI(title="Squad Titan Workspace API", version="1.0.0")
TOKENS: dict[str, tuple[str, float]] = {}


def connect() -> sqlite3.Connection:
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS members (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL, title TEXT NOT NULL DEFAULT '',
            strengths TEXT NOT NULL DEFAULT '', learning TEXT NOT NULL DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL, category TEXT NOT NULL DEFAULT '',
            description TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'In Progress'
        );
        CREATE TABLE IF NOT EXISTS stages (
            id INTEGER PRIMARY KEY, title TEXT NOT NULL, description TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Not Started', notes TEXT NOT NULL DEFAULT '',
            CHECK(status IN ('Not Started','In Progress','Completed'))
        );
        CREATE TABLE IF NOT EXISTS documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            original_name TEXT NOT NULL, stored_name TEXT NOT NULL UNIQUE,
            uploaded_by TEXT NOT NULL, uploaded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS contributions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            member_name TEXT NOT NULL, note TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        """)
        if db.execute("SELECT COUNT(*) FROM members").fetchone()[0] == 0:
            db.executemany("INSERT INTO members(name,title,strengths,learning) VALUES(?,?,?,?)", [
                ("Rithanya", "Team Lead", "Leadership and team coordination; Clear communication; Takes responsibility", "Build a successful career in IT; Keep sharpening technical & professional skills; Become financially independent"),
                ("Muthu Pandi", "Builder & Problem Solver", "Never gives up easily; Stays actively engaged with the problem; Keeps trying until a solution is found", "Become a software developer; Solve problems and build applications; Continue exploring technology"),
                ("Ramakrishnan", "Quick Study & Connector", "Understands things quickly; Communicates ideas clearly", "Build a good career in IT; Continue learning and growing; Build a successful career"),
                ("Annalakshmi", "Creative & Coordinator", "Leadership and team coordination; Clear communication; Takes responsibility", "Get a good job in IT; Continue learning and growing; Build a successful career"),
                ("Pugal", "Communicator & Bridge Builder", "Comfortable speaking in a group; Bridges gaps between teammates; Stays calm under pressure", "Build a dream career in IT; Experience working with different teams; Live a happy and successful life"),
            ])
        if db.execute("SELECT COUNT(*) FROM projects").fetchone()[0] == 0:
            db.executemany("INSERT INTO projects(title,category,description,status) VALUES(?,?,?,?)", [
                ("Squad workspace", "Team collaboration", "A team hub for strengths, stories and shared progress.", "In Progress"),
                ("SandAway", "Product innovation", "A portable beach sand removal blower concept.", "In Progress"),
                ("Career atlas", "People and operations", "Seven career explorations and the teams they connect.", "In Progress"),
            ])
        if db.execute("SELECT COUNT(*) FROM stages").fetchone()[0] == 0:
            db.executemany("INSERT INTO stages(id,title,description) VALUES(?,?,?)", [(i + 1, *stage) for i, stage in enumerate(STAGES)])


@app.on_event("startup")
def startup() -> None:
    initialize()


def row_dict(row: sqlite3.Row) -> dict:
    return dict(row)


class LoginBody(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=256)


class MemberBody(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    title: str = Field(default="", max_length=120)
    strengths: str = Field(default="", max_length=1600)
    learning: str = Field(default="", max_length=1600)


class ProjectBody(BaseModel):
    title: str = Field(min_length=1, max_length=140)
    category: str = Field(default="", max_length=120)
    description: str = Field(default="", max_length=2400)
    status: str = Field(default="In Progress", pattern="^(Not Started|In Progress|Completed)$")


class StageBody(BaseModel):
    status: str = Field(pattern="^(Not Started|In Progress|Completed)$")
    notes: str = Field(default="", max_length=2400)


class ContributionBody(BaseModel):
    note: str = Field(min_length=2, max_length=1200)


def current_user(authorization: Annotated[str | None, Header()] = None) -> str:
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token or token not in TOKENS:
        raise HTTPException(401, "Sign in to use the workspace.")
    role, expires = TOKENS[token]
    if expires < time.time():
        TOKENS.pop(token, None)
        raise HTTPException(401, "Your session expired. Sign in again.")
    return role


def require_admin(role: Annotated[str, Depends(current_user)]) -> str:
    if role != "admin":
        raise HTTPException(403, "This action is for admins.")
    return role


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/api/login")
def login(body: LoginBody) -> dict:
    admin_password = os.getenv("SQUAD_ADMIN_PASSWORD", "")
    member_password = os.getenv("SQUAD_MEMBER_PASSWORD", "")
    matches: list[str] = []
    if admin_password and body.username == "admin" and hmac.compare_digest(body.password, admin_password):
        matches.append("admin")
    if member_password and body.username == "member" and hmac.compare_digest(body.password, member_password):
        matches.append("member")
    if len(matches) != 1:
        raise HTTPException(401, "Sign-in details are not valid or credentials are not configured.")
    token = secrets.token_urlsafe(36)
    TOKENS[token] = (matches[0], time.time() + 8 * 60 * 60)
    return {"token": token, "role": matches[0]}


@app.get("/api/members")
def list_members() -> list[dict]:
    with connect() as db:
        return [row_dict(row) for row in db.execute("SELECT * FROM members ORDER BY id")]


@app.post("/api/members")
def create_member(body: MemberBody, _: Annotated[str, Depends(require_admin)]) -> dict:
    with connect() as db:
        cursor = db.execute("INSERT INTO members(name,title,strengths,learning) VALUES(?,?,?,?)", tuple(body.model_dump().values()))
        return row_dict(db.execute("SELECT * FROM members WHERE id=?", (cursor.lastrowid,)).fetchone())


@app.put("/api/members/{member_id}")
def update_member(member_id: int, body: MemberBody, _: Annotated[str, Depends(require_admin)]) -> dict:
    with connect() as db:
        cursor = db.execute("UPDATE members SET name=?,title=?,strengths=?,learning=? WHERE id=?", (*tuple(body.model_dump().values()), member_id))
        if cursor.rowcount == 0:
            raise HTTPException(404, "Member not found.")
        return row_dict(db.execute("SELECT * FROM members WHERE id=?", (member_id,)).fetchone())


@app.delete("/api/members/{member_id}")
def delete_member(member_id: int, _: Annotated[str, Depends(require_admin)]) -> dict:
    with connect() as db:
        cursor = db.execute("DELETE FROM members WHERE id=?", (member_id,))
        if cursor.rowcount == 0:
            raise HTTPException(404, "Member not found.")
        return {"deleted": member_id}


@app.get("/api/projects")
def list_projects() -> list[dict]:
    with connect() as db:
        return [row_dict(row) for row in db.execute("SELECT * FROM projects ORDER BY id")]


@app.post("/api/projects")
def create_project(body: ProjectBody, _: Annotated[str, Depends(require_admin)]) -> dict:
    with connect() as db:
        cursor = db.execute("INSERT INTO projects(title,category,description,status) VALUES(?,?,?,?)", tuple(body.model_dump().values()))
        return row_dict(db.execute("SELECT * FROM projects WHERE id=?", (cursor.lastrowid,)).fetchone())


@app.put("/api/projects/{project_id}")
def update_project(project_id: int, body: ProjectBody, _: Annotated[str, Depends(require_admin)]) -> dict:
    with connect() as db:
        cursor = db.execute("UPDATE projects SET title=?,category=?,description=?,status=? WHERE id=?", (*tuple(body.model_dump().values()), project_id))
        if cursor.rowcount == 0:
            raise HTTPException(404, "Project not found.")
        return row_dict(db.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone())


@app.delete("/api/projects/{project_id}")
def delete_project(project_id: int, _: Annotated[str, Depends(require_admin)]) -> dict:
    with connect() as db:
        cursor = db.execute("DELETE FROM projects WHERE id=?", (project_id,))
        if cursor.rowcount == 0:
            raise HTTPException(404, "Project not found.")
        return {"deleted": project_id}


@app.get("/api/stages")
def list_stages() -> list[dict]:
    with connect() as db:
        return [row_dict(row) for row in db.execute("SELECT * FROM stages ORDER BY id")]


@app.put("/api/stages/{stage_id}")
def update_stage(stage_id: int, body: StageBody, _: Annotated[str, Depends(require_admin)]) -> dict:
    with connect() as db:
        cursor = db.execute("UPDATE stages SET status=?,notes=? WHERE id=?", (body.status, body.notes, stage_id))
        if cursor.rowcount == 0:
            raise HTTPException(404, "Stage not found.")
        return row_dict(db.execute("SELECT * FROM stages WHERE id=?", (stage_id,)).fetchone())


@app.post("/api/contributions")
def add_contribution(body: ContributionBody, role: Annotated[str, Depends(current_user)]) -> dict:
    member = "Admin" if role == "admin" else "Squad Member"
    with connect() as db:
        cursor = db.execute("INSERT INTO contributions(member_name,note) VALUES(?,?)", (member, body.note.strip()))
        return row_dict(db.execute("SELECT * FROM contributions WHERE id=?", (cursor.lastrowid,)).fetchone())


@app.get("/api/contributions")
def list_contributions(_: Annotated[str, Depends(current_user)]) -> list[dict]:
    with connect() as db:
        return [row_dict(row) for row in db.execute("SELECT * FROM contributions ORDER BY id DESC LIMIT 100")]


@app.get("/api/documents")
def list_documents(_: Annotated[str, Depends(current_user)]) -> list[dict]:
    with connect() as db:
        return [row_dict(row) for row in db.execute("SELECT id,original_name,uploaded_by,uploaded_at FROM documents ORDER BY id DESC")]


@app.post("/api/documents")
async def upload_document(file: UploadFile = File(...), role: str = Depends(current_user)) -> dict:
    original = Path(file.filename or "").name
    if not original or Path(original).suffix.lower() not in ALLOWED_EXTENSIONS:
        raise HTTPException(415, "Upload a PDF, PPTX, DOCX, TXT, PNG or JPG file.")
    data = await file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "Files must be 12 MB or smaller.")
    stored = secrets.token_hex(20) + Path(original).suffix.lower()
    (DOCS_DIR / stored).write_bytes(data)
    with connect() as db:
        cursor = db.execute("INSERT INTO documents(original_name,stored_name,uploaded_by) VALUES(?,?,?)", (original, stored, role))
        return row_dict(db.execute("SELECT id,original_name,uploaded_by,uploaded_at FROM documents WHERE id=?", (cursor.lastrowid,)).fetchone())


@app.get("/api/documents/{document_id}")
def download_document(document_id: int, _: Annotated[str, Depends(current_user)]) -> FileResponse:
    with connect() as db:
        document = db.execute("SELECT original_name,stored_name FROM documents WHERE id=?", (document_id,)).fetchone()
    if not document:
        raise HTTPException(404, "Document not found.")
    path = DOCS_DIR / document["stored_name"]
    if not path.is_file():
        raise HTTPException(404, "Document file is missing.")
    return FileResponse(path, filename=document["original_name"])


@app.delete("/api/documents/{document_id}")
def delete_document(document_id: int, _: Annotated[str, Depends(require_admin)]) -> dict:
    with connect() as db:
        document = db.execute("SELECT stored_name FROM documents WHERE id=?", (document_id,)).fetchone()
        if not document:
            raise HTTPException(404, "Document not found.")
        db.execute("DELETE FROM documents WHERE id=?", (document_id,))
    path = DOCS_DIR / document["stored_name"]
    if path.is_file():
        path.unlink()
    return {"deleted": document_id}


@app.get("/workspace")
def workspace() -> FileResponse:
    return FileResponse(ROOT / "workspace.html")


@app.get("/")
def home() -> FileResponse:
    return FileResponse(ROOT / "index.html")


app.mount("/assets", StaticFiles(directory=ROOT / "assets"), name="assets")
