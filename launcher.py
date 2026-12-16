# -*- coding: utf-8 -*-
"""本地站点进程管理 + HTTP 状态探测。纯标准库实现。"""
import concurrent.futures
import ctypes
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime

import db

IS_WIN = sys.platform.startswith("win")
CREATE_NO_WINDOW = 0x08000000 if IS_WIN else 0
CREATE_NEW_CONSOLE = 0x00000010 if IS_WIN else 0
CREATE_NEW_PROCESS_GROUP = 0x00000200 if IS_WIN else 0

_log_lock = threading.RLock()


def log_path(site_id):
    return os.path.join(db.DATA_DIR, "logs", "site_%s.log" % site_id)


def is_pid_alive(pid):
    if not pid:
        return False
    if IS_WIN:
        try:
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            STILL_ACTIVE = 259
            k32 = ctypes.windll.kernel32
            h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
            if not h:
                return False
            code = ctypes.c_ulong()
            ok = k32.GetExitCodeProcess(h, ctypes.byref(code))
            k32.CloseHandle(h)
            return bool(ok) and code.value == STILL_ACTIVE
        except Exception:
            return False
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, ValueError):
        return False


def _append_banner(site_id, text):
    p = log_path(site_id)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with _log_lock:
        with open(p, "a", encoding="utf-8", errors="replace") as f:
            f.write("\n===== %s %s =====\n" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), text))


def launch(site):
    """启动站点配置的服务/脚本命令。返回 (ok, message, pid)。"""
    cmd = (site.get("launch_cmd") or "").strip()
    if not cmd:
        return False, "未配置启动指令", None
    if site.get("pid") and is_pid_alive(site["pid"]):
        return False, "该站点服务已在运行 (PID %s)" % site["pid"], site["pid"]

    cwd = (site.get("launch_cwd") or site.get("root_path")
           or site.get("local_path") or "").strip()
    if not cwd or not os.path.isdir(cwd):
        cwd = os.path.dirname(os.path.abspath(__file__))
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    env["FORCE_COLOR"] = "0"

    run_mode = site.get("run_mode") or "background"
    flags = (CREATE_NEW_CONSOLE if run_mode == "foreground" else CREATE_NO_WINDOW)
    flags |= CREATE_NEW_PROCESS_GROUP

    p = log_path(site["id"])
    os.makedirs(os.path.dirname(p), exist_ok=True)
    _append_banner(site["id"], "START [%s]: %s  (cwd=%s)" % (run_mode, cmd, cwd))
    try:
        if run_mode == "foreground":
            # 前台：输出留在新控制台窗口，日志文件只记录启停事件
            proc = subprocess.Popen(
                cmd, shell=True, cwd=cwd, env=env,
                stdin=subprocess.DEVNULL, creationflags=flags,
            )
        else:
            f = open(p, "a", encoding="utf-8", errors="replace", buffering=1)
            proc = subprocess.Popen(
                cmd, shell=True, cwd=cwd, env=env,
                stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                creationflags=flags,
            )
        db.patch_runtime(site["id"], pid=proc.pid)
        msg = "已启动 (PID %s)" % proc.pid
        if run_mode == "foreground":
            msg += " · 已打开控制台窗口"
        return True, msg, proc.pid
    except Exception as e:
        _append_banner(site["id"], "START FAILED: %r" % e)
        return False, "启动失败: %s" % e, None


def _kill_tree(pid):
    if IS_WIN:
        r = subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            capture_output=True, text=True, timeout=10,
            creationflags=CREATE_NO_WINDOW,
        )
        return r.returncode == 0, (r.stdout or r.stderr or "").strip()[:400]
    os.killpg(os.getpgid(int(pid)), 15)
    return True, "已发送终止信号"


def stop(site):
    """停止服务：可先执行自定义停止指令，再结束进程树（含前台窗口）。"""
    pid = site.get("pid")
    if not pid:
        db.patch_runtime(site["id"], pid=None)
        return True, "没有运行中的进程", None
    if not is_pid_alive(pid):
        db.patch_runtime(site["id"], pid=None)
        return True, "进程已退出，已清理状态", None
    _append_banner(site["id"], "STOP: PID %s" % pid)
    try:
        parts = []
        stop_mode = site.get("stop_mode") or "kill"
        stop_cmd = (site.get("stop_cmd") or "").strip()
        if stop_mode == "command" and stop_cmd:
            cwd = (site.get("launch_cwd") or site.get("root_path")
                   or site.get("local_path") or "").strip()
            cwd = cwd or os.path.dirname(os.path.abspath(__file__))
            _append_banner(site["id"], "STOP CMD: %s" % stop_cmd)
            try:
                r = subprocess.run(
                    stop_cmd, shell=True, cwd=cwd, timeout=15,
                    capture_output=True, text=True,
                    creationflags=CREATE_NO_WINDOW,
                )
                parts.append("已执行停止指令")
                out = (r.stdout or r.stderr or "").strip()
                if out:
                    parts.append(out[:200])
            except Exception as e:
                parts.append("停止指令异常: %s" % e)
            time.sleep(0.5)
        if is_pid_alive(pid):
            ok, msg = _kill_tree(pid)
            parts.append(msg or ("已结束进程树" if ok else "结束进程失败"))
        else:
            ok = True
            parts.append("进程已正常退出")
        db.patch_runtime(site["id"], pid=None, status="offline", last_status_text="已停止")
        return ok, " · ".join(parts)[:500], None
    except Exception as e:
        return False, "停止失败: %s" % e, pid


