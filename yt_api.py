"""
JackTik · YouTube helper API   (run this on a server whose IP YouTube does not block — NOT on Vercel)

  GET  /health
  GET  /info?id=VIDEOID                     → title, uploader, duration, {height: size}, audio size
  POST /prepare?id=..&h=720&audio=0         → starts downloading the video on this server (background)
  GET  /status?id=..&h=720&audio=0          → {"state": "downloading|ready|error", "pct": 0-100, "dur": s, "size": bytes}
  GET  /part?id=..&h=720&audio=0&t=0        → the next playable part (≤ 46 MB) starting at second t
                                              headers: X-Next (next start), X-Done (1 = last part), X-Dur (this part), X-Total
  every request needs the header  X-Key: <API_KEY>

Environment:
  API_KEY        shared secret with the bot (required)
  YT_COOKIES     Netscape cookies.txt content (optional, helps against "sign in to confirm you're not a bot")
  YT_COOKIES_FILE path to a cookies.txt file (optional)
  YT_PROXY       http(s)/socks proxy for YouTube (optional)
  DATA_DIR       where videos are kept for a while (default /tmp/ytapi)
  KEEP_MINUTES   how long a downloaded video stays (default 90)
  MAX_MB         refuse videos bigger than this (default 6000)
  FFMPEG         ffmpeg binary (default: ffmpeg on PATH, else imageio-ffmpeg)
"""
import glob
import json
import math
import os
import re
import shutil
import subprocess
import threading
import time

PART_BYTES = 46_000_000
TG_MAX = 49_000_000
DATA_DIR = os.environ.get("DATA_DIR", "/tmp/ytapi")
KEEP = int(os.environ.get("KEEP_MINUTES", "90")) * 60
MAX_MB = int(os.environ.get("MAX_MB", "6000"))
os.makedirs(DATA_DIR, exist_ok=True)
QUAL = (1080, 720, 480, 360, 240, 144)
_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_JOBS: dict = {}
_LOCK = threading.Lock()


def ffmpeg() -> str:
    p = os.environ.get("FFMPEG") or shutil.which("ffmpeg")
    if p:
        return p
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def _cookie_file():
    f = os.environ.get("YT_COOKIES_FILE", "")
    if f and os.path.exists(f):
        return f
    ck = os.environ.get("YT_COOKIES", "")
    if ck.strip():
        p = os.path.join(DATA_DIR, "cookies.txt")
        with open(p, "w") as fh:
            fh.write(ck if ck.endswith("\n") else ck + "\n")
        return p
    return None


def _opts(extra=None) -> dict:
    o = {"quiet": True, "no_warnings": True, "noplaylist": True, "cachedir": False, "socket_timeout": 20, "retries": 3}
    if os.environ.get("YT_PROXY"):
        o["proxy"] = os.environ["YT_PROXY"]
    c = _cookie_file()
    if c:
        o["cookiefile"] = c
    o.update(extra or {})
    return o


def info(vid: str) -> dict:
    import yt_dlp
    with yt_dlp.YoutubeDL(_opts({"skip_download": True})) as y:
        x = y.extract_info(f"https://www.youtube.com/watch?v={vid}", download=False)
    best_audio = 0
    sizes: dict = {}
    for f in x.get("formats") or []:
        sz = int(f.get("filesize") or f.get("filesize_approx") or 0)
        h = int(f.get("height") or 0)
        vc, ac = str(f.get("vcodec") or "none"), str(f.get("acodec") or "none")
        if vc == "none" and ac != "none" and f.get("ext") in ("m4a", "mp4"):
            best_audio = max(best_audio, sz)
        elif vc.startswith("avc1") and h in QUAL:
            sizes[h] = max(sizes.get(h, 0), sz)
    fm = {h: (sizes[h] + best_audio if sizes[h] else 0) for h in sizes}
    dur = int(x.get("duration") or 0)
    if not fm:                                                            # only muxed formats → rough list
        fm = {h: 0 for h in (720, 480, 360) if any(int(f.get("height") or 0) == h for f in x.get("formats") or [])}
    return {"title": x.get("title") or "", "by": x.get("uploader") or x.get("channel") or "", "dur": dur,
            "fmts": fm, "audio": best_audio or 1, "live": bool(x.get("is_live"))}


