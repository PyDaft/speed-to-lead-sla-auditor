#!/usr/bin/env python3
"""Render a skill architecture diagram from a JSON spec to HTML and PNG.

    python3 tools/diagram/render.py skills/<skill>/assets/architecture.json

Writes architecture.html and architecture.png next to the spec. PNG output
needs Playwright with Chromium (`pip install playwright && playwright install
chromium`); the skills themselves need neither.

Logos come from Simple Icons (CC0, https://simpleicons.org). Tools that Simple
Icons does not carry are drawn as a neutral letter badge, not as their logo.
Logos are trademarks of their owners and appear only to show compatibility.
"""
import base64
import html
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LOGOS = json.load(open(os.path.join(HERE, "logos.json")))

# Tools without a Simple Icons entry: letter badge in a neutral brand-adjacent tint.
BADGES = {
    "salesforce": ("Salesforce", "S", "#00A1E0"),
    "pipedrive": ("Pipedrive", "P", "#1A7A4C"),
    "slack": ("Slack", "#", "#4A154B"),
    "amplitude": ("Amplitude", "A", "#1E61F0"),
    "segment": ("Segment", "S", "#3D9A7A"),
    "rudderstack": ("RudderStack", "R", "#3B3B98"),
    "attio": ("Attio", "A", "#26262B"),
    "clay": ("Clay", "C", "#B8860B"),
    "excel": ("Excel / CSV", "X", "#217346"),
    "csv": ("CSV export", "≡", "#6B6B75"),
    "json": ("JSON", "{}", "#6B6B75"),
}
LABELS = {"gemini": "Gemini CLI", "claude": "Claude Code", "googlesheets": "Google Sheets",
          "googleanalytics": "GA4", "bigquery": "BigQuery", "githubactions": "GitHub Actions"}

INK = "#2F2F36"
MUTED = "#6B6B75"


def font_face():
    css = []
    for w in (400, 500, 600, 700):
        p = os.path.join(HERE, "fonts", f"outfit-latin-{w}-normal.woff2")
        b64 = base64.b64encode(open(p, "rb").read()).decode()
        css.append(
            f"@font-face{{font-family:Outfit;font-weight:{w};src:url(data:font/woff2;base64,{b64}) format('woff2');}}"
        )
    return "\n".join(css)


def chip(key):
    key = key.lower()
    if key in LOGOS:
        lg = LOGOS[key]
        icon = (f'<svg viewBox="0 0 24 24" width="15" height="15"><path fill="#{lg["hex"]}" '
                f'd="{lg["path"]}"/></svg>')
        label = LABELS.get(key, lg["title"])
    elif key in BADGES:
        label, letter, color = BADGES[key]
        icon = f'<span class="badge" style="background:{color}">{html.escape(letter)}</span>'
    else:
        label, icon = key, '<span class="badge" style="background:#9a9aa3">•</span>'
    return f'<span class="chip">{icon}<span>{html.escape(label)}</span></span>'


def esc(t):
    return html.escape(t)


def steps(items):
    out = []
    for i, s in enumerate(items):
        out.append(f'<li><span class="letter">{"abcdefgh"[i]}</span><span>{s}</span></li>')
    return '<ul class="steps">' + "".join(out) + "</ul>"


def groups(gs):
    out = []
    for g in gs:
        inner = "".join(chip(x) for x in g.get("items", []))
        inner += "".join(f'<span class="code">{esc(c)}</span>' for c in g.get("code", []))
        out.append(f'<div class="group"><div class="glabel">{esc(g["label"])}</div><div class="chips">{inner}</div></div>')
    return "".join(out)


