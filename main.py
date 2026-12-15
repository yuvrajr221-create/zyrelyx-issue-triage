import os
from starlette.applications import Starlette
from starlette.responses import JSONResponse, FileResponse
from starlette.routing import Route
import time
from agents import run

HITS = {}
LIMIT, WINDOW = 5, 3600
DAILY = {"day": 0, "n": 0}
DAILY_MAX = 150

def check_limit(request):
    ip = (request.headers.get("x-forwarded-for") or request.client.host).split(",")[0].strip()
    now = time.time()
    recent = [t for t in HITS.get(ip, []) if now - t < WINDOW]
    day = int(now // 86400)
    if DAILY["day"] != day:
        DAILY["day"], DAILY["n"] = day, 0
    if len(recent) >= LIMIT:
        return "Rate limit: 5 runs per hour per user. Try again later."
    if DAILY["n"] >= DAILY_MAX:
        return "Daily capacity reached. Try again tomorrow."
    recent.append(now)
    HITS[ip] = recent
    DAILY["n"] += 1
    return None

HERE = os.path.dirname(os.path.abspath(__file__))

async def home(request):
    return FileResponse(os.path.join(HERE, "index.html"))

async def sample(request):
    return FileResponse(os.path.join(HERE, "sample.json"), media_type="application/json")

async def health(request):
    return JSONResponse({"status": "ok"})

async def triage(request):
    msg = check_limit(request)
    if msg:
        return JSONResponse({"error": msg, "trace": []}, status_code=429)
    body = await request.json()
    trace = []
    try:
        result = await run(body["issue_url"], trace)
        return JSONResponse({"result": result, "trace": trace})
    except Exception as e:
        return JSONResponse({"error": str(e), "trace": trace}, status_code=500)

app = Starlette(routes=[Route("/", home), Route("/health", health), Route("/sample", sample),
                        Route("/triage", triage, methods=["POST"])])
