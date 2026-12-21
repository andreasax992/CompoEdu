"""Almacenamiento local (SQLite, biblioteca estándar): proyectos con historial de versiones y plantillas editadas."""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from datetime import datetime
from pathlib import Path


def data_dir() -> Path:
    d = Path(os.environ.get("COMPOEDU_DATA") or (Path.home() / ".compoedu"))
    d.mkdir(parents=True, exist_ok=True)
    return d


def _now() -> str:
    return datetime.now().replace(microsecond=0).isoformat()


class Storage:
    def __init__(self, path: str | Path | None = None):
        self.path = str(path) if path else str(data_dir() / "compoedu.db")
        self._lock = threading.Lock()
        with self._conn() as c:
            c.executescript("""
                CREATE TABLE IF NOT EXISTS projects(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
                    level TEXT, language TEXT, created_at TEXT, updated_at TEXT);
                CREATE TABLE IF NOT EXISTS versions(project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                    version INTEGER NOT NULL, saved_at TEXT, label TEXT, state TEXT NOT NULL, PRIMARY KEY(project_id, version));
                CREATE TABLE IF NOT EXISTS templates(key TEXT PRIMARY KEY, template TEXT NOT NULL);
            """)

    def _conn(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.path)
        c.execute("PRAGMA foreign_keys=ON")
        c.row_factory = sqlite3.Row
        return c

    @staticmethod
    def _meta(state: dict) -> tuple[str | None, str | None]:
        req = state.get("request") if isinstance(state, dict) else None
        req = req if isinstance(req, dict) else {}
        return req.get("level"), req.get("language")

    # -- proyectos ----------------------------------------------------------
    def list_projects(self) -> list[dict]:
        with self._lock, self._conn() as c:
            rows = c.execute("""SELECT p.id, p.name, p.level, p.language, p.updated_at,
                (SELECT COUNT(*) FROM versions v WHERE v.project_id=p.id) AS versions
                FROM projects p ORDER BY p.updated_at DESC, p.id DESC""").fetchall()
        return [dict(r) for r in rows]

    def create_project(self, name: str, state: dict, label: str | None = None) -> dict:
        level, lang = self._meta(state)
        with self._lock, self._conn() as c:
            now = _now()
            pid = c.execute("INSERT INTO projects(name,level,language,created_at,updated_at) VALUES(?,?,?,?,?)",
                            (name, level, lang, now, now)).lastrowid
            c.execute("INSERT INTO versions VALUES(?,?,?,?,?)", (pid, 1, now, label or "Versión inicial", json.dumps(state)))
        return {"id": pid, "version": 1}

    def get_project(self, pid: int) -> dict | None:
        with self._lock, self._conn() as c:
            p = c.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
            if not p:
                return None
            vs = c.execute("SELECT version,saved_at,label FROM versions WHERE project_id=? ORDER BY version", (pid,)).fetchall()
            last = c.execute("SELECT state FROM versions WHERE project_id=? ORDER BY version DESC LIMIT 1", (pid,)).fetchone()
        return {"id": p["id"], "name": p["name"], "state": json.loads(last["state"]), "versions": [dict(v) for v in vs]}

    def save_version(self, pid: int, state: dict, name: str | None = None, label: str | None = None) -> dict | None:
        level, lang = self._meta(state)
        with self._lock, self._conn() as c:
            if not c.execute("SELECT 1 FROM projects WHERE id=?", (pid,)).fetchone():
                return None
            n = c.execute("SELECT COALESCE(MAX(version),0)+1 FROM versions WHERE project_id=?", (pid,)).fetchone()[0]
            now = _now()
            c.execute("INSERT INTO versions VALUES(?,?,?,?,?)", (pid, n, now, label or f"Versión {n}", json.dumps(state)))
            c.execute("UPDATE projects SET updated_at=?, level=COALESCE(?,level), language=COALESCE(?,language), name=COALESCE(?,name) WHERE id=?",
                      (now, level, lang, name, pid))
        return {"id": pid, "version": n}

    def get_version(self, pid: int, n: int) -> dict | None:
        with self._lock, self._conn() as c:
            r = c.execute("SELECT version,saved_at,label,state FROM versions WHERE project_id=? AND version=?", (pid, n)).fetchone()
        return None if not r else {"version": r["version"], "saved_at": r["saved_at"], "label": r["label"], "state": json.loads(r["state"])}

    def delete_project(self, pid: int) -> bool:
        with self._lock, self._conn() as c:
            return c.execute("DELETE FROM projects WHERE id=?", (pid,)).rowcount > 0

    # -- plantillas editadas -----------------------------------------------------
    def user_templates(self) -> dict[str, dict]:
        with self._lock, self._conn() as c:
            return {r["key"]: json.loads(r["template"]) for r in c.execute("SELECT key,template FROM templates")}

    def put_template(self, key: str, template: dict) -> None:
        with self._lock, self._conn() as c:
            c.execute("INSERT INTO templates VALUES(?,?) ON CONFLICT(key) DO UPDATE SET template=excluded.template", (key, json.dumps(template)))

    def delete_template(self, key: str) -> None:
        with self._lock, self._conn() as c:
            c.execute("DELETE FROM templates WHERE key=?", (key,))