def build(spec):
    p1, p2, p3, p4 = spec["panels"]
    arrows = spec["arrows"]
    impact = "".join(
        f'<div class="impact"><span class="dot" style="background:{c}"></span>{esc(t)}</div>'
        for t, c in zip(spec["impact"], ["#F7C9BE", "#D9D2F5", "#C5EBD6"])
    )
    blocks = "".join(
        f'<div class="block"><b>{esc(b["title"])}</b><span>{esc(b["body"])}</span></div>' for b in p2["blocks"]
    )
    stats = "".join(
        f'<div class="stat"><div class="big">{esc(s["big"])}</div><div class="small">{esc(s["small"])}</div></div>'
        for s in p4["stats"]
    )
    footer = '<span class="sep">•</span>'.join(f"<span>{esc(f)}</span>" for f in spec["footer"])

    def arrow(label):
        return f'<div class="arrow"><div class="alabel">{esc(label)}</div><div class="line">⟶</div></div>'

    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
{font_face()}
*{{box-sizing:border-box;margin:0;padding:0}}
body{{width:1400px;height:840px;background:#fff;font-family:Outfit,sans-serif;color:{INK};padding:30px 48px}}
.top{{display:flex;justify-content:space-between;gap:40px}}
.tag{{display:inline-block;background:#E9E6FA;color:#3A3570;border-radius:20px;padding:5px 14px;font-size:15px;font-weight:500;font-family:ui-monospace,Menlo,monospace}}
h1{{font-size:36px;font-weight:700;line-height:1.12;margin:14px 0 8px;letter-spacing:-0.4px;max-width:780px}}
h1 mark{{background:linear-gradient(180deg,transparent 52%,#DDF3A8 52%,#DDF3A8 92%,transparent 92%);color:inherit}}
.sub{{font-size:17px;color:{MUTED};max-width:760px;line-height:1.4}}
.impactbox{{width:372px;margin-top:4px}}
.impactbox .h{{font-size:12px;letter-spacing:1.2px;color:{MUTED};font-weight:600;margin-bottom:8px}}
.impact{{border:1px solid #E3E3E8;border-radius:10px;padding:9px 14px;margin-bottom:7px;font-size:16px;display:flex;align-items:center;gap:12px}}
.dot{{width:16px;height:16px;border-radius:50%}}
.row{{display:flex;align-items:stretch;margin-top:20px;height:478px}}
.panel{{flex:1;border-radius:16px;padding:18px 18px}}
.p1{{background:#EEF3FB}}.p2{{background:#F2EFFC}}.p3{{background:#EAF6EF}}.p4{{background:#FDF1EA}}
.ph{{display:flex;align-items:center;gap:10px;font-size:20px;font-weight:600}}
.num{{width:26px;height:26px;border-radius:50%;display:flex;align-items:center;justify-content:center;font-size:14px;font-weight:600}}
.p1 .num{{background:#DCE6F7}}.p2 .num{{background:#4B44B8;color:#fff}}.p3 .num{{background:#2F9E6A;color:#fff}}.p4 .num{{background:#F6D8C6}}
.psub{{font-size:14px;color:{MUTED};margin:4px 0 10px 36px;line-height:1.3}}
.mono{{font-family:ui-monospace,Menlo,monospace;color:{INK}}}
.steps{{list-style:none;font-size:14px;line-height:1.3}}
.steps li{{display:flex;gap:9px;margin-bottom:7px}}
.letter{{flex:none;width:18px;height:18px;border-radius:50%;border:1px solid #C9C9D2;font-size:11px;display:flex;align-items:center;justify-content:center;color:{MUTED};margin-top:1px}}
.group{{background:rgba(255,255,255,.55);border-radius:10px;padding:8px 10px;margin-top:8px}}
.glabel{{font-size:11px;letter-spacing:1px;color:{MUTED};font-weight:600;margin-bottom:6px;text-transform:uppercase}}
.chips{{display:flex;flex-wrap:wrap;gap:5px}}
.chip{{display:inline-flex;align-items:center;gap:5px;background:#fff;border:1px solid #E3E3E8;border-radius:14px;padding:3px 9px 3px 7px;font-size:12.5px}}
.badge{{width:15px;height:15px;border-radius:4px;color:#fff;font-size:9.5px;font-weight:700;display:inline-flex;align-items:center;justify-content:center}}
.code{{font-family:ui-monospace,Menlo,monospace;font-size:11.5px;background:#fff;border:1px solid #E3E3E8;border-radius:12px;padding:3px 9px}}
.block{{background:#fff;border:1px solid #E5E2F3;border-radius:10px;padding:8px 11px;margin-bottom:8px;font-size:12.5px;line-height:1.3}}
.block b{{display:block;font-size:14px;font-weight:600;margin-bottom:2px}}
.arrow{{width:72px;display:flex;flex-direction:column;align-items:center;justify-content:center;color:{MUTED}}}
.alabel{{font-size:11.5px;text-align:center;line-height:1.2;font-style:italic}}
.line{{font-size:26px;line-height:1}}
.stats{{display:grid;grid-template-columns:1fr 1fr;gap:7px}}
.stat{{background:#fff;border:1px solid #F0DFD3;border-radius:10px;padding:6px 10px}}
.big{{font-size:23px;font-weight:700;letter-spacing:-0.3px}}
.small{{font-size:11.5px;color:{MUTED};line-height:1.2}}
.spec{{background:#fff;border:1px solid #F0DFD3;border-radius:10px;padding:7px 10px;margin-top:6px;font-size:12.5px;line-height:1.3}}
.footer{{margin-top:22px;border-top:1px solid #E6E6EB;padding-top:14px;font-size:15px;color:{INK};display:flex;gap:14px;justify-content:center}}
.sep{{color:#B9B9C2}}
</style></head><body>
<div class="top"><div>
<span class="tag">&lt;/&gt; {esc(spec["tag"])}</span>
<h1>{esc(spec["title"])} <mark>{esc(spec["highlight"])}</mark></h1>
<p class="sub">{esc(spec["subtitle"])}</p>
</div><div class="impactbox"><div class="h">BUSINESS IMPACT</div>{impact}</div></div>
<div class="row">
<div class="panel p1"><div class="ph"><span class="num">1</span>{esc(p1["title"])}</div><div class="psub">{esc(p1["subtitle"])}</div>
{steps(p1["steps"])}{groups(p1["groups"])}</div>
{arrow(arrows[0])}
<div class="panel p2"><div class="ph"><span class="num">2</span>{esc(p2["title"])}</div><div class="psub">Deterministic Python:<br><span class="mono">{esc(p2["script"])}</span></div>
{blocks}</div>
{arrow(arrows[1])}
<div class="panel p3"><div class="ph"><span class="num">3</span>{esc(p3["title"])}</div><div class="psub">{esc(p3["subtitle"])}</div>
{groups([{"label": "Works with", "items": p3["works_with"]}])}<div style="height:10px"></div>{steps(p3["steps"])}</div>
{arrow(arrows[2])}
<div class="panel p4"><div class="ph"><span class="num">4</span>{esc(p4["title"])}</div><div class="psub">{esc(p4["subtitle"])}</div>
<div class="stats">{stats}</div><div class="spec">{p4["spec"]}</div>{groups(p4["groups"])}</div>
</div>
<div class="footer">{footer}</div>
</body></html>"""


def main(spec_path):
    spec = json.load(open(spec_path))
    out_dir = os.path.dirname(os.path.abspath(spec_path))
    stem = os.path.splitext(os.path.basename(spec_path))[0]
    html_path = os.path.join(out_dir, stem + ".html")
    open(html_path, "w", encoding="utf-8").write(build(spec))
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Wrote", html_path, "(install playwright to render the PNG)")
        return
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1400, "height": 840}, device_scale_factor=2)
        page.goto("file://" + html_path)
        page.wait_for_timeout(300)
        overflow = page.evaluate(
            "() => [...document.querySelectorAll('.panel')].map(p => p.scrollHeight - p.clientHeight)"
        )
        page.screenshot(path=os.path.join(out_dir, stem + ".png"), full_page=False)
        browser.close()
    print("Wrote", html_path, "and", stem + ".png; panel overflow px:", overflow)


if __name__ == "__main__":
    main(sys.argv[1])
