# -*- coding: utf-8 -*-
"""SQLite 数据层：站点、分类、设置、访问记录。纯标准库实现。"""
import json
import os
import sqlite3
import threading
import time
from datetime import datetime
from urllib.parse import quote

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "hub.db")

# 由 server.py 在启动时按实际监听端口覆盖，用于生成文件夹站点的托管地址
HUB_PORT = 8787

_lock = threading.RLock()
_conn = None

SITE_FIELDS = (
    "name", "url", "local_path", "category", "tags", "icon", "color",
    "description", "launch_cmd", "launch_cwd", "port", "auto_start",
    "sort_order", "pinned", "status", "latency_ms", "last_checked",
    "last_status_text", "pid", "visits", "mode", "entry",
    "run_mode", "root_path", "stop_mode", "stop_cmd",
    "vault",  # 虚拟字段：实际存 vault_data (JSON)
)

VAULT_LINK_FIELDS = ("name", "url", "note")
VAULT_ACCOUNT_FIELDS = ("name", "username", "password", "note")


def clean_vault(v):
    """规范化分组卡片备忘录数据：{"links":[], "accounts":[], "memo":""}。"""
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except Exception:
            v = {}
    if not isinstance(v, dict):
        v = {}
    out = {"links": [], "accounts": [], "memo": str(v.get("memo") or "")}
    src_links = v.get("links")
    src_accounts = v.get("accounts")
    if isinstance(src_links, list):
        for it in src_links:
            if isinstance(it, dict):
                out["links"].append({k: str(it.get(k) or "") for k in VAULT_LINK_FIELDS})
    if isinstance(src_accounts, list):
        for it in src_accounts:
            if isinstance(it, dict):
                out["accounts"].append({k: str(it.get(k) or "") for k in VAULT_ACCOUNT_FIELDS})
    return out


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def conn():
    global _conn
    if _conn is None:
        os.makedirs(DATA_DIR, exist_ok=True)
        _conn = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=10)
        _conn.row_factory = sqlite3.Row
        _conn.execute("PRAGMA journal_mode=WAL")
        _conn.execute("PRAGMA foreign_keys=ON")
    return _conn


def init_db():
    with _lock:
        c = conn()
        c.executescript("""
        CREATE TABLE IF NOT EXISTS sites (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            url TEXT NOT NULL DEFAULT '',
            local_path TEXT NOT NULL DEFAULT '',
            category TEXT NOT NULL DEFAULT '',
            tags TEXT NOT NULL DEFAULT '[]',
            icon TEXT NOT NULL DEFAULT '',
            color TEXT NOT NULL DEFAULT '',
            description TEXT NOT NULL DEFAULT '',
            launch_cmd TEXT NOT NULL DEFAULT '',
            launch_cwd TEXT NOT NULL DEFAULT '',
            port INTEGER,
            auto_start INTEGER NOT NULL DEFAULT 0,
            sort_order INTEGER NOT NULL DEFAULT 0,
            pinned INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'unknown',
            latency_ms INTEGER,
            last_checked TEXT,
            last_status_text TEXT NOT NULL DEFAULT '',
            pid INTEGER,
            visits INTEGER NOT NULL DEFAULT 0,
            mode TEXT NOT NULL DEFAULT 'url',
            entry TEXT NOT NULL DEFAULT 'index.html',
            run_mode TEXT NOT NULL DEFAULT 'background',
            root_path TEXT NOT NULL DEFAULT '',
            stop_mode TEXT NOT NULL DEFAULT 'kill',
            stop_cmd TEXT NOT NULL DEFAULT '',
            vault_data TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            color TEXT NOT NULL DEFAULT '',
            sort_order INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS visits (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            site_id INTEGER NOT NULL,
            visited_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_visits_site ON visits(site_id);
        """)
        # 兼容旧数据库：增量添加新列，不重建表
        cols = {r["name"] for r in c.execute("PRAGMA table_info(sites)")}
        if "mode" not in cols:
            c.execute("ALTER TABLE sites ADD COLUMN mode TEXT NOT NULL DEFAULT 'url'")
        if "entry" not in cols:
            c.execute("ALTER TABLE sites ADD COLUMN entry TEXT NOT NULL DEFAULT 'index.html'")
        for col, ddl in (
            ("run_mode", "TEXT NOT NULL DEFAULT 'background'"),
            ("root_path", "TEXT NOT NULL DEFAULT ''"),
            ("stop_mode", "TEXT NOT NULL DEFAULT 'kill'"),
            ("stop_cmd", "TEXT NOT NULL DEFAULT ''"),
            ("vault_data", "TEXT NOT NULL DEFAULT ''"),
        ):
            if col not in cols:
                c.execute("ALTER TABLE sites ADD COLUMN %s %s" % (col, ddl))
        c.commit()
        defaults = {
            "probe_interval": "60",
            "probe_timeout": "2",
            "hub_port": "8787",
            "theme": "light",
            "auto_check": "1",
            "tools_root": r"D:\WorkSpace\dev-tools",
        }
        for k, v in defaults.items():
            c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)", (k, v))
        c.commit()


