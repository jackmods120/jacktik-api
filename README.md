# yt_api — سێرڤەری یارمەتیدەری یوتوب (بۆ JackTik)

بۆچی؟ یوتوب IPی Vercel بلۆک دەکات ("Sign in to confirm you're not a bot"). ئەم سێرڤەرە لە شوێنێکی تر کار دەکات، ڤیدیۆکە خۆی دایدەبەزێنێت و دەیکات بە پارچەی ≤46MB، بۆتەکە تەنها پارچەکان وەردەگرێت و دەینێرێت بۆ تێلێگرام.

## 1) دابمەزرێنە (یەکێک)
- Render / Railway / Koyeb / Fly.io: ڕیپۆیەک دروست بکە لەگەڵ 3 فایلەکە (yt_api.py, requirements.txt, Dockerfile) و بە Docker دایبمەزرێنە.
- VPS: `docker build -t ytapi . && docker run -d -p 8000:8000 -e API_KEY=وشەی_نهێنی ytapi`
- کۆمپیوتەری ماڵەوە: `pip install -r requirements.txt` ← `API_KEY=xxx uvicorn yt_api:app --port 8000` + Cloudflare Tunnel.

## 2) Environment ی سێرڤەر
- `API_KEY` (پێویستە) — وشەیەکی نهێنی
- `YT_COOKIES` یان `YT_COOKIES_FILE` (دڵخواز) — کووکی یوتوب بە فۆرماتی Netscape
- `YT_PROXY` (دڵخواز) — پرۆکسی ڕێزیدێنشیاڵ

## 3) Vercel (بۆتەکە) — Environment Variables
- `YT_API_URL` = ناونیشانی سێرڤەر (بۆ نموونە https://ytapi.onrender.com)
- `YT_API_KEY` = هەمان API_KEY
Redeploy بکە.

## ئاگاداری
ئەگەر سێرڤەرەکە لە دیتاسێنتەر بێت (Render، Railway…) ڕەنگە یوتوب ئەویش بلۆک بکات. ئەو کاتە کووکی یان پرۆکسیی ڕێزیدێنشیاڵ یان کۆمپیوتەری ماڵەوە بەکاربهێنە.

## Vercel (بێ پارە) — تاقیکردنەوە
هەمان فۆڵدەر دەتوانرێت لەسەر Vercel دابنرێت (فایلەکانی `api/index.py` و `vercel.json` ئامادەن). endpointـەکان بە `/api/info` و `/api/part`… یش کار دەکەن.
ئەگەر `/api/info?id=...` هەڵەی "Sign in to confirm you're not a bot" دا، واتە یوتوب IPـی Vercel بلۆک کردووە؛ ئەو کاتە هەمان فۆڵدەر لەسەر Render دابنێ.
ئاگاداری: لەسەر Vercel ڤیدیۆی گەورە (کە زیاتر لە ~60 چرکە دابەزاندنی دەوێت) کار ناکات.

## یەک API بۆ هەردووکیان (تیک تۆک + یوتوب)
- تیک تۆک وەک پێشوو: `/api/info?url=` · `/api/video?url=` · `/api/video_wm?url=` · `/api/audio?url=` (بێ کلیل، هەمان وەڵام)
- یوتوب: `/api/info?id=` (یان `?url=` ی یوتوب) · `/api/prepare` · `/api/status` · `/api/part` (پێویستی بە `X-Key` هەیە)
- هەر دوو یەک پڕۆژەی Vercel دەبن: فایلەکانی ئەم فۆڵدەرە جێگەی فایلەکانی `jacktik-api` بگرنەوە (`api/index.py` ی کۆن بسڕەوە و ئەمە دابنێ).
