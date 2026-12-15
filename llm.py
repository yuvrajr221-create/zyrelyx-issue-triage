import os, httpx

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")

async def _gemini(prompt):
    key = os.environ["GEMINI_API_KEY"]
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.post(url, headers={"x-goog-api-key": key},
                         json={"contents": [{"parts": [{"text": prompt}]}]})
    r.raise_for_status()
    parts = r.json()["candidates"][0]["content"]["parts"]
    return "".join(p.get("text", "") for p in parts)

async def _groq(prompt):
    key = os.environ["GROQ_API_KEY"]
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.post("https://api.groq.com/openai/v1/chat/completions",
                         headers={"Authorization": f"Bearer {key}"},
                         json={"model": GROQ_MODEL,
                               "messages": [{"role": "user", "content": prompt}]})
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]

async def ask(prompt, prefer=None):
    errors = []
    table = {"gemini": (_gemini, "GEMINI_API_KEY"), "groq": (_groq, "GROQ_API_KEY")}
    order = [x.strip() for x in os.getenv("PROVIDER_ORDER", "gemini,groq").split(",") if x.strip() in table]
    order = order or ["gemini", "groq"]
    if prefer in table:
        order = [prefer] + [x for x in order if x != prefer]
    for name in order:
        fn, env = table[name]
        if env not in os.environ:
            continue
        try:
            return {"provider": name, "text": await fn(prompt)}
        except Exception as e:
            errors.append(f"{name}: {e}")
    raise RuntimeError("All providers failed: " + " | ".join(errors))
