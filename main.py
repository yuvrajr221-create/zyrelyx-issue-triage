import os
from starlette.applications import Starlette
from starlette.responses import JSONResponse, FileResponse
from starlette.routing import Route
from agents import run

HERE = os.path.dirname(os.path.abspath(__file__))

async def home(request):
    return FileResponse(os.path.join(HERE, "index.html"))

async def health(request):
    return JSONResponse({"status": "ok"})

async def triage(request):
    body = await request.json()
    trace = []
    try:
        result = await run(body["issue_url"], trace)
        return JSONResponse({"result": result, "trace": trace})
    except Exception as e:
        return JSONResponse({"error": str(e), "trace": trace}, status_code=500)

app = Starlette(routes=[Route("/", home), Route("/health", health),
                        Route("/triage", triage, methods=["POST"])])