def stop_all():
    """停止所有由 LocalHub 启动的服务，返回逐个结果。"""
    result = []
    for s in db.list_sites():
        if s.get("pid"):
            ok, msg, _ = stop(s)
            result.append({"id": s["id"], "name": s["name"], "ok": ok, "message": msg})
    return result


def restart(site):
    stop(site)
    time.sleep(0.4)
    return launch(db.get_site(site["id"]))


def read_logs(site_id, lines=200):
    p = log_path(site_id)
    if not os.path.exists(p):
        return ""
    try:
        with _log_lock:
            with open(p, "r", encoding="utf-8", errors="replace") as f:
                data = f.readlines()
        return "".join(data[-int(lines):])[-200000:]
    except Exception as e:
        return "读取日志失败: %s" % e


def clear_logs(site_id):
    p = log_path(site_id)
    with _log_lock:
        if os.path.exists(p):
            open(p, "w", encoding="utf-8").close()
    return True


def probe(site, timeout=None):
    """探测单个站点，返回 (status, latency_ms, text)。"""
    mode = site.get("mode") or "url"
    if mode == "script" and not (site.get("url") or "").strip():
        if is_pid_alive(site.get("pid")):
            return "running", None, "进程运行中"
        return "stopped", None, "未运行"
    if mode == "vault":
        return "local", None, "分组卡片（不做 HTTP 探测）"
    if mode == "file":
        entry = (site.get("entry") or "index.html").lstrip("/\\")
        p = os.path.abspath(os.path.join(site.get("local_path") or "", entry))
        if os.path.isfile(p):
            return "local", None, "本地文件"
        return "offline", None, "文件不存在: %s" % entry
    if mode == "folder":
        entry = (site.get("entry") or "index.html").lstrip("/\\")
        root = site.get("local_path") or ""
        if not os.path.isdir(root) or not os.path.isfile(os.path.join(root, entry)):
            return "offline", None, "目录或入口文件不存在"
    url = (site.get("resolved_url") or site.get("url") or "").strip()
    if not url:
        return "unknown", None, "未配置 URL"
    if "://" not in url:
        url = "http://" + url
    if timeout is None:
        try:
            timeout = float(db.get_settings().get("probe_timeout", "2"))
        except ValueError:
            timeout = 2.0
    t0 = time.time()
    try:
        req = urllib.request.Request(url, method="GET", headers={"User-Agent": "LocalHub/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            code = resp.status
            resp.read(2048)
        ms = int((time.time() - t0) * 1000)
        return ("online" if code < 500 else "offline"), ms, "HTTP %s" % code
    except urllib.error.HTTPError as e:
        ms = int((time.time() - t0) * 1000)
        return ("online" if e.code < 500 else "offline"), ms, "HTTP %s" % e.code
    except Exception as e:
        ms = int((time.time() - t0) * 1000)
        reason = str(e).split("]")[-1].strip()[:120] or type(e).__name__
        return "offline", ms, reason


def probe_one(site_id):
    site = db.get_site(site_id)
    if not site:
        return None
    status, ms, text = probe(site)
    db.patch_runtime(
        site_id, status=status, latency_ms=ms,
        last_checked=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        last_status_text=text,
    )
    return db.get_site(site_id)


def probe_all():
    sites = db.list_sites()
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
        list(ex.map(lambda s: probe_one(s["id"]), sites))
    return db.stats()


def reconcile_pids():
    """清理已失效的 PID 记录。"""
    for s in db.list_sites():
        if s["pid"] and not is_pid_alive(s["pid"]):
            db.patch_runtime(s["id"], pid=None)


def auto_start_all():
    """服务启动时，拉起配置为自动启动的站点。"""
    result = []
    for s in db.list_sites():
        if s["auto_start"] and s["launch_cmd"]:
            ok, msg, pid = launch(s)
            result.append({"id": s["id"], "name": s["name"], "ok": ok, "message": msg})
    return result


def start_background(get_interval, logger=None):
    """启动后台定时探测线程。"""
    def loop():
        while True:
            try:
                interval = max(10, int(get_interval()))
            except Exception:
                interval = 60
            time.sleep(interval)
            try:
                if str(db.get_settings().get("auto_check", "1")) != "1":
                    continue
                reconcile_pids()
                probe_all()
            except Exception as e:
                if logger:
                    logger("后台探测异常: %r" % e)

    t = threading.Thread(target=loop, name="probe-loop", daemon=True)
    t.start()
    return t
