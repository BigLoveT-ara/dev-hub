# -*- coding: utf-8 -*-
"""
LocalHub - 本地网站聚合管理系统
Python 3 标准库 + SQLite3，零第三方依赖。
    python server.py                # 默认 127.0.0.1:8787
    python server.py --port 9000
"""
import argparse
import json
import mimetypes
import os
import sys
import threading
import traceback
import urllib.parse
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import db
import favorites
import launcher
import tools

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
HUB_LOG = os.path.join(db.DATA_DIR, "logs", "hub.log")

FAVICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
<rect width="64" height="64" rx="14" fill="#2563eb"/>
<rect x="13" y="16" width="16" height="16" rx="4" fill="#fff"/>
<rect x="35" y="16" width="16" height="16" rx="4" fill="#93c5fd"/>
<rect x="13" y="36" width="16" height="16" rx="4" fill="#93c5fd"/>
<rect x="35" y="36" width="16" height="16" rx="4" fill="#fff"/>
</svg>"""

EXTRA_MIME = {
    ".js": "application/javascript", ".mjs": "application/javascript",
    ".css": "text/css", ".html": "text/html", ".htm": "text/html",
    ".svg": "image/svg+xml", ".json": "application/json", ".map": "application/json",
    ".woff2": "font/woff2", ".woff": "font/woff", ".wasm": "application/wasm",
    ".webp": "image/webp", ".ico": "image/x-icon",
}
SKIP_DIRS = {"node_modules", ".git", ".idea", "__pycache__", "venv", ".venv",
             "build", "dist", ".vscode", ".workbuddy", ".cache"}
ENTRY_CANDIDATES = ("index.html", "index.htm", "home.html", "default.html")


def scan_folders(root, recursive=True, max_depth=2, limit=300):
    """扫描含 index.html 的本地文件夹，返回可批量导入的候选。"""
    root = os.path.abspath(root)
    if not os.path.isdir(root):
        raise ValueError("目录不存在: %s" % root)
    found, seen = [], set()
    known = {os.path.normcase(os.path.abspath(s["local_path"]))
             for s in db.list_sites() if s.get("local_path")}
    for dirpath, dirnames, filenames in os.walk(root):
        rel = os.path.relpath(dirpath, root)
        depth = 0 if rel == "." else rel.count(os.sep) + 1
        if depth >= max_depth:
            dirnames[:] = []
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        low = {f.lower(): f for f in filenames}
        entry = next((low[c] for c in ENTRY_CANDIDATES if c in low), None)
        if entry:
            key = os.path.normcase(os.path.abspath(dirpath))
            if key not in seen:
                seen.add(key)
                found.append({
                    "name": os.path.basename(dirpath) or os.path.basename(root),
                    "path": dirpath, "entry": entry,
                    "files": len(filenames),
                    "exists": key in known,
                })
            if len(found) >= limit:
                break
        if not recursive:
            dirnames[:] = []
    return found


def esc_html(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def log(msg):
    line = "[%s] %s" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg)
    print(line, flush=True)
    try:
        os.makedirs(os.path.dirname(HUB_LOG), exist_ok=True)
        with open(HUB_LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


MAX_BODY = 8 * 1024 * 1024


class Handler(BaseHTTPRequestHandler):
    server_version = "LocalHub/1.0"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        if "/api/" in (self.path or ""):
            log("HTTP %s" % (fmt % args))

    # ---------- 基础响应 ----------
    def _send(self, code, body, content_type="application/json; charset=utf-8", extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def ok(self, data=None, **kw):
        payload = {"ok": True}
        if isinstance(data, dict):
            payload.update(data)
        elif data is not None:
            payload["data"] = data
        payload.update(kw)
        self._send(200, payload)

    def fail(self, msg, code=400):
        self._send(code, {"ok": False, "error": str(msg)})

    def _read_body(self):
        """统一读掉整个请求体。

        HTTP/1.1 默认 keep-alive：若某个 POST 分支不读 body，残留字节会被
        BaseHTTPRequestHandler 当成下一个请求行的一部分（如 '{}GET ...'），
        导致 501 Unsupported method / 400 Bad request syntax。
        """
        self._body = b""
        try:
            te = (self.headers.get("Transfer-Encoding") or "").lower()
            if "chunked" in te:
                chunks = []
                while True:
                    line = self.rfile.readline(65537)
                    if not line:
                        break
                    try:
                        size = int(line.strip().split(b";")[0], 16)
                    except ValueError:
                        break
                    if size == 0:
                        while True:  # 消费 trailer
                            t = self.rfile.readline(65537)
                            if t in (b"\r\n", b"\n", b""):
                                break
                        break
                    chunks.append(self.rfile.read(size))
                    self.rfile.read(2)  # CRLF
                self._body = b"".join(chunks)[:MAX_BODY]
                return
            try:
                n = int(self.headers.get("Content-Length") or 0)
            except (TypeError, ValueError):
                n = 0
            if n <= 0:
                return
            self._body = self.rfile.read(min(n, MAX_BODY))
            rest = n - MAX_BODY  # 超限时把剩余也读完，避免残留污染
            while rest > 0:
                chunk = self.rfile.read(min(rest, 65536))
                if not chunk:
                    break
                rest -= len(chunk)
        except Exception as e:
            log("读取请求体失败: %r" % e)
            self._body = b""

    def body_json(self):
        try:
            if not getattr(self, "_body", b""):
                return {}
            return json.loads(self._body.decode("utf-8"))
        except Exception as e:
            raise ValueError("请求体不是合法 JSON: %s" % e)

    # ---------- 路由 ----------
    def do_GET(self):    self.dispatch("GET")
    def do_POST(self):   self.dispatch("POST")
    def do_PUT(self):    self.dispatch("PUT")
    def do_DELETE(self): self.dispatch("DELETE")

    def dispatch(self, method):
        self._read_body()
        try:
            parsed = urllib.parse.urlparse(self.path)
            path = urllib.parse.unquote(parsed.path).rstrip("/") or "/"
            query = urllib.parse.parse_qs(parsed.query)
            if path.startswith("/api/"):
                return self.api(method, path, query)
            if path.startswith("/s/"):
                return self.serve_folder(path)
            return self.static(path)
        except ValueError as e:
            self.fail(e)
        except Exception as e:
            traceback.print_exc()
            log("请求异常: %r" % e)
            self.fail("服务器内部错误: %s" % e, 500)

    def api(self, method, path, q):
        seg = [s for s in path.split("/") if s][1:]  # 去掉 'api'
        # /api/health
        if path == "/api/health":
            return self.ok({"status": "ok", "time": datetime.now().isoformat(), "db": db.DB_PATH})
        if path == "/api/bootstrap":
            return self.ok({
                "sites": db.list_sites(),
                "categories": db.list_categories(),
                "settings": db.get_settings(),
                "stats": db.stats(),
                "server": {"port": self.server.server_address[1], "pid": os.getpid()},
            })
        if path == "/api/stats":
            return self.ok(db.stats())
        if path == "/api/export":
            data = db.export_all()
            data["favorites"] = favorites.export_all()
            return self._send(200, data, extra={
                "Content-Disposition": 'attachment; filename="localhub-backup.json"'})
        if path == "/api/import" and method == "POST":
            data = self.body_json()
            payload = data.get("payload", data)
            merge = bool(data.get("merge", True))
            r = db.import_all(payload, merge=merge)
            if payload.get("favorites"):
                r["favorites"] = favorites.import_all(payload["favorites"], merge=merge)
            return self.ok(r)

        # /api/settings
        if path == "/api/settings":
            if method == "GET":
                return self.ok(db.get_settings())
            if method == "PUT":
                return self.ok({"settings": db.set_settings(self.body_json())})

        # /api/check-all
        if path == "/api/check-all" and method == "POST":
            return self.ok({"stats": launcher.probe_all(), "sites": db.list_sites()})

        # /api/stop-all —— 停止所有由 LocalHub 启动的进程（含前台窗口）
        if path == "/api/stop-all" and method == "POST":
            return self.ok({"results": launcher.stop_all(),
                            "sites": db.list_sites(), "stats": db.stats()})

        # /api/fav/* —— LocalFavorites：与 LocalHub 站点数据完全隔离
        if seg and seg[0] == "fav":
            return self.fav_api(method, path, seg)

        # /api/tools/* —— 工具库：即时扫描、README
        if path == "/api/tools/scan" and method == "POST":
            d = self.body_json()
            return self.ok(tools.scan(d.get("path") or None, d.get("depth", 1)))
        if path == "/api/tools/readme" and method == "POST":
            d = self.body_json()
            return self.ok(tools.readme_of((d.get("path") or "").strip(),
                                           (d.get("root") or "").strip() or None))

        # /api/scan-folder —— 扫描本地文件夹中的静态站点
        if path == "/api/scan-folder" and method == "POST":
            d = self.body_json()
            candidates = scan_folders(
                d.get("path", ""), bool(d.get("recursive", True)),
                min(5, max(1, int(d.get("max_depth", 2)))),
            )
            return self.ok({"candidates": candidates})

        # /api/import-folders —— 批量登记文件夹站点
        if path == "/api/import-folders" and method == "POST":
            d = self.body_json()
            mode = d.get("mode", "folder")
            if mode not in ("folder", "file"):
                return self.fail("站点类型只能是 folder 或 file")
            cat = (d.get("category") or "").strip()
            known = {os.path.normcase(os.path.abspath(s["local_path"]))
                     for s in db.list_sites() if s.get("local_path")}
            added, skipped = [], []
            for it in (d.get("items") or []):
                p = os.path.abspath(it.get("path") or "")
                key = os.path.normcase(p)
                if not os.path.isdir(p) or key in known:
                    skipped.append(it.get("name") or p)
                    continue
                site = db.create_site({
                    "name": (it.get("name") or os.path.basename(p) or "未命名站点"),
                    "local_path": p, "mode": mode,
                    "entry": it.get("entry") or "index.html",
                    "category": cat, "url": "", "tags": [],
                })
                known.add(key)
                added.append(site["id"])
            if added:
                def _probe_new(ids):
                    for i in ids:
                        launcher.probe_one(i)
                threading.Thread(target=_probe_new, args=(added,), daemon=True).start()
            return self.ok({"added": len(added), "skipped": skipped,
                            "sites": db.list_sites(), "stats": db.stats()})

        # /api/open-folder
        if path == "/api/open-folder" and method == "POST":
            p = (self.body_json().get("path") or "").strip()
            if not p or not os.path.exists(p):
                return self.fail("路径不存在: %s" % p)
            try:
                if sys.platform.startswith("win"):
                    os.startfile(p)  # noqa
                else:
                    import subprocess
                    subprocess.Popen(["xdg-open", p])
                return self.ok({"message": "已打开"})
            except Exception as e:
                return self.fail("打开失败: %s" % e)

        # /api/categories
        if path == "/api/categories":
            if method == "GET":
                return self.ok({"categories": db.list_categories()})
            if method == "POST":
                d = self.body_json()
                name = (d.get("name") or "").strip()
                if not name:
                    return self.fail("分类名称不能为空")
                cat = db.create_category(name, d.get("color", ""))
                if not cat:
                    return self.fail("分类已存在")
                return self.ok({"category": cat, "categories": db.list_categories()})
        if len(seg) == 2 and seg[0] == "categories" and method == "DELETE":
            db.delete_category(int(seg[1]))
            return self.ok({"categories": db.list_categories(), "sites": db.list_sites()})

        # /api/sites
        if path == "/api/sites":
            if method == "GET":
                return self.ok({"sites": db.list_sites()})
            if method == "POST":
                return self.ok({"site": db.create_site(self.body_json())})
        if seg and seg[0] == "sites" and len(seg) >= 2:
            try:
                sid = int(seg[1])
            except ValueError:
                return self.fail("非法站点 ID")
            site = db.get_site(sid)
            if not site:
                return self.fail("站点不存在", 404)
            action = seg[2] if len(seg) > 2 else None

            if action is None:
                if method == "GET":
                    return self.ok({"site": site})
                if method == "PUT":
                    return self.ok({"site": db.update_site(sid, self.body_json())})
                if method == "DELETE":
                    launcher.stop(site)
                    db.delete_site(sid)
                    return self.ok({"message": "已删除"})
            if action == "launch" and method == "POST":
                ok, msg, pid = launcher.launch(site)
                return self.ok({"ok": ok, "message": msg, "pid": pid, "site": db.get_site(sid)}) if ok else self.fail(msg)
            if action == "stop" and method == "POST":
                ok, msg, pid = launcher.stop(site)
                return self.ok({"message": msg, "site": db.get_site(sid)})
            if action == "restart" and method == "POST":
                ok, msg, pid = launcher.restart(site)
                return self.ok({"message": msg, "site": db.get_site(sid)}) if ok else self.fail(msg)
            if action == "check" and method == "POST":
                return self.ok({"site": launcher.probe_one(sid)})
            if action == "visit" and method == "POST":
                db.record_visit(sid)
                return self.ok({"site": db.get_site(sid)})
            if action == "logs":
                if method == "GET":
                    return self.ok({"logs": launcher.read_logs(sid, (q.get("lines") or ["200"])[0])})
                if method in ("DELETE", "POST") and len(seg) > 3 and seg[3] == "clear":
                    launcher.clear_logs(sid)
                    return self.ok({"message": "日志已清空"})
            if action == "open-folder" and method == "POST":
                p = site.get("local_path") or site.get("root_path") or ""
                if not p or not os.path.exists(p):
                    return self.fail("本地路径不存在: %s" % p)
                try:
                    os.startfile(p)  # noqa
                    return self.ok({"message": "已打开"})
                except Exception as e:
                    return self.fail("打开失败: %s" % e)
            if action == "open-file" and method == "POST":
                p = os.path.abspath(os.path.join(
                    site.get("local_path") or "", site.get("entry") or "index.html"))
                if not os.path.isfile(p):
                    return self.fail("入口文件不存在: %s" % p)
                try:
                    os.startfile(p)  # noqa
                    db.record_visit(sid)
                    return self.ok({"message": "已用默认浏览器打开"})
                except Exception as e:
                    return self.fail("打开失败: %s" % e)

        return self.fail("未知接口: %s %s" % (method, path), 404)

    # ---------- LocalFavorites API ----------
    def fav_api(self, method, path, seg):
        rest = seg[1:]
        if path == "/api/fav/bootstrap" and method == "GET":
            return self.ok({"groups": favorites.list_groups(),
                            "items": favorites.list_items(),
                            "stats": favorites.stats()})
        if rest == ["groups"]:
            if method == "GET":
                return self.ok({"groups": favorites.list_groups()})
            if method == "POST":
                return self.ok({"group": favorites.create_group(self.body_json()),
                                "groups": favorites.list_groups(),
                                "stats": favorites.stats()})
        if len(rest) == 2 and rest[0] == "groups":
            try:
                gid = int(rest[1])
            except ValueError:
                return self.fail("非法分组 ID")
            g = favorites.get_group(gid)
            if not g:
                return self.fail("分组不存在", 404)
            if method == "GET":
                return self.ok({"group": g})
            if method == "PUT":
                return self.ok({"group": favorites.update_group(gid, self.body_json()),
                                "groups": favorites.list_groups()})
            if method == "DELETE":
                favorites.delete_group(gid)
                return self.ok({"message": "分组已删除，组内收藏变为未分组",
                                "groups": favorites.list_groups(),
                                "items": favorites.list_items(),
                                "stats": favorites.stats()})
        if rest == ["items"]:
            if method == "GET":
                return self.ok({"items": favorites.list_items()})
            if method == "POST":
                return self.ok({"item": favorites.create_item(self.body_json()),
                                "items": favorites.list_items(),
                                "groups": favorites.list_groups(),
                                "stats": favorites.stats()})
        if len(rest) >= 2 and rest[0] == "items":
            try:
                iid = int(rest[1])
            except ValueError:
                return self.fail("非法收藏 ID")
            it = favorites.get_item(iid)
            if not it:
                return self.fail("收藏不存在", 404)
            action = rest[2] if len(rest) > 2 else None
            if action is None:
                if method == "GET":
                    return self.ok({"item": it})
                if method == "PUT":
                    return self.ok({"item": favorites.update_item(iid, self.body_json()),
                                    "items": favorites.list_items(),
                                    "groups": favorites.list_groups(),
                                    "stats": favorites.stats()})
                if method == "DELETE":
                    favorites.delete_item(iid)
                    return self.ok({"message": "已删除", "items": favorites.list_items(),
                                    "groups": favorites.list_groups(),
                                    "stats": favorites.stats()})
            if action == "visit" and method == "POST":
                return self.ok({"item": favorites.record_visit(iid)})
            if action == "memo":
                if method == "GET":
                    return self.ok({"memo": {k: it[k] for k in
                                             ("name", "url", "username", "password",
                                              "account_note", "memo")}})
                if method == "PUT":
                    d = self.body_json()
                    patch = {k: d[k] for k in
                             ("username", "password", "account_note", "memo") if k in d}
                    return self.ok({"item": favorites.update_item(iid, patch)})
        return self.fail("未知接口: %s %s" % (method, path), 404)

    # ---------- 内置静态托管：/s/<id>/... ----------
    def serve_folder(self, path):
        parts = [p for p in path.split("/") if p]
        if len(parts) < 2:
            return self._send(404, "Not Found", "text/plain; charset=utf-8")
        try:
            sid = int(parts[1])
        except ValueError:
            return self._send(404, "Not Found", "text/plain; charset=utf-8")
        site = db.get_site(sid)
        if not site or (site.get("mode") or "url") != "folder":
            return self._send(404, "该站点不是文件夹托管模式", "text/html; charset=utf-8")
        root = os.path.abspath(site.get("local_path") or "")
        if not root or not os.path.isdir(root):
            return self._send(404, "<h3>本地目录不存在</h3><p>%s</p>" % esc_html(root),
                              "text/html; charset=utf-8")
        rel = "/".join(parts[2:]) or (site.get("entry") or "index.html")
        full = os.path.abspath(os.path.join(root, rel))
        if not (full == root or full.startswith(root + os.sep)):
            return self._send(403, "Forbidden", "text/plain; charset=utf-8")
        if os.path.isdir(full):
            full = os.path.join(full, "index.html")
        if not os.path.isfile(full):
            hint = ("<h3>404 · 找不到文件</h3><p>请求: %s</p>"
                    "<p>如果页面里用了以 / 开头的绝对路径引用资源，请改成相对路径。</p>"
                    % esc_html(rel))
            return self._send(404, hint, "text/html; charset=utf-8")
        ext = os.path.splitext(full)[1].lower()
        ctype = EXTRA_MIME.get(ext) or mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        with open(full, "rb") as f:
            return self._send(200, f.read(), ctype)

    # ---------- 静态资源 ----------
    def static(self, path):
        if path == "/favicon.ico" or path == "/favicon.svg":
            return self._send(200, FAVICON_SVG, "image/svg+xml")
        rel = "index.html" if path == "/" else path.lstrip("/")
        full = os.path.abspath(os.path.join(STATIC_DIR, rel))
        if not full.startswith(os.path.abspath(STATIC_DIR)) or not os.path.isfile(full):
            return self._send(404, "Not Found", "text/plain; charset=utf-8")
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        with open(full, "rb") as f:
            return self._send(200, f.read(), ctype)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main():
    ap = argparse.ArgumentParser(description="LocalHub 本地网站聚合管理")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=0, help="默认读取设置中的 hub_port (8787)")
    ap.add_argument("--no-autostart", action="store_true", help="不自动拉起站点服务")
    args = ap.parse_args()

    db.init_db()
    favorites.init()
    settings = db.get_settings()
    port = args.port or int(settings.get("hub_port", "8787"))
    db.HUB_PORT = port

    launcher.reconcile_pids()
    if not args.no_autostart:
        for r in launcher.auto_start_all():
            log("自动启动 [%s]: %s" % (r["name"], r["message"]))
    launcher.start_background(lambda: db.get_settings().get("probe_interval", "60"), logger=log)

    t = threading.Thread(target=lambda: (launcher.probe_all(), log("首次状态探测完成")), daemon=True)
    t.start()

    srv = Server((args.host, port), Handler)
    log("LocalHub 已启动: http://%s:%s  (数据库: %s)" % (args.host, port, db.DB_PATH))
    if args.host not in ("127.0.0.1", "localhost", "::1"):
        log("警告: 服务监听在非本机地址，请确认网络环境安全！")
    try:
        srv.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        log("正在关闭，并停止所有托管服务...")
        for r in launcher.stop_all():
            log("停止 [%s]: %s" % (r["name"], r["message"]))
        srv.shutdown()


if __name__ == "__main__":
    main()
