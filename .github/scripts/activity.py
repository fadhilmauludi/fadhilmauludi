"""Render the Activity card (dark + light) from the GitHub GraphQL API.

Usage:
  GITHUB_TOKEN=... python activity.py <login> <out_dir>
  python activity.py <login> <out_dir> --data sample.json   # offline render
  python activity.py <login> <out_dir> --placeholder        # empty "syncing" state
"""
import datetime as dt
import json
import os
import sys
import urllib.request
from html import escape

SANS = "'Segoe UI', Inter, -apple-system, BlinkMacSystemFont, 'Helvetica Neue', Arial, sans-serif"
MONO = "ui-monospace, 'SF Mono', 'Cascadia Code', Consolas, 'Liberation Mono', monospace"

THEMES = {
    "dark": dict(card="#12162E", border="#252A4A", text="#F2F1FF", muted="#A3A7C7", faint="#6B7096",
                 tile="#171C38", line="#252A4A", accent="#FFB45C",
                 heat=["#1B2040", "#4A2F45", "#9C4A3C", "#E0763A", "#FFB45C"]),
    "light": dict(card="#FFFFFF", border="#E4E6F0", text="#14162B", muted="#565B7A", faint="#8A8FAD",
                  tile="#F7F8FC", line="#E4E6F0", accent="#E07A1F",
                  heat=["#EEF0F6", "#FCD9B6", "#F7AE6E", "#EA8536", "#C9581B"]),
}
LEVEL = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2, "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}

QUERY = """
query($login: String!) {
  user(login: $login) {
    followers { totalCount }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount contributionLevel } }
      }
    }
    repositories(ownerAffiliations: OWNER, isFork: false, first: 100, privacy: PUBLIC) {
      totalCount
      nodes {
        stargazerCount
        languages(first: 8, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
  }
}
"""


def fetch(login):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}", "Content-Type": "application/json",
                 "User-Agent": "profile-activity-card"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        payload = json.load(r)
    if payload.get("errors"):
        raise SystemExit(f"GraphQL error: {payload['errors']}")
    return payload["data"]["user"]


def summarize(user):
    cal = user["contributionsCollection"]["contributionCalendar"]
    days = [d for w in cal["weeks"] for d in w["contributionDays"]]
    # streaks (today may still be empty: don't break the current streak for it)
    longest = run = 0
    for d in days:
        run = run + 1 if d["contributionCount"] else 0
        longest = max(longest, run)
    current = 0
    for i, d in enumerate(reversed(days)):
        if d["contributionCount"]:
            current += 1
        elif i == 0:
            continue
        else:
            break
    best = max(days, key=lambda d: d["contributionCount"]) if days else None
    active = sum(1 for d in days if d["contributionCount"])
    langs, stars = {}, 0
    for repo in user["repositories"]["nodes"]:
        stars += repo["stargazerCount"]
        for e in repo["languages"]["edges"]:
            n = e["node"]["name"]
            if n in ("HTML", "CSS", "SCSS", "Jupyter Notebook", "Dockerfile", "Shell", "Batchfile", "ShaderLab", "HLSL"):
                continue
            langs.setdefault(n, [0, e["node"]["color"] or "#8A8FAD"])[0] += e["size"]
    total_size = sum(v[0] for v in langs.values()) or 1
    top = sorted(langs.items(), key=lambda kv: -kv[1][0])[:5]
    top = [(n, v[1], v[0] / total_size) for n, v in top if v[0] / total_size >= 0.01]
    return dict(weeks=cal["weeks"], total=cal["totalContributions"], current=current, longest=longest,
                best=best, active=active, repos=user["repositories"]["totalCount"], stars=stars,
                followers=user["followers"]["totalCount"], langs=top)


def placeholder():
    today = dt.date.today()
    start = today - dt.timedelta(days=today.weekday() + 1 + 52 * 7)
    weeks = []
    for w in range(53):
        weeks.append({"contributionDays": [
            {"date": str(start + dt.timedelta(days=w * 7 + i)), "contributionCount": 0, "contributionLevel": "NONE"}
            for i in range(7)]})
    return dict(weeks=weeks, total=None, current=None, longest=None, best=None, active=None,
                repos=None, stars=None, followers=None, langs=[])


def fmt(v):
    return "–" if v is None else f"{v:,}"


