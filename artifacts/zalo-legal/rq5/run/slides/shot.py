"""Draw the RQ5 slides to PNG. Usage: shot.py <out folder of build.py> [ms = a moment in the animation]"""
import glob, os, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

out, ms = Path(sys.argv[1]).resolve(), int(sys.argv[2]) if len(sys.argv) > 2 else None
base = """* { margin: 0 } body { font: 32px/1.2 sans-serif }
body > section { width: 1920px !important; height: 1080px !important; overflow: hidden !important; box-sizing: border-box !important; position: relative; isolation: isolate }
aside { display: none !important } p, h2 { overflow-wrap: break-word; text-wrap: pretty }"""
ids = ["rq5-cachdo", "rq5-ketqua", "rq5-rewrite"]
fonts = "https://fonts.googleapis.com/css2?family=Be+Vietnam+Pro:wght@400;600;700&family=Inter:wght@400;600;700&display=swap"
page_html = f'<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="{fonts}"><style>{base}{(out / "project/deck.css").read_text()}</style>' + "".join((out / f"project/slides/{i}.html").read_text() for i in ids)
(out / "preview.html").write_text(page_html)
exe = glob.glob(os.path.expanduser("~/.cache/ms-playwright/chromium_headless_shell-1254/*/chrome-headless-shell"))[0]
# text that leaves its slide canvas, or two pieces of text that touch
CHECK = """id => { const s = document.getElementById(id), b = s.getBoundingClientRect(), bad = [], ps = [...s.querySelectorAll('p,h2')].filter(e => !e.closest('aside')).map(e => { const r = document.createRange(); r.selectNodeContents(e); const q = r.getBoundingClientRect(); return {t: e.textContent.slice(0, 40), l: q.left - b.left, r: q.right - b.left, T: q.top - b.top, B: q.bottom - b.top} });
  for (const x of ps) if (x.l < 120 || x.r > 1800 || x.B > 1050) bad.push('edge: ' + x.t + ' ' + Math.round(x.r) + ',' + Math.round(x.B));
  for (let i = 0; i < ps.length; i++) for (let j = i + 1; j < ps.length; j++) { const a = ps[i], c = ps[j]; if (Math.min(a.r, c.r) - Math.max(a.l, c.l) > 2 && Math.min(a.B, c.B) - Math.max(a.T, c.T) > 8) bad.push('overlap: ' + a.t + ' | ' + c.t) }
  return bad }"""
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=exe)
    g = b.new_context(viewport={"width": 1920, "height": 1080}, java_script_enabled=True).new_page()
    g.goto("file://" + str(out / "preview.html"), wait_until="networkidle")
    print("fonts", g.evaluate("[document.fonts.check('600 24px Inter'), document.fonts.check('700 56px \"Be Vietnam Pro\"')]"))
    for i in ids:
        if ms is not None:
            g.evaluate("t => document.getAnimations().forEach(a => { a.pause(); a.currentTime = t })", ms)
        g.locator("#" + i).screenshot(path=str(out / f"{i}{'' if ms is None else '-' + str(ms)}.png"), animations="allow" if ms is not None else "disabled")
        print(i, g.evaluate(CHECK, i))
    b.close()
