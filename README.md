# ⚡ Issue Triage Agents

**AI agents that fix GitHub issues, then check their own work.**

Paste a public issue URL. Five steps run live: triage, search, fix, verify, review. If the fix does not hold up, the agents retry with real feedback. If they still cannot produce a safe fix, they say **"needs human review"** instead of guessing.

**🔴 Live demo:** https://zyrelyx-issue-triage.onrender.com
**⚡ Instant sample** loads a saved real run in one tap. **Run agents** runs a live one.
**Try this issue:** https://github.com/yuvrajr221-create/triage-demo/issues/1

## Why it is different

- **A second company's model reviews the fix.** Fix runs on Gemini, review runs on Groq. One model's blind spot does not get a free pass.
- **A code step sits between the fix and the review.** The verifier applies the edits to the real file, rejects anything that does not match or changes nothing, and syntax-checks edited Python. The diff is built by code, not by the model.
- **It knows when to stop.** Rejected fixes end as `needs_human_review` with no patch. On nDspec issue #143, the reviewer blocked a plausible but wrong "typo" fix.
- **It survives provider outages.** Automatic failover between Gemini and Groq, configurable order, and model names in environment variables (both providers retired models while this was being built).
- **It is safe to leave public.** 5 runs per hour per IP, a daily cap, issue text treated as untrusted data, and an uptime monitor with an instant saved run so judges never wait for a cold start.
- **Built entirely on a phone**, in Termux.

## Pipeline

1. **Triage agent**: bug, feature or question, plus priority.
2. **Search agent**: reads the repo tree and picks the files involved.
3. **Fix agent**: proposes exact `old -> new` edits (not a free-form diff).
4. **Verify (code, not an LLM)**: applies the edits, handles whitespace differences and repeated matches (`occurrence`), rejects no-op edits, runs `ast.parse` on edited `.py` files. Failures go back to the fix agent as concrete feedback.
5. **Review agent**: critiques the diff on a different provider and approves or rejects.
6. Up to 3 attempts. Final status: `approved`, `needs_human_review` or `already_resolved`.

Every step is logged in a trace the UI shows live: agent, attempt, and which LLM answered.

**What "approved" means:** the patch applies cleanly, Python still parses, and a second model agrees. Read the diff before merging.

## Stack

Python, Starlette, uvicorn, httpx, Gemini and Groq APIs, deployed on Render. One static HTML page for the UI.

## Run locally

    pip install -r requirements.txt
    export GEMINI_API_KEY=your_key
    export GROQ_API_KEY=your_key
    export GITHUB_TOKEN=optional_read_only_token
    uvicorn main:app --port 8000

Open http://localhost:8000. Optional settings: `PROVIDER_ORDER`, `REVIEW_PROVIDER`, `GEMINI_MODEL`, `GROQ_MODEL`.

## Files

- `llm.py`: LLM client, provider order and failover
- `agents.py`: agent pipeline, edit verification, retry loop
- `main.py`: HTTP server, rate limiting, `/sample`, `/health`
- `index.html`: UI
- `sample.json`: saved real run behind Instant sample

## Roadmap

Run each project's own tests as an extra verifier, open pull requests directly, treat repository files as untrusted input, and publish a benchmark on 20 real issues.
