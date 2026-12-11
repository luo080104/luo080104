#!/usr/bin/env python3
"""Generate self-hosted dark/light GitHub Stats and Top Languages SVGs for luo080104.

Runs inside GitHub Actions with GITHUB_TOKEN so profile cards load reliably from
raw.githubusercontent.com with zero third-party Vercel rate limits.
"""

from __future__ import annotations

import json
import os
import urllib.request
from collections import defaultdict
from pathlib import Path
from typing import Any

USER = os.getenv("GITHUB_USER", "luo080104")
TOKEN = os.getenv("GITHUB_TOKEN", "")
OUT_DIR = Path(os.getenv("OUT_DIR", "dist"))

LANG_COLORS: dict[str, str] = {
    "Python": "#3572A5",
    "TypeScript": "#3178C6",
    "JavaScript": "#F1E05A",
    "HTML": "#E34C26",
    "CSS": "#563D7C",
    "Shell": "#89E051",
    "Jupyter Notebook": "#DA5B0B",
}


def gh_get(path: str) -> Any:
    url = f"https://api.github.com{path}"
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "luo080104-profile-stats"}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def gh_graphql(query: str, variables: dict[str, Any]) -> Any:
    if not TOKEN:
        return None
    body = json.dumps({"query": query, "variables": variables}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "luo080104-profile-stats",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def collect_metrics() -> dict[str, Any]:
    user = gh_get(f"/users/{USER}")
    repos = gh_get(f"/users/{USER}/repos?per_page=100&type=owner")

    own_repos = [r for r in repos if not r.get("fork")]
    total_stars = sum(int(r.get("stargazers_count", 0)) for r in repos)
    total_forks = sum(int(r.get("forks_count", 0)) for r in repos)

    lang_bytes: dict[str, int] = defaultdict(int)
    for r in own_repos:
        if r.get("name") == USER:
            continue
        langs = gh_get(f"/repos/{USER}/{r['name']}/languages")
        for lang, b in langs.items():
            # Skip raw archived HTML dumps in python- if Linguist cache hasn't updated yet
            if r["name"] == "python-" and lang == "HTML" and int(b) > 1_000_000:
                continue
            lang_bytes[lang] += int(b)

    total_commits = 0
    total_prs = 0
    total_issues = 0
    gql = gh_graphql(
        """
        query($login: String!) {
          user(login: $login) {
            contributionsCollection {
              totalCommitContributions
              restrictedContributionsCount
            }
            pullRequests(first: 1) { totalCount }
            issues(first: 1) { totalCount }
          }
        }
        """,
        {"login": USER},
    )
    if gql and gql.get("data") and gql["data"].get("user"):
        u = gql["data"]["user"]
        cc = u["contributionsCollection"]
        total_commits = int(cc["totalCommitContributions"]) + int(cc["restrictedContributionsCount"])
        total_prs = int(u["pullRequests"]["totalCount"])
        total_issues = int(u["issues"]["totalCount"])

    return {
        "login": USER,
        "public_repos": int(user.get("public_repos", len(repos))),
        "original_repos": len(own_repos),
        "followers": int(user.get("followers", 0)),
        "stars": total_stars,
        "forks": total_forks,
        "commits": total_commits,
        "prs": total_prs,
        "issues": total_issues,
        "languages": sorted(lang_bytes.items(), key=lambda x: -x[1])[:5],
    }


def render_stats_svg(m: dict[str, Any], dark: bool) -> str:
    bg = "#0d1117" if dark else "#ffffff"
    border = "#30363d" if dark else "#d0d7de"
    title = "#58a6ff" if dark else "#0969da"
    label = "#c9d1d9" if dark else "#24292f"
    val = "#f0f6fc" if dark else "#0f172a"
    accent = "#34d399" if dark else "#059669"
    sub = "#8b949e" if dark else "#57606a"
    ring_bg = "#21262d" if dark else "#eaeef2"

    rows = [
        ("Total Commits (1Y)", str(m["commits"])),
        ("Public Repositories", f"{m['public_repos']} ({m['original_repos']} original)"),
        ("Stars Earned", str(m["stars"])),
        ("Pull Requests / Issues", f"{m['prs']} / {m['issues']}"),
        ("Followers", str(m["followers"])),
    ]
    rows_svg = []
    for i, (k, v) in enumerate(rows):
        y = 74 + i * 24
        rows_svg.append(
            f'<text x="24" y="{y}" fill="{label}" font-size="13">{k}</text>'
            f'<text x="310" y="{y}" text-anchor="end" fill="{val}" font-size="13" font-weight="700">{v}</text>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="460" height="195" viewBox="0 0 460 195" role="img" aria-label="{m['login']} GitHub Stats">
  <rect x="0.5" y="0.5" width="459" height="194" rx="12" fill="{bg}" stroke="{border}"/>
  <g font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif">
    <text x="24" y="36" fill="{title}" font-size="16" font-weight="700">{m['login']}'s GitHub Stats</text>
    <line x1="24" y1="48" x2="310" y2="48" stroke="{border}" stroke-width="1"/>
    {''.join(rows_svg)}
    <g transform="translate(385, 102)">
      <circle cx="0" cy="0" r="42" fill="none" stroke="{ring_bg}" stroke-width="7"/>
      <circle cx="0" cy="0" r="42" fill="none" stroke="{accent}" stroke-width="7" stroke-dasharray="220 264" stroke-linecap="round" transform="rotate(-90)"/>
      <text x="0" y="5" text-anchor="middle" fill="{val}" font-size="20" font-weight="800">{m['commits']}</text>
      <text x="0" y="22" text-anchor="middle" fill="{sub}" font-size="10">COMMITS</text>
    </g>
  </g>
</svg>
"""


def render_langs_svg(m: dict[str, Any], dark: bool) -> str:
    bg = "#0d1117" if dark else "#ffffff"
    border = "#30363d" if dark else "#d0d7de"
    title = "#58a6ff" if dark else "#0969da"
    label = "#c9d1d9" if dark else "#24292f"
    sub = "#8b949e" if dark else "#57606a"

    langs = m["languages"] or [("Python", 1)]
    total = sum(b for _, b in langs) or 1

    bar_w = 412.0
    cur_x = 24.0
    bar_rects = []
    legend = []
    for idx, (lang, b) in enumerate(langs):
        pct = b / total
        w = max(2.0, bar_w * pct)
        color = LANG_COLORS.get(lang, "#38bdf8")
        bar_rects.append(f'<rect x="{cur_x:.1f}" y="58" width="{w:.1f}" height="10" fill="{color}"/>')
        cur_x += w

        col = idx % 2
        row = idx // 2
        lx = 24 + col * 212
        ly = 98 + row * 28
        legend.append(
            f'<circle cx="{lx + 5}" cy="{ly - 4}" r="5" fill="{color}"/>'
            f'<text x="{lx + 18}" y="{ly}" fill="{label}" font-size="13" font-weight="600">{lang}</text>'
            f'<text x="{lx + 188}" y="{ly}" text-anchor="end" fill="{sub}" font-size="12.5">{pct * 100:.1f}%</text>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="460" height="195" viewBox="0 0 460 195" role="img" aria-label="{m['login']} Top Languages">
  <defs>
    <clipPath id="bar-clip"><rect x="24" y="58" width="412" height="10" rx="5"/></clipPath>
  </defs>
  <rect x="0.5" y="0.5" width="459" height="194" rx="12" fill="{bg}" stroke="{border}"/>
  <g font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif">
    <text x="24" y="36" fill="{title}" font-size="16" font-weight="700">Most Used Languages (Original Repos)</text>
    <g clip-path="url(#bar-clip)">{''.join(bar_rects)}</g>
    {''.join(legend)}
  </g>
</svg>
"""


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    metrics = collect_metrics()
    (OUT_DIR / "stats-dark.svg").write_text(render_stats_svg(metrics, dark=True), encoding="utf-8")
    (OUT_DIR / "stats-light.svg").write_text(render_stats_svg(metrics, dark=False), encoding="utf-8")
    (OUT_DIR / "langs-dark.svg").write_text(render_langs_svg(metrics, dark=True), encoding="utf-8")
    (OUT_DIR / "langs-light.svg").write_text(render_langs_svg(metrics, dark=False), encoding="utf-8")
    print("Generated self-hosted profile SVGs:", json.dumps(metrics, ensure_ascii=False))


if __name__ == "__main__":
    main()
