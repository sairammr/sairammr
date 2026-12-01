"""Builds every self-hosted SVG in assets/: dot-matrix portrait, radars, stat and repo cards.

    python scripts/build.py              # all of it (needs GITHUB_TOKEN or `gh auth token`)
    python scripts/build.py --portrait   # portrait only, no network

The portrait comes from img.png; projects from assets/projects.json.
"""
import json, math, os, subprocess, sys, urllib.request
from html import escape

USER = "sairammr"
A = "assets"
THEMES = {
    "dark": dict(bg="#0d1117", border="#30363d", text="#c9d1d9", muted="#8b949e", accent="#39d353", grid="#21262d"),
    "light": dict(bg="#ffffff", border="#d0d7de", text="#1f2328", muted="#57606a", accent="#1a7f37", grid="#eaeef2"),
}
FONT = "ui-sans-serif,-apple-system,Segoe UI,Helvetica,Arial,sans-serif"


def write(name, svg):
    with open(f"{A}/{name}", "w") as f:
        f.write(svg)


# --------------------------------------------------------------------------- portrait
def portrait(cols=96, cell=10):
    from PIL import Image, ImageOps
    im = Image.open("img.png").convert("RGBA")
    rows = round(cols * im.height / im.width)
    small = im.resize((cols, rows), Image.LANCZOS)
    luma = ImageOps.equalize(small.convert("RGB").convert("L"))
    w, h = cols * cell, rows * cell
    for theme in THEMES:
        css = "@keyframes rv{from{opacity:0;transform:scale(.4)}to{opacity:1;transform:none}}" \
              "g{animation:rv .5s ease-out both;transform-box:fill-box;transform-origin:center}"
        css += "".join(f".r{y}{{animation-delay:{y * 0.022:.3f}s}}" for y in range(rows))
        out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="Sairam M R, dot-matrix portrait"><style>{css}</style>']
        for y in range(rows):
            dots = []
            for x in range(cols):
                r, g, b, a = small.getpixel((x, y))
                if a < 128:
                    continue
                l = luma.getpixel((x, y)) / 255
                # Dark page: light tones get big dots. Light page: dark tones do.
                size = l if theme == "dark" else 1 - l
                rad = cell / 2 * (0.25 + 0.7 * size)
                if theme == "dark":  # lift the black mask so it still reads on #0d1117
                    r, g, b = (max(c, 70) for c in (r, g, b))
                dots.append(f'<circle cx="{x * cell + cell / 2:.0f}" cy="{y * cell + cell / 2:.0f}" r="{rad:.1f}" fill="#{r:02x}{g:02x}{b:02x}"/>')
            if dots:
                out.append(f'<g class="r{y}">{"".join(dots)}</g>')
        out.append("</svg>")
        write(f"portrait-{theme}.svg", "".join(out))


# --------------------------------------------------------------------------- github data
def gql(query):
    token = os.environ.get("GITHUB_TOKEN") or subprocess.run(["gh", "auth", "token"], capture_output=True, text=True).stdout.strip()
    req = urllib.request.Request("https://api.github.com/graphql", json.dumps({"query": query}).encode(),
                                 {"Authorization": f"bearer {token}", "Content-Type": "application/json"})
    data = json.load(urllib.request.urlopen(req))
    if "errors" in data:
        sys.exit(data["errors"])
    return data["data"]


def fetch():
    return gql(f"""{{user(login:"{USER}"){{
      followers{{totalCount}} pullRequests{{totalCount}}
      repositories(first:100,ownerAffiliations:OWNER,isFork:false){{totalCount nodes{{
        name description stargazerCount forkCount primaryLanguage{{name color}}
        }}}}}}}}""")["user"]


