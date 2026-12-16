# -*- coding: utf-8 -*-
"""LocalFavorites 数据层：收藏分组 + 单条收藏（网址 / 账号 / 备忘录）。

与 LocalHub 的 sites 表完全隔离，只共用同一个 SQLite 连接与锁。
"""
import json
import sqlite3
from datetime import datetime

import db

GROUP_FIELDS = ("name", "icon", "color", "description", "sort_order")
ITEM_FIELDS = (
    "group_id", "name", "url", "username", "password", "account_note",
    "memo", "icon", "color", "tags", "description", "pinned", "sort_order",
)


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def init():
    """在启动时创建 LocalFavorites 的两张表（幂等）。"""
    with db._lock:
        c = db.conn()
        c.executescript("""
        CREATE TABLE IF NOT EXISTS fav_groups (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            icon TEXT NOT NULL DEFAULT '',
            color TEXT NOT NULL DEFAULT '',
            description TEXT NOT NULL DEFAULT '',
            sort_order INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS favorites (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            group_id INTEGER,
            name TEXT NOT NULL,
            url TEXT NOT NULL DEFAULT '',
            username TEXT NOT NULL DEFAULT '',
            password TEXT NOT NULL DEFAULT '',
            account_note TEXT NOT NULL DEFAULT '',
            memo TEXT NOT NULL DEFAULT '',
            icon TEXT NOT NULL DEFAULT '',
            color TEXT NOT NULL DEFAULT '',
            tags TEXT NOT NULL DEFAULT '[]',
            description TEXT NOT NULL DEFAULT '',
            pinned INTEGER NOT NULL DEFAULT 0,
            sort_order INTEGER NOT NULL DEFAULT 0,
            visits INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_fav_group ON favorites(group_id);
        """)
        c.commit()


def _group_row(r):
    d = dict(r)
    d["count"] = d.pop("item_count", 0)
    return d


def list_groups():
    with db._lock:
        rows = db.conn().execute("""
            SELECT g.*, (SELECT COUNT(*) FROM favorites f WHERE f.group_id=g.id) AS item_count
            FROM fav_groups g ORDER BY g.sort_order, g.id
        """).fetchall()
    return [_group_row(r) for r in rows]


def get_group(gid):
    with db._lock:
        r = db.conn().execute("""
            SELECT g.*, (SELECT COUNT(*) FROM favorites f WHERE f.group_id=g.id) AS item_count
            FROM fav_groups g WHERE g.id=?
        """, (gid,)).fetchone()
    return _group_row(r)


def _clean(data, fields):
    out = {}
    for f in fields:
        if f not in data:
            continue
        v = data[f]
        if f == "tags":
            v = json.dumps(v if isinstance(v, list) else [], ensure_ascii=False)
        elif f in ("pinned",):
            v = 1 if v else 0
        elif f in ("sort_order", "group_id"):
            v = int(v) if v not in (None, "") else None
        out[f] = v
    return out


def create_group(data):
    name = (data.get("name") or "").strip()
    if not name:
        raise ValueError("分组名称不能为空")
    with db._lock:
        c = db.conn()
        fields = _clean(data, GROUP_FIELDS)
        fields["name"] = name
        fields.setdefault("sort_order", None)
        if fields["sort_order"] is None:
            fields["sort_order"] = c.execute(
                "SELECT COALESCE(MAX(sort_order),0)+1 FROM fav_groups").fetchone()[0]
        fields["created_at"] = _now()
        fields["updated_at"] = _now()
        keys = list(fields)
        try:
            cur = c.execute("INSERT INTO fav_groups(%s) VALUES(%s)" % (
                ",".join(keys), ",".join("?" for _ in keys)), [fields[k] for k in keys])
        except sqlite3.IntegrityError:
            raise ValueError("分组名称已存在: %s" % name)
        c.commit()
        return get_group(cur.lastrowid)


def update_group(gid, data):
    with db._lock:
        c = db.conn()
        if not get_group(gid):
            return None
        fields = _clean(data, GROUP_FIELDS)
        if "name" in fields:
            fields["name"] = (fields["name"] or "").strip()
            if not fields["name"]:
                raise ValueError("分组名称不能为空")
        fields["updated_at"] = _now()
        if fields:
            try:
                c.execute("UPDATE fav_groups SET %s WHERE id=?" % ",".join("%s=?" % k for k in fields),
                          list(fields.values()) + [gid])
            except sqlite3.IntegrityError:
                raise ValueError("分组名称已存在")
            c.commit()
        return get_group(gid)


