from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route
from agents import run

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

app = Starlette(routes=[Route("/health", health), Route("/triage", triage, methods=["POST"])])
