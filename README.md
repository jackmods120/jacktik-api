# 🎵 JackTik API — Vercel

> TikTok Downloader API — هۆستکراو لەسەر Vercel

![Python](https://img.shields.io/badge/Python-Serverless-blue)
![Vercel](https://img.shields.io/badge/Hosted-Vercel-black)

---

## Endpoints

| Endpoint | کارکردن |
|---|---|
| `GET /` | زانیاری API |
| `GET /api/info?url=` | هەموو زانیاریەکانی ڤیدیۆ |
| `GET /api/video?url=` | ڤیدیۆ بێ واتەرمارک |
| `GET /api/video_wm?url=` | ڤیدیۆ بە واتەرمارک |
| `GET /api/audio?url=` | ئۆدیۆ MP3 |

---

## نموونەی بەکارهێنان

```
GET https://jacktik.vercel.app/api/video?url=https://tiktok.com/@user/video/123
```

**وەڵام:**
```json
{
  "status": "success",
  "url": "https://...",
  "type": "video_no_watermark"
}
```

---

## دابمەزرێنە لە Vercel

1. ریپۆ لە GitHub دروست بکە
2. بڕۆ بۆ [vercel.com](https://vercel.com)
3. **Add New Project → Import Git Repository**
4. ریپۆکەت هەڵبژێرە
5. **Deploy** بکە ✅

---

**by JACK** | [@jack_721_mod](https://t.me/jack_721_mod)
