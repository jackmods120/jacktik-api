from http.server import BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
import requests
import json

TIKWM_API = "https://www.tikwm.com/api/"


def fetch_tiktok(url):
    try:
        r = requests.get(TIKWM_API, params={"url": url, "hd": 1}, timeout=20)
        d = r.json()
        if d.get("code") == 0:
            return d["data"]
    except Exception:
        pass
    return None


def make_response(data, status=200):
    return {
        "statusCode": status,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*"
        },
        "body": json.dumps(data, ensure_ascii=False)
    }


class handler(BaseHTTPRequestHandler):

    def do_GET(self):
        parsed = urlparse(self.path)
        path   = parsed.path
        params = parse_qs(parsed.query)
        url    = params.get("url", [None])[0]

        # ── / ──────────────────────────────────────────────
        if path == "/":
            res = {
                "name":    "JackTik API",
                "version": "1.0",
                "author":  "JACK",
                "channel": "@jack_721_mod",
                "endpoints": {
                    "/api/info":     "هەموو زانیاریەکانی ڤیدیۆ",
                    "/api/video":    "ڤیدیۆ بێ واتەرمارک",
                    "/api/video_wm": "ڤیدیۆ بە واتەرمارک",
                    "/api/audio":    "ئۆدیۆ MP3",
                }
            }
            self._send(200, res)
            return

        # ── بررسی url ──────────────────────────────────────
        if not url:
            self._send(400, {"error": "پێویستە ?url=لینکەکە زیاد بکەیت"})
            return

        data = fetch_tiktok(url)
        if not data:
            self._send(404, {"error": "ڤیدیۆەکە نەدۆزرایەوە یان لینکەکە هەڵەیە"})
            return

        # ── /api/info ──────────────────────────────────────
        if path == "/api/info":
            self._send(200, {
                "status":      "success",
                "title":       data.get("title", ""),
                "author":      data.get("author", {}).get("nickname", ""),
                "duration":    data.get("duration", 0),
                "plays":       data.get("play_count", 0),
                "likes":       data.get("digg_count", 0),
                "comments":    data.get("comment_count", 0),
                "shares":      data.get("share_count", 0),
                "cover":       data.get("cover", ""),
                "video_no_wm": data.get("play", ""),
                "video_wm":    data.get("wmplay", ""),
                "audio":       data.get("music", ""),
            })

        # ── /api/video ─────────────────────────────────────
        elif path == "/api/video":
            self._send(200, {
                "status": "success",
                "url":    data.get("play", ""),
                "type":   "video_no_watermark"
            })

        # ── /api/video_wm ──────────────────────────────────
        elif path == "/api/video_wm":
            self._send(200, {
                "status": "success",
                "url":    data.get("wmplay", ""),
                "type":   "video_watermark"
            })

        # ── /api/audio ─────────────────────────────────────
        elif path == "/api/audio":
            self._send(200, {
                "status": "success",
                "url":    data.get("music", ""),
                "title":  data.get("music_info", {}).get("title", ""),
                "type":   "audio_mp3"
            })

        else:
            self._send(404, {"error": "Endpoint نەدۆزرایەوە"})

    def _send(self, status, data):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        pass  # لۆگ نەکات
