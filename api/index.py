import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
for p in (os.path.dirname(HERE), HERE):
    if p not in sys.path:
        sys.path.insert(0, p)
os.environ.setdefault("DATA_DIR", "/tmp/ytapi")
from yt_api import app as _fastapi  # noqa: E402


class _Fix:
    """If Vercel hands us the function path instead of the real one, treat it as '/'."""
    def __init__(self, a):
        self.a = a

    async def __call__(self, scope, receive, send):
        if scope.get("type") == "http" and scope.get("path") in ("/api/index", "/api/index.py", "/index", "/index.py"):
            scope = dict(scope, path="/", raw_path=b"/")
        await self.a(scope, receive, send)


app = _Fix(_fastapi)
