import json, re, difflib, httpx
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

def loose_replace(text, old, rep):
    lines = text.splitlines(True)
    ol = [l.strip() for l in old.strip().splitlines()]
    if not ol:
        return None
    hits = [i for i in range(len(lines) - len(ol) + 1)
            if [x.strip() for x in lines[i:i + len(ol)]] == ol]
    if len(hits) != 1:
        return None
    i = hits[0]
    ind = lines[i][:len(lines[i]) - len(lines[i].lstrip())]
    if ind and rep and not rep[:1].isspace():
        rep = "\n".join(ind + l if l.strip() else l for l in rep.splitlines())
    tail = "\n" if lines[i + len(ol) - 1].endswith("\n") else ""
    return "".join(lines[:i]) + rep.rstrip("\n") + tail + "".join(lines[i + len(ol):])

def apply_edits(contents, edits):
    if not isinstance(edits, list) or not edits:
        return False, "no edits given", ""
    new = dict(contents)
    for e in edits:
        f, old, rep = e.get("file"), e.get("old", ""), e.get("new", "")
        if f not in new:
            return False, "unknown file: " + str(f) + ". Use one of: " + ", ".join(contents), ""
        if not old:
            return False, "empty 'old' text", ""
        c = new[f].count(old)
        if c == 1:
            new[f] = new[f].replace(old, rep, 1)
            continue
        lr = loose_replace(new[f], old, rep)
        if lr is not None:
            new[f] = lr
            continue
        if c != 1:
            return False, "'old' text found " + str(c) + " times in " + f + "; copy it exactly so it matches once", ""
        new[f] = new[f].replace(old, rep, 1)
    diff = ""
    for f in contents:
        if new[f] != contents[f]:
            diff += "".join(difflib.unified_diff(
                contents[f].splitlines(True), new[f].splitlines(True), "a/" + f, "b/" + f))
    return True, "ok", diff

async def run(issue_url, trace):
    def log(agent, data):
        trace.append({"agent": agent, "data": data})

    m = re.match(r"https://github.com/([^/]+)/([^/]+)/issues/(\d+)", issue_url)
    if not m:
        raise ValueError("Send a GitHub issue URL")
    o, repo, n = m.groups()
    iss = (await gh(f"https://api.github.com/repos/{o}/{repo}/issues/{n}")).json()
    issue = iss["title"] + "\n" + (iss.get("body") or "")[:3000]

    tri, p = await ask_json(
        'Triage this issue. Return {"type":"bug|feature|question","priority":"low|med|high","summary":"..."}\n\n' + issue)
    log("triage", {**tri, "llm": p})

    tree = (await gh(f"https://api.github.com/repos/{o}/{repo}/git/trees/HEAD?recursive=1")).json()
    paths = [t["path"] for t in tree["tree"] if t["type"] == "blob"][:400]
    sel, p = await ask_json(
        'Pick up to 3 files most likely related to this issue. Return {"files":["path"]}\n\nIssue: '
        + issue + "\n\nFiles:\n" + "\n".join(paths))
    files = [f for f in sel.get("files", []) if f in paths][:3]
    log("search", {"files": files, "llm": p})

    contents, code = {}, ""
    for f in files:
        try:
            txt = (await gh(f"https://raw.githubusercontent.com/{o}/{repo}/HEAD/{f}")).text[:30000]
            contents[f] = txt
            code += "\n--- " + f + " ---\n" + txt
        except Exception as e:
            log("search", {"error": f + ": " + str(e)})

    feedback, fix, diff = "", {}, ""
    for attempt in range(1, 4):
        fix, p = await ask_json(
            "Fix the issue by editing the files below. Rules: plan is max 3 sentences; "
            "edits is a non-empty list; each edit has file (exact path), old (text copied EXACTLY "
            "from the file, enough lines to be unique), new (replacement). "
            'Return {"plan":"...","edits":[{"file":"path","old":"...","new":"..."}]}\n\nIssue: '
            + issue + "\n\nFiles:" + code + "\n\nFeedback from previous attempt: " + feedback)
        log("fix", {"attempt": attempt, "plan": fix.get("plan"),
                    "edits": len(fix.get("edits") or []), "llm": p})

        ok, msg, diff = apply_edits(contents, fix.get("edits"))
        log("verify", {"attempt": attempt, "applies": ok, "detail": msg})
        if not ok:
            feedback = "Edit could not be applied: " + msg
            continue

        rev, p = await ask_json(
            'Review this change critically. Return {"approved":true|false,"feedback":"..."}\n\nIssue: '
            + issue + "\n\nPlan: " + str(fix.get("plan")) + "\n\nDiff:\n" + diff)
        log("review", {"attempt": attempt, **rev, "llm": p})
        if rev.get("approved"):
            return {"triage": tri, "files": files, "fix": fix, "patch": diff,
                    "approved": True, "status": "approved"}
        feedback = rev.get("feedback", "")
    return {"triage": tri, "files": files, "fix": fix, "patch": diff,
            "approved": False, "status": "needs_human_review"}