def delete_group(gid):
    with db._lock:
        c = db.conn()
        c.execute("UPDATE favorites SET group_id=NULL WHERE group_id=?", (gid,))
        cur = c.execute("DELETE FROM fav_groups WHERE id=?", (gid,))
        c.commit()
        return cur.rowcount > 0


def _item_row(r):
    d = dict(r)
    d["tags"] = json.loads(d.get("tags") or "[]")
    d["pinned"] = bool(d["pinned"])
    d["group_name"] = d.pop("g_name", "") or ""
    u = (d.get("url") or "").strip()
    d["resolved_url"] = u if "://" in u else ("http://" + u if u else "")
    return d


_ITEM_SELECT = """
    SELECT f.*, g.name AS g_name FROM favorites f
    LEFT JOIN fav_groups g ON g.id=f.group_id
"""


def list_items():
    with db._lock:
        rows = db.conn().execute(
            _ITEM_SELECT + " ORDER BY f.pinned DESC, f.sort_order, f.id").fetchall()
    return [_item_row(r) for r in rows]


def get_item(iid):
    with db._lock:
        r = db.conn().execute(_ITEM_SELECT + " WHERE f.id=?", (iid,)).fetchone()
    return _item_row(r)


def create_item(data):
    name = (data.get("name") or "").strip()
    if not name:
        raise ValueError("收藏名称不能为空")
    with db._lock:
        c = db.conn()
        fields = _clean(data, ITEM_FIELDS)
        fields["name"] = name
        if fields.get("group_id") and not get_group(fields["group_id"]):
            fields["group_id"] = None
        fields.setdefault("sort_order", None)
        if fields["sort_order"] is None:
            fields["sort_order"] = c.execute(
                "SELECT COALESCE(MAX(sort_order),0)+1 FROM favorites").fetchone()[0]
        fields["created_at"] = _now()
        fields["updated_at"] = _now()
        keys = list(fields)
        cur = c.execute("INSERT INTO favorites(%s) VALUES(%s)" % (
            ",".join(keys), ",".join("?" for _ in keys)), [fields[k] for k in keys])
        c.commit()
        return get_item(cur.lastrowid)


def update_item(iid, data):
    with db._lock:
        c = db.conn()
        if not get_item(iid):
            return None
        fields = _clean(data, ITEM_FIELDS)
        if "name" in fields:
            fields["name"] = (fields["name"] or "").strip()
            if not fields["name"]:
                raise ValueError("收藏名称不能为空")
        if fields.get("group_id") and not get_group(fields["group_id"]):
            fields["group_id"] = None
        fields["updated_at"] = _now()
        if fields:
            c.execute("UPDATE favorites SET %s WHERE id=?" % ",".join("%s=?" % k for k in fields),
                      list(fields.values()) + [iid])
            c.commit()
        return get_item(iid)


def delete_item(iid):
    with db._lock:
        cur = db.conn().execute("DELETE FROM favorites WHERE id=?", (iid,))
        db.conn().commit()
        return cur.rowcount > 0


def record_visit(iid):
    with db._lock:
        c = db.conn()
        c.execute("UPDATE favorites SET visits=visits+1 WHERE id=?", (iid,))
        c.commit()
    return get_item(iid)


def stats():
    groups = list_groups()
    items = list_items()
    return {
        "groups": len(groups),
        "items": len(items),
        "grouped": sum(1 for i in items if i["group_id"]),
        "ungrouped": sum(1 for i in items if not i["group_id"]),
    }


def export_all():
    return {"groups": list_groups(), "items": list_items()}


def import_all(payload, merge=True):
    added_g, added_i, updated_i = 0, 0, 0
    with db._lock:
        if not merge:
            c = db.conn()
            c.execute("DELETE FROM favorites")
            c.execute("DELETE FROM fav_groups")
            c.commit()
    name_to_id = {g["name"]: g["id"] for g in list_groups()}
    for g in payload.get("groups", []):
        name = (g.get("name") or "").strip()
        if not name:
            continue
        if name in name_to_id:
            continue
        ng = create_group({k: g.get(k) for k in GROUP_FIELDS if k in g})
        name_to_id[name] = ng["id"]
        added_g += 1
    for it in payload.get("items", []):
        d = {k: it.get(k) for k in ITEM_FIELDS if k in it}
        gname = it.get("group_name") or ""
        d["group_id"] = name_to_id.get(gname) if gname else None
        old = None
        if merge:
            old = next((x for x in list_items() if x["name"] == it.get("name")), None)
        if old:
            update_item(old["id"], d)
            updated_i += 1
        else:
            create_item(d)
            added_i += 1
    return {"groups": added_g, "added": added_i, "updated": updated_i}
