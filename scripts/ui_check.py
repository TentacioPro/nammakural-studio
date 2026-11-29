"""UI gate (AGENTS.md I6): every studio screen at 1440/768/390 px, 0 console/page errors, 0 horizontal overflow.

Starts its own API on 127.0.0.1:8010 with a throwaway operator token (never printed) over a COPY of a studio
database, so screens show real recorded calls. Saves screenshots and the rendered HTML of each screen (for
`impeccable detect --json`) under evidence/ui/.

    python scripts/ui_check.py --db data/ui-check.db      (needs `pip install playwright` in that python)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WIDTHS = [1440, 768, 390]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--python", default=str(ROOT / ".venv" / "Scripts" / "python.exe"))
    ap.add_argument("--out", default=str(ROOT / "evidence" / "ui"))
    a = ap.parse_args()
    tok = "nks_ui_" + secrets.token_urlsafe(24)
    env = {**os.environ, "STUDIO_DB_PATH": a.db, "STUDIO_OPERATOR_TOKENS": "admin:" + hashlib.sha256(tok.encode()).hexdigest(),
           "STUDIO_SERVICE_TOKEN": secrets.token_urlsafe(40), "PYTHONIOENCODING": "utf-8"}
    env.pop("SARVAM_API_KEY", None)
    srv = subprocess.Popen([a.python, "-m", "uvicorn", "studio_api.app:app", "--host", "127.0.0.1", "--port", "8010"],
                           cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen("http://127.0.0.1:8010/healthz", timeout=1)
                break
            except Exception:
                time.sleep(0.5)
        from playwright.sync_api import sync_playwright

        out = Path(a.out)
        out.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request("http://127.0.0.1:8010/v1/calls?limit=5", headers={"Authorization": f"Bearer {tok}"})
        calls = json.loads(urllib.request.urlopen(req).read())["items"]
        req = urllib.request.Request("http://127.0.0.1:8010/v1/evals", headers={"Authorization": f"Bearer {tok}"})
        evals = json.loads(urllib.request.urlopen(req).read())["items"]
        screens = ["#/signin", "#/overview", "#/agents", "#/agents/civic-grievance", "#/agents/civic-grievance?tab=test",
                   "#/agents/helpline-guide", "#/calls", "#/evals", "#/postcall", "#/coverage", "#/coverage?layer=E"]
        if calls:
            screens.append(f"#/calls/{calls[0]['id']}")
        if evals:
            screens.append(f"#/evals/{evals[0]['id']}")
        results = []
        with sync_playwright() as p:
            b = p.chromium.launch()
            for w in WIDTHS:
                ctx = b.new_context(viewport={"width": w, "height": 900})
                page = ctx.new_page()
                errs: list[str] = []
                page.on("console", lambda m: errs.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)
                page.on("pageerror", lambda e: errs.append(f"pageerror: {e}"))
                page.goto("http://127.0.0.1:8010/")
                for s in screens:
                    errs.clear()
                    if s == "#/signin":
                        page.evaluate("sessionStorage.clear()")
                        page.goto("http://127.0.0.1:8010/#/signin")
                        page.wait_for_selector("#tok")
                    else:
                        page.evaluate(f"sessionStorage.setItem('nks.token', {json.dumps(tok)})")
                        page.goto(f"http://127.0.0.1:8010/{s}")
                        page.reload()
                        page.wait_for_load_state("networkidle")
                        page.wait_for_selector(".content", timeout=10000)
                        page.wait_for_timeout(400)
                    overflow = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
                    body = page.inner_text("body")
                    for junk in ("[object", "undefined", "NaN"):
                        if junk in body:
                            errs.append(f"rendered text contains {junk!r}")
                    name = s.strip("#/").replace("/", "_").replace("?", "_").replace("=", "-") or "root"
                    page.screenshot(path=str(out / f"{name}@{w}.png"), full_page=False)
                    if w == 1440:
                        (out / f"{name}.rendered.html").write_text(page.content(), encoding="utf-8")
                    results.append({"screen": s, "width": w, "overflow_px": overflow, "errors": list(errs)})
                if w == 1440:
                    # full civic flow through the UI: screen consent, typed complaint, screen confirm, typed seal word
                    errs.clear()
                    page.goto("http://127.0.0.1:8010/#/agents/civic-grievance?tab=test")
                    page.reload()
                    page.wait_for_selector("text=I agree")
                    page.click("text=I agree")
                    page.wait_for_selector("text=விவரங்கள் சேகரிக்கப்படுகிறது")
                    page.fill("#say", "அண்ணா நகர் டவர் பார்க் பின்னாடி தெருவிளக்கு ரெண்டு நாளா எரியல")
                    page.click("form button[type=submit]")
                    page.wait_for_selector("text=Confirm")
                    page.click("button:has-text('Confirm')")
                    page.wait_for_selector("text=உறுதி 1/2")
                    page.fill("#say", "உறுதி")
                    page.click("form button[type=submit]")
                    page.wait_for_selector(".nk-petition", timeout=10000)
                    pet = page.inner_text(".nk-petition")
                    ok = all(x in pet for x in ("Anna Nagar", "2 days", "NOT SENT", "gccservices.in"))
                    overflow = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
                    page.screenshot(path=str(out / "civic-flow-sealed@1440.png"), full_page=True)
                    if not ok:
                        errs.append("sealed petition missing expected facts")
                    results.append({"screen": "civic text flow to sealed petition", "width": w, "overflow_px": overflow, "errors": list(errs)})
                ctx.close()
            b.close()
        bad = [r for r in results if r["overflow_px"] > 0 or r["errors"]]
        summary = {"screens": len(screens), "widths": WIDTHS, "checks": len(results), "failures": bad}
        (out / "ui-check.json").write_text(json.dumps({"summary": summary, "results": results}, indent=1), encoding="utf-8")
        print(json.dumps(summary, indent=1))
        return 1 if bad else 0
    finally:
        srv.terminate()


if __name__ == "__main__":
    sys.exit(main())
