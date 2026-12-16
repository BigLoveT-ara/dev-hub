# -*- coding: utf-8 -*-
"""工具库：即时扫描本地工具目录、解析 README、给出登记建议。

不写入任何扫描快照：每次扫描都直接读取当前文件系统状态。
"""
import os
import re
from datetime import datetime

import db

SKIP_DIRS = {"node_modules", ".git", ".idea", "__pycache__", "venv", ".venv",
             "build", "dist", ".vscode", ".workbuddy", ".cache"}
HTML_ENTRIES = ("index.html", "index.htm", "home.html", "default.html")
PY_PREFER = ("main.py", "server.py", "app.py", "run.py", "start.py",
             "mock.py", "manage.py", "cli.py")
README_NAMES = ("readme.md", "readme.markdown", "readme.txt")
MAX_FILES = 3000
MAX_README = 60000


def _norm(p):
    return os.path.normcase(os.path.abspath(p))


def _ts(epoch=None):
    return datetime.fromtimestamp(epoch).strftime("%Y-%m-%d %H:%M:%S") if epoch else None


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ---------- 目录内容 ----------
def collect_files(root, max_files=MAX_FILES):
    """即时读取 {相对路径: [大小, mtime秒]}，不落库。"""
    files = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames
                             if d not in SKIP_DIRS and not d.startswith("."))
        for name in sorted(filenames):
            if name.startswith("."):
                continue
            full = os.path.join(dirpath, name)
            try:
                st = os.stat(full)
            except OSError:
                continue
            files[os.path.relpath(full, root).replace("\\", "/")] = [st.st_size, int(st.st_mtime)]
            if len(files) >= max_files:
                return files
    return files


# ---------- README ----------
def read_readme(folder):
    """读取目录下的 README，返回标题、纯文本摘要与全文。"""
    try:
        names = os.listdir(folder)
    except OSError:
        return None
    low = {n.lower(): n for n in names}
    path = None
    for cand in README_NAMES:
        if cand in low:
            path = os.path.join(folder, low[cand])
            break
    if not path or not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            content = f.read(MAX_README)
    except OSError:
        return None
    m = re.search(r"^\s{0,3}#\s+(.+)$", content, re.M)
    title = m.group(1).strip() if m else ""
    lines, in_code = [], False
    for raw in content.splitlines():
        s = raw.strip()
        if s.startswith("```"):
            in_code = not in_code
            continue
        if in_code or not s or s[0] in "#>|!":
            continue
        s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
        s = re.sub(r"[*_`<>]", "", s).strip()
        if s:
            lines.append(s)
    return {
        "path": path, "title": title,
        "summary": " ".join(lines)[:200],
        "content": content, "chars": len(content),
    }


# ---------- 入口与建议 ----------
def pick_py_entry(py_files):
    if not py_files:
        return None
    for pref in PY_PREFER:
        for p in py_files:
            if os.path.basename(p).lower() == pref:
                return p
    for p in py_files:
        if re.search(r"(server|mock|api|main|app|run|start|proxy|tool)",
                     os.path.basename(p), re.I):
            return p
    return py_files[0]


def make_cmd(rel):
    r = rel.replace("/", os.sep)
    return 'python "%s"' % r if (" " in r or "(" in r) else "python " + r


def discover(root, depth=1):
    """列出 base 下 depth 层内的工具文件夹（不含 base 自身）。"""
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        rel = os.path.relpath(dirpath, root)
        d = 0 if rel == "." else rel.count(os.sep) + 1
        if d >= depth:
            dirnames[:] = []
        dirnames[:] = sorted(x for x in dirnames
                             if x not in SKIP_DIRS and not x.startswith("."))
        if 0 < d <= depth:
            out.append(dirpath)
    return sorted(out)


# ---------- 主流程 ----------
def scan(root=None, depth=1):
    settings = db.get_settings()
    root = os.path.abspath((root or settings.get("tools_root") or "").strip())
    if not root or not os.path.isdir(root):
        raise ValueError("工具库根目录不存在: %s" % (root or "(未配置)"))
    depth = min(3, max(1, int(depth)))
    sites = db.list_sites()
    items = []

    for folder in discover(root, depth):
        key = _norm(folder)
        files = collect_files(folder)
        rel_files = sorted(files)
        low = {f.lower(): f for f in rel_files}
        html_entries = [low[c] for c in HTML_ENTRIES if c in low]
        py_files = sorted(f for f in rel_files if f.lower().endswith(".py"))
        py_entry = pick_py_entry(py_files)
        doc = read_readme(folder)
        linked = [{"id": s["id"], "name": s["name"], "mode": s["mode"]}
                  for s in sites
                  if _norm(s.get("local_path") or s.get("root_path") or "") == key]
        linked_modes = {x["mode"] for x in linked}

        suggestions = []
        if html_entries and "folder" not in linked_modes:
            suggestions.append({"kind": "web", "mode": "folder", "label": "添加为网页",
                                "entry": html_entries[0]})
        if py_entry and not ({"script"} & linked_modes):
            cmd = make_cmd(py_entry)
            suggestions.append({"kind": "service", "mode": "script", "label": "添加为后台服务",
                                "run_mode": "background", "cmd": cmd})
            suggestions.append({"kind": "tool", "mode": "script", "label": "添加为工具",
                                "run_mode": "foreground", "cmd": cmd})

        items.append({
            "name": os.path.basename(folder), "path": folder,
            "rel": os.path.relpath(folder, root).replace("\\", "/"),
            "file_count": len(files),
            "latest_mtime": _ts(max([v[1] for v in files.values()], default=None)),
            "has_readme": bool(doc), "readme_path": doc["path"] if doc else "",
            "readme_title": doc["title"] if doc else "",
            "readme_summary": doc["summary"] if doc else "",
            "readme_chars": doc["chars"] if doc else 0,
            "html_entries": html_entries, "py_files": py_files[:20],
            "py_entry": py_entry, "linked": linked, "suggestions": suggestions,
        })

    stats = {
        "total": len(items),
        "with_readme": sum(1 for i in items if i["has_readme"]),
        "with_html": sum(1 for i in items if i["html_entries"]),
        "with_py": sum(1 for i in items if i["py_files"]),
        "linked": sum(1 for i in items if i["linked"]),
        "suggestions": sum(len(i["suggestions"]) for i in items),
    }
    return {"root": root, "scanned_at": _now(), "depth": depth,
            "stats": stats, "items": items}


def readme_of(folder, root=None):
    """按路径读取 README，限制在本次扫描的根目录内，防止读取任意文件。"""
    settings = db.get_settings()
    base = _norm((root or settings.get("tools_root") or "").strip() or ".")
    target = _norm(folder)
    if target != base and not target.startswith(base + os.sep):
        raise ValueError("路径不在工具库根目录内")
    doc = read_readme(target)
    if not doc:
        raise ValueError("该目录下没有 README.md")
    return {"path": doc["path"], "title": doc["title"], "content": doc["content"]}
