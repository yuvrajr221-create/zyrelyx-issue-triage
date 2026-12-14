import json, re, httpx
from llm import ask

async def ask_json(prompt, tries=3):
    last = ""
    for _ in range(tries):
        r = await ask(prompt + "\n\nReply with ONLY valid JSON.")
        t = re.sub(r"^```(json)?|```$", "", r["text"].strip(), flags=re.M).strip()
        try:
            return json.loads(t), r["provider"]
        except Exception as e:
            last = str(e)
            prompt += "\n\nYour last reply was not valid JSON. Try again."
    raise ValueError("bad JSON: " + last)

async def gh(url):
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as c:
        r = await c.get(url, headers={"User-Agent": "zy-agent"})
    r.raise_for_status()
    return r

import tempfile, subprocess, os

async def verify_patch(o, repo, files, patch):
    if not patch.strip():
        return False, "empty patch"
    with tempfile.TemporaryDirectory() as d:
        for f in files:
            try:
                txt = (await gh(f"https://raw.githubusercontent.com/{o}/{repo}/HEAD/{f}")).text
            except Exception:
                continue
            p = os.path.join(d, f)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, "w").write(txt)
        r = subprocess.run(["git", "apply", "--check", "--recount", "-"],
                           input=patch + "\n", text=True, cwd=d, capture_output=True)
        return r.returncode == 0, (r.stderr.strip()[:500] or "ok")

async def run(issue_url, trace):
    def log(agent, data):
        trace.append({"agent": agent, "data": data})

    m = re.match(r"https://github.com/([^/]+)/([^/]+)/issues/(\d+)", issue_url)
    if not m:
        raise ValueError("Send a GitHub issue URL")
    o, repo, n = m.groups()
    iss = (await gh(f"https://api.github.com/repos/{o}/{repo}/issues/{n}")).json()
    issue = f"{iss['title']}\n{(iss.get('body') or '')[:3000]}"

    tri, p = await ask_json(
        f'Triage this issue. Return {{"type":"bug|feature|question","priority":"low|med|high","summary":"..."}}\n\n{issue}')
    log("triage", {**tri, "llm": p})

    tree = (await gh(f"https://api.github.com/repos/{o}/{repo}/git/trees/HEAD?recursive=1")).json()
    paths = [t["path"] for t in tree["tree"] if t["type"] == "blob"][:400]
    sel, p = await ask_json(
        f'Pick up to 3 files most likely related to this issue. Return {{"files":["path"]}}\n\nIssue: {issue}\n\nFiles:\n' + "\n".join(paths))
    files = [f for f in sel.get("files", []) if f in paths][:3]
    log("search", {"files": files, "llm": p})

    code = ""
    for f in files:
        try:
            txt = (await gh(f"https://raw.githubusercontent.com/{o}/{repo}/HEAD/{f}")).text[:4000]
            code += f"\n--- {f} ---\n{txt}"
        except Exception as e:
            log("search", {"error": f"{f}: {e}"})

    feedback = ""
    for attempt in range(1, 4):
        fix, p = await ask_json(
            f'Propose a fix. Rules: think silently, plan is max 3 sentences, patch MUST be a non-empty unified diff touching only the given files, address reviewer feedback directly. Return {{"plan":"...","patch":"unified diff"}}\n\nIssue: {issue}\n\nCode:{code}\n\nReviewer feedback: {feedback}')
        log("fix", {"attempt": attempt, "plan": fix.get("plan"), "llm": p})
        ok, msg = await verify_patch(o, repo, files, str(fix.get("patch", "")))
        log("verify", {"attempt": attempt, "applies": ok, "detail": msg})
        if not ok:
            feedback = "Patch failed git apply --check: " + msg
            continue
        rev, p = await ask_json(
            f'Review this fix critically. Return {{"approved":true|false,"feedback":"..."}}\n\nIssue: {issue}\n\nFix: {json.dumps(fix)}')
        log("review", {"attempt": attempt, **rev, "llm": p})
        if rev.get("approved"):
            return {"triage": tri, "files": files, "fix": fix, "approved": True}
        feedback = rev.get("feedback", "")
    return {"triage": tri, "files": files, "fix": fix, "approved": False, "status": "needs_human_review"}