def _row(r):
    if r is None:
        return None
    d = dict(r)
    d["tags"] = json.loads(d.get("tags") or "[]")
    d["auto_start"] = bool(d["auto_start"])
    d["pinned"] = bool(d["pinned"])
    mode = d.get("mode") or "url"
    entry = (d.get("entry") or "index.html").lstrip("/\\")
    if mode == "folder":
        d["resolved_url"] = "http://127.0.0.1:%s/s/%s/%s" % (
            HUB_PORT, d["id"], quote(entry.replace("\\", "/")))
    elif mode == "file":
        p = os.path.abspath(os.path.join(d.get("local_path") or "", entry))
        d["resolved_url"] = "file:///" + quote(p.replace("\\", "/"), safe="/:")
    elif mode == "vault":
        d["resolved_url"] = ""
    else:
        u = (d.get("url") or "").strip()
        d["resolved_url"] = u if "://" in u else ("http://" + u if u else "")
    d["vault"] = clean_vault(d.pop("vault_data", ""))
    return d


def list_sites():
    with _lock:
        rows = conn().execute(
            "SELECT * FROM sites ORDER BY pinned DESC, sort_order ASC, id ASC"
        ).fetchall()
    return [_row(r) for r in rows]


def get_site(site_id):
    with _lock:
        r = conn().execute("SELECT * FROM sites WHERE id=?", (site_id,)).fetchone()
    return _row(r)


def _clean(data, existing=None):
    out = {}
    base = existing or {}
    for f in SITE_FIELDS:
        if f in data:
            v = data[f]
            if f == "vault":
                out["vault_data"] = json.dumps(clean_vault(v), ensure_ascii=False)
                continue
            if f == "tags":
                v = json.dumps(v if isinstance(v, list) else [], ensure_ascii=False)
            elif f in ("auto_start", "pinned"):
                v = 1 if v else 0
            elif f in ("port", "sort_order", "pid", "latency_ms", "visits"):
                v = int(v) if v not in (None, "") else None
            out[f] = v
    return out


def create_site(data):
    if not (data.get("name") or "").strip():
        raise ValueError("站点名称不能为空")
    with _lock:
        c = conn()
        fields = _clean(data)
        fields.setdefault("name", "未命名站点")
        fields["created_at"] = _now()
        fields["updated_at"] = _now()
        if "sort_order" not in fields or fields["sort_order"] is None:
            fields["sort_order"] = c.execute("SELECT COALESCE(MAX(sort_order),0)+1 FROM sites").fetchone()[0]
        keys = list(fields)
        sql = "INSERT INTO sites(%s) VALUES(%s)" % (
            ",".join(keys), ",".join("?" for _ in keys)
        )
        cur = c.execute(sql, [fields[k] for k in keys])
        c.commit()
        return get_site(cur.lastrowid)


def update_site(site_id, data):
    with _lock:
        c = conn()
        existing = get_site(site_id)
        if not existing:
            return None
        fields = _clean(data, existing)
        fields["updated_at"] = _now()
        if fields:
            c.execute(
                "UPDATE sites SET %s WHERE id=?" % ",".join("%s=?" % k for k in fields),
                list(fields.values()) + [site_id],
            )
            c.commit()
        return get_site(site_id)


def delete_site(site_id):
    with _lock:
        c = conn()
        c.execute("DELETE FROM visits WHERE site_id=?", (site_id,))
        cur = c.execute("DELETE FROM sites WHERE id=?", (site_id,))
        c.commit()
        return cur.rowcount > 0