def _path(vid: str, h: int, audio: bool) -> str:
    return os.path.join(DATA_DIR, f"{vid}_{'a' if audio else h}.{'m4a' if audio else 'mp4'}")


def _probe_dur(path: str) -> float:
    r = subprocess.run([ffmpeg(), "-i", path], capture_output=True, timeout=30)
    m = re.search(rb"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", r.stderr or b"")
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0.0


def _download(key: str, vid: str, h: int, audio: bool) -> None:
    import yt_dlp
    job = _JOBS[key]
    out = _path(vid, h, audio)
    tmpl = out.rsplit(".", 1)[0] + ".%(ext)s"

    def hook(d):
        if d.get("status") == "downloading":
            tot = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            if tot:
                job["pct"] = min(99, int(100 * d.get("downloaded_bytes", 0) / tot))
        job["t"] = time.time()

    fmt = ("ba[ext=m4a]/ba/b" if audio else
           f"bv*[height<={h}][vcodec^=avc1][ext=mp4]+ba[ext=m4a]/b[height<={h}][ext=mp4]/bv*[height<={h}]+ba/b[height<={h}]")
    try:
        o = _opts({"format": fmt, "outtmpl": tmpl, "progress_hooks": [hook], "concurrent_fragment_downloads": 4,
                   "http_chunk_size": 10_485_760, "ffmpeg_location": ffmpeg(), "overwrites": True})
        if not audio:
            o["merge_output_format"] = "mp4"
        with yt_dlp.YoutubeDL(o) as y:
            y.download([f"https://www.youtube.com/watch?v={vid}"])
        if not os.path.exists(out):                                       # yt-dlp may have written another extension
            c = [p for p in glob.glob(tmpl.replace("%(ext)s", "*")) if not p.endswith(".part")]
            if not c:
                raise RuntimeError("download finished but no file was found")
            shutil.move(c[0], out)
        job.update(state="ready", pct=100, size=os.path.getsize(out), dur=_probe_dur(out))
    except Exception as e:                                                # noqa: BLE001
        job.update(state="error", err=str(e)[:400])
    job["t"] = time.time()


def prepare(vid: str, h: int, audio: bool) -> dict:
    if not _ID.match(vid):
        raise ValueError("bad id")
    key = f"{vid}:{'a' if audio else h}"
    with _LOCK:
        j = _JOBS.get(key)
        if j and j["state"] in ("downloading", "ready") and (j["state"] == "downloading" or os.path.exists(_path(vid, h, audio))):
            return j
        j = {"state": "downloading", "pct": 0, "t": time.time(), "size": 0, "dur": 0}
        _JOBS[key] = j
        threading.Thread(target=_download, args=(key, vid, h, audio), daemon=True).start()
        return j


def status(vid: str, h: int, audio: bool) -> dict:
    j = _JOBS.get(f"{vid}:{'a' if audio else h}")
    if not j:
        return {"state": "none"}
    if j["state"] == "ready" and not os.path.exists(_path(vid, h, audio)):
        return {"state": "none"}
    return {k: j.get(k) for k in ("state", "pct", "size", "dur", "err")}