# --------------------------------------------------------------------------- radar
def radar(name, title, axes, values_text=False):
    n, size, cx, cy, R = len(axes), 440, 220, 232, 125
    pt = lambda i, v: (cx + R * v * math.sin(2 * math.pi * i / n), cy - R * v * math.cos(2 * math.pi * i / n))
    for theme, c in THEMES.items():
        s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" width="{size}" height="{size}" font-family="{FONT}" role="img" aria-label="{escape(title)}">',
             f'<rect x=".5" y=".5" width="{size - 1}" height="{size - 1}" rx="12" fill="{c["bg"]}" stroke="{c["border"]}"/>',
             f'<text x="{cx}" y="34" text-anchor="middle" font-size="15" font-weight="700" fill="{c["accent"]}">{escape(title)}</text>']
        for ring in (0.25, 0.5, 0.75, 1):
            s.append(f'<polygon points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in (pt(i, ring) for i in range(n)))}" fill="none" stroke="{c["grid"]}"/>')
        for i, (label, v) in enumerate(axes):
            x, y = pt(i, 1)
            s.append(f'<line x1="{cx}" y1="{cy}" x2="{x:.1f}" y2="{y:.1f}" stroke="{c["grid"]}"/>')
            lx, ly = pt(i, 1.17)
            anchor = "middle" if abs(lx - cx) < 10 else ("start" if lx > cx else "end")
            tail = f" {v:.0%}" if values_text else ""
            s.append(f'<text x="{lx:.1f}" y="{ly + 4:.1f}" text-anchor="{anchor}" font-size="12" fill="{c["text"]}">{escape(label)}<tspan fill="{c["muted"]}">{tail}</tspan></text>')
        poly = " ".join(f"{x:.1f},{y:.1f}" for x, y in (pt(i, max(v, .04)) for i, (_, v) in enumerate(axes)))
        s.append(f'<polygon points="{poly}" fill="{c["accent"]}" fill-opacity=".22" stroke="{c["accent"]}" stroke-width="2"/>')
        s += [f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" fill="{c["accent"]}"/>' for x, y in (pt(i, max(v, .04)) for i, (_, v) in enumerate(axes))]
        write(f"{name}-{theme}.svg", "".join(s) + "</svg>")


def lang_radar(user, limit=7):
    # Counted by repo's main language, not bytes: vendored C and committed venvs skew byte counts.
    total = {}
    for repo in user["repositories"]["nodes"]:
        if repo["primaryLanguage"] and repo["primaryLanguage"]["name"] != "Shell":
            total[repo["primaryLanguage"]["name"]] = total.get(repo["primaryLanguage"]["name"], 0) + 1
    top = sorted(total.items(), key=lambda kv: -kv[1])[:limit]
    peak = math.sqrt(top[0][1])
    radar("radar-langs", "Languages across my repos", [(k, math.sqrt(v) / peak) for k, v in top])


# --------------------------------------------------------------------------- cards
def wrap(text, width):
    lines, line = [], ""
    for word in text.split():
        if len(line) + len(word) + 1 > width:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    return lines + [line] if line else lines


STAR = "M8 .25a.75.75 0 01.673.418l1.882 3.815 4.21.612a.75.75 0 01.416 1.279l-3.046 2.97.719 4.192a.75.75 0 01-1.088.791L8 12.347l-3.766 1.98a.75.75 0 01-1.088-.79l.72-4.194L.818 6.374a.75.75 0 01.416-1.28l4.21-.611L7.327.668A.75.75 0 018 .25z"


def repo_cards(user):
    repos = {r["name"]: r for r in user["repositories"]["nodes"]}
    for p in json.load(open(f"{A}/projects.json"))["projects"]:
        r = repos[p["repo"]]
        lang = r["primaryLanguage"] or {"name": "", "color": "#8b949e"}
        lines = wrap(p.get("description") or r["description"] or "", 58)[:2]
        tags = "  ".join(p.get("tags", []))
        for theme, c in THEMES.items():
            s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 420 140" width="420" height="140" font-family="{FONT}" role="img" aria-label="{escape(p["repo"])}">',
                 f'<rect x=".5" y=".5" width="419" height="139" rx="10" fill="{c["bg"]}" stroke="{c["border"]}"/>',
                 f'<text x="18" y="32" font-size="15" font-weight="700" fill="{c["accent"]}">{escape(p["repo"])}</text>']
            if p.get("badge"):
                s.append(f'<text x="402" y="32" text-anchor="end" font-size="11" font-weight="600" fill="{c["muted"]}">{escape(p["badge"])}</text>')
            s += [f'<text x="18" y="{58 + 17 * i}" font-size="12" fill="{c["text"]}">{escape(l)}</text>' for i, l in enumerate(lines)]
            s.append(f'<circle cx="23" cy="117" r="5" fill="{lang["color"]}"/><text x="33" y="121" font-size="11" fill="{c["muted"]}">{escape(lang["name"])}</text>')
            s.append(f'<text x="402" y="121" text-anchor="end" font-size="11" fill="{c["muted"]}">{escape(tags)}</text>')
            if r["stargazerCount"]:
                s.append(f'<path transform="translate(120,110) scale(.75)" fill="{c["muted"]}" d="{STAR}"/><text x="135" y="121" font-size="11" fill="{c["muted"]}">{r["stargazerCount"]}</text>')
            write(f"card-{p['repo']}-{theme}.svg", "".join(s) + "</svg>")


def stats_card(user):
    rows = [
        ("Repositories", user["repositories"]["totalCount"]),
        ("Stars earned", sum(r["stargazerCount"] for r in user["repositories"]["nodes"])),
        ("Pull requests", user["pullRequests"]["totalCount"]),
        ("Followers", user["followers"]["totalCount"]),
    ]
    for theme, c in THEMES.items():
        s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 480 150" width="480" height="150" font-family="{FONT}" role="img" aria-label="GitHub statistics">',
             f'<rect x=".5" y=".5" width="479" height="149" rx="12" fill="{c["bg"]}" stroke="{c["border"]}"/>',
             f'<text x="24" y="36" font-size="15" font-weight="700" fill="{c["accent"]}">$ git stats --author sairammr</text>']
        for i, (label, v) in enumerate(rows):
            x, y = 24 + 228 * (i % 2), 76 + 40 * (i // 2)
            s.append(f'<text x="{x}" y="{y}" font-size="12" fill="{c["muted"]}">{label}</text>'
                     f'<text x="{x + 204}" y="{y}" text-anchor="end" font-size="16" font-weight="700" fill="{c["text"]}">{v}</text>')
        write(f"card-stats-{theme}.svg", "".join(s) + "</svg>")


if __name__ == "__main__":
    portrait()
    if "--portrait" in sys.argv:
        sys.exit()
    user = fetch()
    lang_radar(user)
    repo_cards(user)
    stats_card(user)