def patch_runtime(site_id, **kw):
    """更新探测/进程等运行时字段，不触碰 updated_at。"""
    allowed = {"status", "latency_ms", "last_checked", "last_status_text", "pid"}
    fields = {k: v for k, v in kw.items() if k in allowed}
    if not fields:
        return
    with _lock:
        c = conn()
        c.execute(
            "UPDATE sites SET %s WHERE id=?" % ",".join("%s=?" % k for k in fields),
            list(fields.values()) + [site_id],
        )
        c.commit()


def record_visit(site_id):
    with _lock:
        c = conn()
        c.execute("UPDATE sites SET visits=visits+1 WHERE id=?", (site_id,))
        c.execute("INSERT INTO visits(site_id,visited_at) VALUES(?,?)", (site_id, _now()))
        c.commit()


def list_categories():
    with _lock:
        return [dict(r) for r in conn().execute(
            "SELECT * FROM categories ORDER BY sort_order,id"
        ).fetchall()]


def create_category(name, color=""):
    with _lock:
        c = conn()
        try:
            cur = c.execute(
                "INSERT INTO categories(name,color,sort_order) VALUES(?,?,?)",
                (name, color, c.execute("SELECT COALESCE(MAX(sort_order),0)+1 FROM categories").fetchone()[0]),
            )
            c.commit()
            return {"id": cur.lastrowid, "name": name, "color": color}
        except sqlite3.IntegrityError:
            return None


def delete_category(cid):
    with _lock:
        c = conn()
        row = c.execute("SELECT name FROM categories WHERE id=?", (cid,)).fetchone()
        if row:
            c.execute("UPDATE sites SET category='' WHERE category=?", (row["name"],))
        c.execute("DELETE FROM categories WHERE id=?", (cid,))
        c.commit()
        return row is not None


def get_settings():
    with _lock:
        return {r["key"]: r["value"] for r in conn().execute("SELECT * FROM settings")}


def set_settings(data):
    with _lock:
        c = conn()
        for k, v in data.items():
            c.execute(
                "INSERT INTO settings(key,value) VALUES(?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (str(k), str(v)),
            )
        c.commit()
    return get_settings()


def export_all():
    return {
        "version": 1,
        "exported_at": _now(),
        "sites": list_sites(),
        "categories": list_categories(),
        "settings": get_settings(),
    }


def import_all(payload, merge=True):
    """导入备份。merge=True 按 name 去重更新，False 清空后导入。"""
    added, updated = 0, 0
    with _lock:
        if not merge:
            conn().execute("DELETE FROM visits")
            conn().execute("DELETE FROM sites")
            conn().execute("DELETE FROM categories")
            conn().commit()
    for cat in payload.get("categories", []):
        create_category(cat.get("name", ""), cat.get("color", ""))
    for s in payload.get("sites", []):
        s = dict(s)
        s.pop("id", None)
        for k in ("status", "latency_ms", "last_checked", "last_status_text", "pid",
                  "created_at", "updated_at"):
            s.pop(k, None)
        existing = None
        if merge:
            existing = next((x for x in list_sites() if x["name"] == s.get("name")), None)
        if existing:
            update_site(existing["id"], s)
            updated += 1
        else:
            create_site(s)
            added += 1
    if payload.get("settings"):
        set_settings(payload["settings"])
    return {"added": added, "updated": updated}


def stats():
    sites = list_sites()
    return {
        "total": len(sites),
        "online": sum(1 for s in sites if s["status"] == "online"),
        "offline": sum(1 for s in sites if s["status"] == "offline"),
        "running": sum(1 for s in sites if s["pid"]),
        "hosted": sum(1 for s in sites if (s.get("mode") or "url") == "folder"),
        "local": sum(1 for s in sites if (s.get("mode") or "url") == "file"),
        "vaults": sum(1 for s in sites if (s.get("mode") or "url") == "vault"),
        "vault_links": sum(len(s["vault"]["links"]) for s in sites if (s.get("mode") or "url") == "vault"),
        "vault_accounts": sum(len(s["vault"]["accounts"]) for s in sites if (s.get("mode") or "url") == "vault"),
        "categories": len(set(s["category"] for s in sites if s["category"])) ,
        "checked_at": _now() if sites else None,
    }