def cut_part(vid: str, h: int, audio: bool, t: float, outdir: str):
    """→ (path, next_start, part_dur, total_dur, done). Never bigger than Telegram's 50 MB."""
    src = _path(vid, h, audio)
    if not os.path.exists(src):
        raise FileNotFoundError("not prepared")
    total = _JOBS.get(f"{vid}:{'a' if audio else h}", {}).get("dur") or _probe_dur(src)
    size = os.path.getsize(src)
    if total <= 0:
        raise RuntimeError("unknown duration")
    d = total + 1.0 if size <= PART_BYTES else max(15.0, total * (PART_BYTES * 0.9) / size)
    out = os.path.join(outdir, "part." + ("m4a" if audio else "mp4"))
    for _ in range(6):
        dd = min(d, total - t + 0.5)
        if size <= TG_MAX and t == 0:                                     # whole file fits → send it untouched
            shutil.copy(src, out)
            return out, total, total, total, True
        cmd = [ffmpeg(), "-y", "-v", "error"] + (["-ss", f"{t:.2f}"] if t > 0 else []) + ["-i", src, "-t", f"{dd:.2f}"]
        cmd += (["-vn", "-c:a", "copy"] if audio else ["-map", "0:v:0", "-map", "0:a:0?", "-c", "copy"])
        cmd += ["-movflags", "+faststart", "-avoid_negative_ts", "make_zero", "-fs", str(TG_MAX), out]
        r = subprocess.run(cmd, capture_output=True, timeout=600)
        if r.returncode != 0 or not os.path.exists(out):
            raise RuntimeError("ffmpeg: " + (r.stderr or b"")[-200:].decode("utf8", "ignore"))
        if os.path.getsize(out) >= TG_MAX - 600_000:                      # too heavy → shorter
            d = max(8.0, dd * 0.7)
            os.remove(out)
            continue
        nxt = round(t + dd, 2)
        return out, nxt, dd, total, nxt >= total - 0.8
    raise RuntimeError("could not make a small enough part")


def janitor() -> None:
    while True:
        time.sleep(300)
        now = time.time()
        try:
            for p in glob.glob(os.path.join(DATA_DIR, "*")):
                if os.path.basename(p) != "cookies.txt" and now - os.path.getmtime(p) > KEEP:
                    os.remove(p)
            for k in [k for k, v in _JOBS.items() if now - v.get("t", now) > KEEP]:
                _JOBS.pop(k, None)
        except Exception:                                                 # noqa: BLE001
            pass



_YTURL = re.compile(r"(?:youtu\.be/|youtube\.com/(?:watch\?(?:.*&)?v=|shorts/|live/|embed/))([A-Za-z0-9_-]{11})")