def render(s, theme):
    t = THEMES[theme]
    W, H = 1000, 412
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">']
    o.append('<style>.c{animation:in .5s ease-out both}@keyframes in{from{opacity:.0}to{opacity:1}}</style>')
    o.append(f'<rect x=".75" y=".75" width="{W-1.5}" height="{H-1.5}" rx="16" fill="{t["card"]}" stroke="{t["border"]}" stroke-width="1.5"/>')

    # stat tiles
    tiles = [
        ("CONTRIBUTIONS", fmt(s["total"]), "in the last year"),
        ("CURRENT STREAK", fmt(s["current"]), "days in a row"),
        ("LONGEST STREAK", fmt(s["longest"]), "days, past year"),
        ("ACTIVE DAYS", fmt(s["active"]), f"{fmt(s['repos'])} public repos"),
    ]
    tw, gap, x0, y0 = 227, 12, 28, 26
    for i, (label, value, sub) in enumerate(tiles):
        x = x0 + i * (tw + gap)
        o.append(f'<rect x="{x}" y="{y0}" width="{tw}" height="96" rx="12" fill="{t["tile"]}" stroke="{t["line"]}"/>')
        o.append(f'<text x="{x+18}" y="{y0+28}" font-family="{MONO}" font-size="11" letter-spacing="1.4" fill="{t["faint"]}">{label}</text>')
        col = t["accent"] if i == 1 else t["text"]
        o.append(f'<text x="{x+17}" y="{y0+66}" font-family="{SANS}" font-size="34" font-weight="700" letter-spacing="-1" fill="{col}">{value}</text>')
        o.append(f'<text x="{x+18}" y="{y0+84}" font-family="{SANS}" font-size="12.5" fill="{t["muted"]}">{escape(sub)}</text>')

    # heatmap
    hx, hy, cs, cg = 98, 176, 13, 3
    weeks = s["weeks"][-53:]
    last_month = None
    for wi, w in enumerate(weeks):
        first = w["contributionDays"][0]["date"]
        m = dt.date.fromisoformat(first).strftime("%b")
        if m != last_month and wi < len(weeks) - 2:
            if last_month is not None or dt.date.fromisoformat(first).day <= 7:
                o.append(f'<text x="{hx + wi*(cs+cg)}" y="{hy-10}" font-family="{SANS}" font-size="11.5" fill="{t["faint"]}">{m}</text>')
            last_month = m
        for d in w["contributionDays"]:
            wd = (dt.date.fromisoformat(d["date"]).weekday() + 1) % 7  # Sunday = 0
            lvl = LEVEL.get(d["contributionLevel"], 0)
            o.append(f'<rect x="{hx + wi*(cs+cg)}" y="{hy + wd*(cs+cg)}" width="{cs}" height="{cs}" rx="3.5" fill="{t["heat"][lvl]}">'
                     f'<title>{d["contributionCount"]} on {d["date"]}</title></rect>')
    for wd, lbl in [(1, "Mon"), (3, "Wed"), (5, "Fri")]:
        o.append(f'<text x="58" y="{hy + wd*(cs+cg) + 10.5}" font-family="{SANS}" font-size="11" fill="{t["faint"]}">{lbl}</text>')
    ly = hy + 7 * (cs + cg) + 16
    lx = W - 28 - 5 * 15 - 70
    o.append(f'<text x="{lx-8}" y="{ly+10}" text-anchor="end" font-family="{SANS}" font-size="11.5" fill="{t["faint"]}">Less</text>')
    for i, c in enumerate(t["heat"]):
        o.append(f'<rect x="{lx + i*15}" y="{ly}" width="12" height="12" rx="3" fill="{c}"/>')
    o.append(f'<text x="{lx + 5*15 + 4}" y="{ly+10}" font-family="{SANS}" font-size="11.5" fill="{t["faint"]}">More</text>')
    if s["best"] and s["best"]["contributionCount"]:
        bd = dt.date.fromisoformat(s["best"]["date"]).strftime("%d %b %Y").lstrip("0")
        o.append(f'<text x="28" y="{ly+10}" font-family="{SANS}" font-size="12" fill="{t["muted"]}">Busiest day: '
                 f'<tspan fill="{t["text"]}" font-weight="600">{s["best"]["contributionCount"]} contributions</tspan> on {bd}</text>')
    elif s["total"] is None:
        o.append(f'<text x="28" y="{ly+10}" font-family="{SANS}" font-size="12" fill="{t["muted"]}">Syncing with GitHub…</text>')

    # languages
    by = 352
    o.append(f'<line x1="28" y1="{by-18}" x2="{W-28}" y2="{by-18}" stroke="{t["line"]}"/>')
    o.append(f'<text x="28" y="{by+4}" font-family="{MONO}" font-size="11" letter-spacing="1.4" fill="{t["faint"]}">MOST USED</text>')
    bx, bw = 130, W - 28 - 130
    if s["langs"]:
        o.append(f'<clipPath id="bar"><rect x="{bx}" y="{by-6}" width="{bw}" height="10" rx="5"/></clipPath><g clip-path="url(#bar)">')
        acc = 0.0
        tot = sum(p for _, _, p in s["langs"])
        for n, c, p in s["langs"]:
            w = bw * p / tot
            o.append(f'<rect x="{bx+acc:.1f}" y="{by-6}" width="{w+0.5:.1f}" height="10" fill="{c}"/>')
            acc += w
        o.append('</g>')
        lx = bx
        for n, c, p in s["langs"]:
            label = f"{escape(n)} {p/tot*100:.0f}%"
            o.append(f'<circle cx="{lx+5}" cy="{by+26}" r="5" fill="{c}"/>'
                     f'<text x="{lx+16}" y="{by+30}" font-family="{SANS}" font-size="12.5" fill="{t["muted"]}">{label}</text>')
            lx += len(label) * 7.2 + 34
    else:
        o.append(f'<rect x="{bx}" y="{by-6}" width="{bw}" height="10" rx="5" fill="{t["tile"]}" stroke="{t["line"]}"/>')
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%d %b %Y").lstrip("0")
    o.append(f'<text x="{W-28}" y="{by+30}" text-anchor="end" font-family="{MONO}" font-size="10.5" fill="{t["faint"]}">updated {stamp}</text>')
    o.append('</svg>')
    return "\n".join(o)


def main():
    login, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    if "--placeholder" in sys.argv:
        s = placeholder()
    elif "--data" in sys.argv:
        s = summarize(json.load(open(sys.argv[sys.argv.index("--data") + 1])))
    else:
        s = summarize(fetch(login))
    for theme in THEMES:
        with open(os.path.join(out, f"activity-{theme}.svg"), "w") as f:
            f.write(render(s, theme))
    print("rendered", {k: v for k, v in s.items() if k not in ("weeks",)})


if __name__ == "__main__":
    main()
