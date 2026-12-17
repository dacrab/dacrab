#!/usr/bin/env python3
"""Generate README.md from README.gtpl using GitHub API data."""
import json, os, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

API = "https://api.github.com"

# Missing, private, archived and forked repos are skipped.
FEATURED = [
    "fastfetch-config",
    "craftops",
    "dacrab.github.io",
    "dragon-blaze",
    "clubOS",
    "telestash",
]

MORE = [
    "topos",
    "reddit-gallery-dl",
    "portlane",
    "fade-in",
]

BLURBS = {
    "clubOS": "POS, bookings, and staff management for clubs and venues.",
    "telestash": "Android gallery that turns Telegram Saved Messages into unlimited photo storage.",
    "craftops": "Go CLI that updates Modrinth mods, backs up, and manages Minecraft servers.",
    "dragon-blaze": "2D action platformer built in Unity with wall jumps, dashes, and four levels.",
    "dacrab.github.io": "Personal portfolio built with Astro, Tailwind CSS, and GSAP.",
    "fastfetch-config": "Clean, minimal FastFetch configuration for Linux and Windows.",
    "topos": "Multi-tenant real estate SaaS with agency sites and a back office.",
    "reddit-gallery-dl": "Go CLI and web app for downloading Reddit galleries, GIFs, and videos.",
    "portlane": "Client portal for freelancers with projects, time tracking, and invoices.",
    "fade-in": "Barbershop booking platform for customers and shop owners.",
}

def fetch(path: str, token: str):
    url = path if path.startswith("http") else f"{API}{path}"
    req = Request(url, headers={
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "readme-gen",
    })
    try:
        with urlopen(req, timeout=30) as r:
            return json.load(r)
    except (URLError, json.JSONDecodeError) as e:
        print(f"Warning: {url} — {e}", file=sys.stderr)
        return None


def is_public(repo) -> bool:
    return bool(repo) and not any(
        repo.get(key) for key in ("private", "archived", "fork")
    )


def cut(text: str, n: int) -> str:
    text = " ".join(text.split())
    if len(text) <= n:
        return text
    head = text[:n - 1]
    if " " in head:
        head = head.rsplit(" ", 1)[0]
    return head + "…"


def cell(text: str) -> str:
    return text.replace("|", "\\|")


def project_table(username: str, token: str, names, blurb_limit: int, empty: str) -> str:
    rows = []
    for name in names:
        repo = fetch(f"/repos/{username}/{name}", token)
        if not is_public(repo):
            continue
        desc = BLURBS.get(name) or cut(repo.get("description") or "No description", blurb_limit)
        meta = []
        if repo.get("language"):
            meta.append(cell(repo["language"]))
        stars = repo.get("stargazers_count", 0)
        if stars:
            meta.append(f"{stars:,} stars")
        rows.append(
            f'| [{name}]({repo["html_url"]}) | {cell(desc)} | {" · ".join(meta) or "—"} |'
        )
    if not rows:
        return empty
    return "| Project | About | Stack |\n| :--- | :--- | :--- |\n" + "\n".join(rows)


def recent_prs(username: str, token: str) -> str:
    since = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%d")
    data = fetch(f"/search/issues?q=author:{username}+type:pr+created:>={since}&sort=created&order=desc&per_page=5", token)
    items = (data or {}).get("items", [])

    lines = []
    for item in items:
        parts = item.get("repository_url", "").rstrip("/").rsplit("/", 2)
        if len(parts) < 3:
            continue
        repo = f"{parts[-2]}/{parts[-1]}"
        if parts[-2] == username:
            continue
        is_merged = bool(item.get("pull_request", {}).get("merged_at"))
        state = item.get("state", "open")
        if state == "closed" and not is_merged:
            continue
        status = "merged" if is_merged else "open"
        lines.append(
            f'- **[{cut(item.get("title", "Untitled"), 120)}]({item["html_url"]})**'
            f' — {status} · [{repo}](https://github.com/{repo})'
        )
    return "\n".join(lines) or "<p><em>No recent pull requests.</em></p>"


# --- Main ---

def main() -> int:
    username = os.getenv("GH_USERNAME") or os.getenv("GITHUB_ACTOR", "")
    token = os.getenv("GH_PAT") or os.getenv("GITHUB_TOKEN", "")

    if not username or not token:
        print("Error: GH_USERNAME and GH_PAT/GITHUB_TOKEN required.", file=sys.stderr)
        return 1

    root = Path(__file__).parent.parent
    tpl = root / "README.gtpl"
    out = root / "README.md"

    print(f"Generating README for {username}...")

    try:
        content = tpl.read_text(encoding="utf-8")
        for key, val in {
            "{{SELECTED_PROJECTS}}": project_table(username, token, FEATURED, 80,
                                                   "<p><em>No active projects.</em></p>"),
            "{{MORE_PROJECTS}}": project_table(username, token, MORE, 100,
                                               "<p><em>No repositories found.</em></p>"),
            "{{RECENT_PRS}}": recent_prs(username, token),
        }.items():
            content = content.replace(key, val)
        out.write_text(content, encoding="utf-8")
        print(f"Done → {out}")
        return 0
    except OSError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
