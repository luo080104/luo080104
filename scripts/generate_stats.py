"""Generate light and dark profile cards using first-party GitHub data."""

from __future__ import annotations

import json
import os
import urllib.request
from collections import defaultdict
from html import escape
from pathlib import Path
from typing import Any

USER = os.getenv("GITHUB_USER", "luo080104")
TOKEN = os.getenv("GITHUB_TOKEN", "")
OUT_DIR = Path(os.getenv("OUT_DIR", "dist"))


def gh_get(path: str) -> Any:
    url = f"https://api.github.com{path}"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "luo080104-profile-stats",
    }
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


def public_repos() -> list[dict[str, Any]]:
    """Return the user's public repositories, regardless of token visibility."""
    page = 1
    repos = {}
    while True:
        batch = gh_get(
            f"/users/{USER}/repos?type=owner&sort=full_name&per_page=100&page={page}"
        )
        for repo in batch:
            if not repo["private"] and repo.get("visibility", "public") == "public":
                repos[repo["name"]] = repo
        if len(batch) < 100:
            return list(repos.values())
        page += 1


def year_commits() -> int | None:
    """GitHub's native commit metric for its default one-year window."""
    query = """
        query($login: String!) {
          user(login: $login) {
            contributionsCollection {
              totalCommitContributions
            }
          }
        }
    """
    try:
        data = gh_graphql(query, {"login": USER})
        if not data or data.get("errors"):
            return None
        contributions = data["data"]["user"]["contributionsCollection"]
        return int(contributions["totalCommitContributions"])
    except (OSError, KeyError, TypeError, ValueError):
        return None


def collect_metrics() -> dict[str, Any]:
    user = gh_get(f"/users/{USER}")
    repos = public_repos()
    owned = [repo for repo in repos if not repo["fork"]]
    counts: dict[str, int] = defaultdict(int)
    for repo in owned:
        if repo["name"].casefold() == USER.casefold():
            continue
        # Use the official Linguist breakdown, including each repo's .gitattributes.
        languages = gh_get(f"/repos/{USER}/{repo['name']}/languages")
        for language, num_bytes in languages.items():
            counts[language] += int(num_bytes)
    return {
        "login": USER,
        "public_repos": int(user["public_repos"]),
        "original_repos": len(owned),
        "followers": int(user["followers"]),
        "stars": sum(int(r["stargazers_count"]) for r in owned),
        "commits": year_commits(),
        "languages": sorted(counts.items(), key=lambda pair: (-pair[1], pair[0])),
    }


def language_rows(totals: list[tuple[str, int]]) -> list[tuple[str, int]]:
    """Show the top five without discarding the denominator's long tail."""
    visible = [(name, size) for name, size in totals if size > 0]
    if len(visible) <= 5:
        return visible
    return visible[:5] + [("Other", sum(size for _, size in visible[5:]))]


def theme(dark: bool) -> tuple[str, ...]:
    if dark:
        return "#102c29", "#35554c", "#fff4d6", "#c7ded2", "#ffbf77", "#8accb0"
    return "#fcf7eb", "#d9ccab", "#113d34", "#435f56", "#a64024", "#247463"


def text(x, y, content, color, size=16, weight=400, anchor="start") -> str:
    return (
        f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" '
        f'font-weight="{weight}" text-anchor="{anchor}">{escape(str(content))}</text>'
    )


def card(title: str, body: str, dark: bool) -> str:
    paper, border, ink, _, accent, _ = theme(dark)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="480" height="206"
    viewBox="0 0 480 206" role="img" aria-labelledby="title">
  <title id="title">{escape(title)}</title>
  <rect width="478" height="204" x="1" y="1" rx="16" fill="{paper}" stroke="{border}" stroke-width="1.5"/>
  <g font-family="Arial, Helvetica, sans-serif">
    <path d="M28 19l7 9-7 9-7-9Z" fill="{accent}"/>
    {text(46, 35, title, ink, 21, 700)}
    <path d="M22 51H458" fill="none" stroke="{border}"/>
    {body}
  </g>
</svg>
"""


def render_stats_svg(m: dict[str, Any], dark: bool) -> str:
    _, border, ink, muted, accent, secondary = theme(dark)
    count = f"{m['commits']:,}" if m["commits"] is not None else "—"
    body = [
        text(24, 105, count, accent, 48 if len(count) <= 6 else 34, 700),
        text(25, 131, "Commit contributions", ink, 16, 600),
        text(25, 154, "Past 12 months", muted, 15),
        f'<path d="M221 69V186" stroke="{border}"/>',
        f'<path d="M26 177H150" stroke="{border}"/><circle cx="155" cy="177" r="3" fill="{secondary}"/>',
    ]
    for i, (name, value) in enumerate(
        [
            ("Public repositories", m["public_repos"]),
            ("Non-forks", m["original_repos"]),
            ("Stars on non-forks", m["stars"]),
            ("Followers", m["followers"]),
        ]
    ):
        y = 84 + i * 32
        body.append(text(242, y, name, muted))
        body.append(text(455, y, f"{value:,}", ink, 18, 700, "end"))
    return card("GitHub activity", "".join(body), dark)


def render_langs_svg(m: dict[str, Any], dark: bool) -> str:
    _, _, ink, muted, _, _ = theme(dark)
    shades = (
        ["#85c7a7", "#ffc274", "#72bed5", "#ec8769", "#c8abdc", "#87a69b"]
        if dark
        else ["#236655", "#cf8526", "#447e95", "#ad4c36", "#8366a1", "#99ad9e"]
    )
    rows = language_rows(m["languages"])
    total = sum(size for _, size in rows)
    if total == 0:
        return card(
            "Languages by bytes",
            text(23, 111, "No language data available", muted),
            dark,
        )
    bar, legend = [], []
    left = 22
    for idx, (name, size) in enumerate(rows):
        fraction = size / total
        width = fraction * 436
        color = shades[idx]
        bar.append(
            f'<rect x="{left:.4f}" y="69" width="{width:.4f}" height="12" fill="{color}"/>'
        )
        left += width
        x, y = 29 + (idx % 2) * 226, 112 + (idx // 2) * 34
        pct = f"{fraction:.1%}" if fraction >= 0.001 else "<0.1%"
        label = name if len(name) <= 17 else name[:16] + "…"
        legend.extend(
            [
                f'<circle cx="{x}" cy="{y - 5}" r="6" fill="{color}"/>',
                text(x + 14, y, label, ink, 14 if len(label) >= 13 else 16, 600),
                text(x + 199, y, pct, muted, 15, 400, "end"),
            ]
        )
    body = (
        '<defs><clipPath id="bar"><rect x="22" y="69" width="436" height="12" rx="6"/></clipPath></defs>'
        + '<g clip-path="url(#bar)">'
        + "".join(bar)
        + "</g>"
        + "".join(legend)
    )
    return card("Languages by bytes", body, dark)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    metrics = collect_metrics()
    (OUT_DIR / "stats-dark.svg").write_text(
        render_stats_svg(metrics, dark=True), encoding="utf-8"
    )
    (OUT_DIR / "stats-light.svg").write_text(
        render_stats_svg(metrics, dark=False), encoding="utf-8"
    )
    (OUT_DIR / "langs-dark.svg").write_text(
        render_langs_svg(metrics, dark=True), encoding="utf-8"
    )
    (OUT_DIR / "langs-light.svg").write_text(
        render_langs_svg(metrics, dark=False), encoding="utf-8"
    )
    print(
        "Generated self-hosted profile SVGs:", json.dumps(metrics, ensure_ascii=False)
    )


if __name__ == "__main__":
    main()