def _tikwm(url: str):
    import urllib.parse, urllib.request
    try:
        q = urllib.parse.urlencode({"url": url, "hd": 1})
        req = urllib.request.Request("https://www.tikwm.com/api/?" + q, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            d = json.loads(r.read().decode("utf8", "ignore"))
        if d.get("code") == 0:
            return d["data"]
    except Exception:                                                     # noqa: BLE001
        pass
    return None


# ───────────────────────────── web layer ─────────────────────────────
def make_app():
    from fastapi import FastAPI, Header, HTTPException, Query
    from fastapi.responses import FileResponse, JSONResponse
    from starlette.background import BackgroundTask

    API_KEY = os.environ.get("API_KEY", "")
    app = FastAPI(title="JackTik YT helper")
    threading.Thread(target=janitor, daemon=True).start()
    gate = threading.Semaphore(3)

    def auth(k):
        if not API_KEY or k != API_KEY:
            raise HTTPException(401, "bad key")

    @app.get("/health")
    @app.get("/api/health")
    def health():
        return {"ok": True, "cookies": bool(_cookie_file()), "ffmpeg": bool(ffmpeg())}

    @app.get("/info")
    @app.get("/api/info")
    def _info(id: str = "", url: str = "", x_key: str = Header("")):
        # YouTube (id=… or a youtube url) needs the key; TikTok (url=…) stays public like before
        vid = id
        if not vid and url:
            m = _YTURL.search(url)
            vid = m.group(1) if m else ""
        if vid:
            auth(x_key)
            if not _ID.match(vid):
                raise HTTPException(400, "bad id")
            try:
                return info(vid)
            except Exception as e:                                        # noqa: BLE001
                return JSONResponse({"error": str(e)[:400]}, status_code=502)
        if not url:
            return JSONResponse({"error": "پێویستە ?url=لینکەکە زیاد بکەیت"}, status_code=400)
        d = _tikwm(url)
        if not d:
            return JSONResponse({"error": "ڤیدیۆەکە نەدۆزرایەوە یان لینکەکە هەڵەیە"}, status_code=404)
        return {"status": "success", "title": d.get("title", ""), "author": (d.get("author") or {}).get("nickname", ""),
                "duration": d.get("duration", 0), "plays": d.get("play_count", 0), "likes": d.get("digg_count", 0),
                "comments": d.get("comment_count", 0), "shares": d.get("share_count", 0), "cover": d.get("cover", ""),
                "video_no_wm": d.get("play", ""), "video_wm": d.get("wmplay", ""), "audio": d.get("music", "")}

    def _tk(url, key, typ, extra=None):
        if not url:
            return JSONResponse({"error": "پێویستە ?url=لینکەکە زیاد بکەیت"}, status_code=400)
        d = _tikwm(url)
        if not d:
            return JSONResponse({"error": "ڤیدیۆەکە نەدۆزرایەوە یان لینکەکە هەڵەیە"}, status_code=404)
        r = {"status": "success", "url": d.get(key, ""), "type": typ}
        if extra:
            r.update(extra(d))
        return r

    @app.get("/api/video")
    def _tk_video(url: str = ""):
        return _tk(url, "play", "video_no_watermark")

    @app.get("/api/video_wm")
    def _tk_video_wm(url: str = ""):
        return _tk(url, "wmplay", "video_watermark")

    @app.get("/api/audio")
    def _tk_audio(url: str = ""):
        return _tk(url, "music", "audio_mp3", lambda d: {"title": (d.get("music_info") or {}).get("title", "")})

    @app.get("/")
    def _root():
        return {"name": "JackTik API", "version": "2.0", "author": "JACK", "channel": "@jack_721_mod",
                "endpoints": {"/api/info": "زانیاری ڤیدیۆ (تیک تۆک ?url= · یوتوب ?id= یان ?url=)",
                              "/api/video": "تیک تۆک بێ واتەرمارک", "/api/video_wm": "تیک تۆک بە واتەرمارک",
                              "/api/audio": "تیک تۆک MP3",
                              "/api/prepare · /api/status · /api/part": "یوتوب (پێویستی بە X-Key هەیە)"}}

    @app.post("/prepare")
    @app.post("/api/prepare")
    def _prep(id: str, h: int = 720, audio: int = 0, x_key: str = Header("")):
        auth(x_key)
        try:
            return prepare(id, h, bool(audio))
        except ValueError as e:
            raise HTTPException(400, str(e))

    @app.get("/status")
    @app.get("/api/status")
    def _status(id: str, h: int = 720, audio: int = 0, x_key: str = Header("")):
        auth(x_key)
        return status(id, h, bool(audio))

    @app.get("/part")
    @app.get("/api/part")
    def _part(id: str, h: int = 720, audio: int = 0, t: float = 0.0, x_key: str = Header("")):
        auth(x_key)
        if status(id, h, bool(audio)).get("state") != "ready":
            raise HTTPException(409, "not ready")
        import tempfile
        td = tempfile.mkdtemp(prefix="part_", dir=DATA_DIR)
        try:
            with gate:
                path, nxt, d, total, done = cut_part(id, h, bool(audio), float(t), td)
        except Exception as e:                                            # noqa: BLE001
            shutil.rmtree(td, ignore_errors=True)
            raise HTTPException(500, str(e)[:300])
        return FileResponse(path, media_type="audio/mp4" if audio else "video/mp4",
                            headers={"X-Next": str(nxt), "X-Done": "1" if done else "0", "X-Dur": str(round(d, 2)), "X-Total": str(round(total, 2))},
                            background=BackgroundTask(shutil.rmtree, td, True))

    return app


app = make_app() if os.environ.get("YTAPI_NO_APP") != "1" else None
