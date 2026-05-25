from __future__ import annotations

import shutil

import uuid

from pathlib import Path

from typing import Any, Dict

from fastapi import FastAPI, File, Form, HTTPException, UploadFile

from fastapi.responses import FileResponse, HTMLResponse

from fastapi.staticfiles import StaticFiles

from . import core

from .db import get_history, get_setting, init_db, list_history, list_rules, save_history, set_setting

BASE_DIR = Path(__file__).resolve().parents[1]

STATIC_DIR = BASE_DIR / "app" / "static"

UPLOAD_DIR = BASE_DIR / "data" / "uploads"

TABLES_DIR = BASE_DIR / "data" / "tables"

app = FastAPI(title="Conferência Tributária", version="1.0.0")

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

JOBS: Dict[str, Dict[str, Any]] = {}

@app.on_event("startup")

def startup() -> None:

    init_db()

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

    TABLES_DIR.mkdir(parents=True, exist_ok=True)

@app.get("/", response_class=HTMLResponse)

def index() -> FileResponse:

    return FileResponse(STATIC_DIR / "index.html")

def _save_upload(upload: UploadFile, folder: Path) -> Path:

    suffix = Path(upload.filename or "arquivo").suffix

    safe_name = f"{uuid.uuid4().hex}{suffix}"

    path = folder / safe_name

    with path.open("wb") as f:

        shutil.copyfileobj(upload.file, f)

    return path

def _user_payload(employee_name: str) -> Dict[str, Any]:

    name = (employee_name or "").strip() or "Não informado"

    return {"id": None, "name": name, "username": name, "role": "operador"}

@app.get("/api/me")

def me():

    table = get_setting("tax_table", None)

    return {"tax_table": table, "needs_setup": table is None}

@app.post("/api/tabela-tributaria")

def salvar_tabela_tributaria(

    tabelas: UploadFile = File(...),

    employee_name: str = Form("Não informado"),

):

    suffix = Path(tabelas.filename or "tabelas.txt").suffix or ".txt"

    dest = TABLES_DIR / f"tabela_tributaria_atual{suffix}"

    with dest.open("wb") as f:

        shutil.copyfileobj(tabelas.file, f)

    user = _user_payload(employee_name)

    info = {

        "filename": tabelas.filename or dest.name,

        "path": str(dest),

        "uploaded_by": user["name"],

    }

    set_setting("tax_table", info)

    return {"ok": True, "tax_table": info}

@app.get("/api/tabela-tributaria")

def tabela_tributaria():

    return {"tax_table": get_setting("tax_table", None)}

def _table_path() -> Path:

    info = get_setting("tax_table", None)

    if not info or not info.get("path"):

        raise HTTPException(status_code=400, detail="Nenhuma tabela tributária interna cadastrada.")

    path = Path(info["path"])

    if not path.exists():

        raise HTTPException(status_code=400, detail="Arquivo interno de tabela tributária não encontrado. Importe novamente.")

    return path

@app.post("/api/processar")

def processar(

    xml: UploadFile = File(...),

    erp: UploadFile = File(...),

    classificacao: str = Form("VAREJO/ATACADO"),

    employee_name: str = Form("Não informado"),

):

    folder = UPLOAD_DIR / uuid.uuid4().hex

    folder.mkdir(parents=True, exist_ok=True)

    xml_path = _save_upload(xml, folder)

    erp_path = _save_upload(erp, folder)

    tables_path = _table_path()

    user = _user_payload(employee_name)

    try:

        summary, ui_rows, result_rows = core.process_files(str(xml_path), str(erp_path), str(tables_path), prefer_class=classificacao)

        payload = core.compact_results(summary, ui_rows, result_rows)

        job_id = uuid.uuid4().hex

        payload["job_id"] = job_id

        payload["files"] = {"xml": xml.filename, "erp": erp.filename, "tabelas": get_setting("tax_table", {}).get("filename", "Tabela interna")}

        payload["user"] = user

        JOBS[job_id] = payload

        history_id = save_history(xml.filename or "", erp.filename or "", payload["files"]["tabelas"], summary, payload, user)

        payload["history_id"] = history_id

        return payload

    except Exception as exc:

        raise HTTPException(status_code=500, detail=str(exc)) from exc

@app.get("/api/historico")

def historico():

    return {"history": list_history(80)}

@app.get("/api/historico/{history_id}")

def abrir_historico(history_id: int):

    item = get_history(history_id)

    if not item:

        raise HTTPException(status_code=404, detail="Histórico não encontrado.")

    return item

@app.get("/api/aprendizados")

def aprendizados():

    return {"rules": list_rules()}

@app.get("/api/health")

def health():

    return {"status": "ok", "version": "5.3.1"}
