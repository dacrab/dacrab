#!/usr/bin/env python3
"""Generate README.md from README.gtpl using GitHub API data."""
import json, os, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

API = "https://api.github.com"

# Curated showcase order. Anything private, archived, forked or missing is
# skipped, so this is safe to list optimistically — the section falls back to
# recent activity for whatever is left over.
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
    """Truncate to n chars, but on a word boundary and with a proper ellipsis."""
    text = " ".join(text.split())
    if len(text) <= n:
        return text
    head = text[:n - 1]
    if " " in head:
        head = head.rsplit(" ", 1)[0]
    return head + "…"


def badge(label: str, color: str) -> str:
    text = quote(label.replace(" ", "_").replace("-", "--"), safe="")
    return f"![](https://img.shields.io/badge/{text}-{color}?style=flat-square&labelColor=0d0d1a)"


def card(name: str, url: str, desc: str, lang: str = "", stars: int = 0,
         lang_color: str = "5865F2") -> str:
    meta = []
    if lang:
        meta.append(badge(lang, lang_color))
    if stars:
        meta.append(badge(f"stars-{stars:,}", "555"))
    meta = (f"&nbsp; {' '.join(meta)}" if meta else "")
    return f"**[{name}]({url})**{meta}\n\n{desc}"


# --- Section builders ---

def active_projects(username: str, token: str, limit: int = 6) -> str:
    """Show curated work first, then whatever was pushed to recently.

    Recency alone surfaces dotfiles, forks and config repos, which says nothing
    about the quality of the work — so FEATURED drives the section.
    """
    seen, cards = set(), []

    def add(repo):
        if not is_public(repo):
            return
        name = repo.get("name")
        if not name or name in seen:
            return
        seen.add(name)
        desc = BLURBS.get(name) or cut(repo.get("description") or "No description", 80)
        cards.append(card(name, repo["html_url"], desc,
                          repo.get("language", ""), repo.get("stargazers_count", 0)))

    for name in FEATURED:
        if len(cards) >= limit:
            break
        add(fetch(f"/repos/{username}/{name}", token))

    for event in fetch(f"/users/{username}/events?per_page=50", token) or []:
        if len(cards) >= limit:
            break
        if event.get("type") not in {"PushEvent", "PullRequestEvent", "CreateEvent"}:
            continue
        name = event.get("repo", {}).get("name", "")
        if name:
            add(fetch(f"/repos/{name}", token))

    return "\n\n".join(cards) or "<p><em>No active projects.</em></p>"


def more_projects(username: str, token: str) -> str:
    cards = []
    for name in MORE:
        repo = fetch(f"/repos/{username}/{name}", token)
        if not is_public(repo):
            continue
        desc = BLURBS.get(name) or cut(repo.get("description") or "No description", 100)
        cards.append(card(repo["name"], repo["html_url"], desc,
                          repo.get("language", ""), repo.get("stargazers_count", 0)))
    return "\n\n".join(cards) or "<p><em>No repositories found.</em></p>"


def recent_prs(username: str, token: str) -> str:
    since = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%d")
    data = fetch(f"/search/issues?q=author:{username}+type:pr+created:>={since}&sort=created&order=desc&per_page=5", token)
    items = (data or {}).get("items", [])

    lines = []
    for item in items:
        parts = item.get("repository_url", "").rstrip("/").rsplit("/", 2)
        if len(parts) < 3: continue
        repo = f"{parts[-2]}/{parts[-1]}"
        if parts[-2] == username:
            continue
        is_merged = bool(item.get("pull_request", {}).get("merged_at"))
        state = item.get("state", "open")
        if state == "closed" and not is_merged:
            continue
        b = badge("merged", "5865F2") if is_merged else badge("open", "238636")
        lines.append(
            f'{b} **[{cut(item.get("title", "Untitled"), 120)}]({item["html_url"]})**\\\n'
            f'<sub>[{repo}](https://github.com/{repo})</sub>'
        )
    return "\n\n".join(lines) or "<p><em>No recent pull requests.</em></p>"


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

    if not tpl.exists():
        print(f"Error: {tpl} not found.", file=sys.stderr)
        return 1

    print(f"Generating README for {username}...")

    content = tpl.read_text(encoding="utf-8")
    for key, val in {
        "{{USER_LOGIN}}":      username,
        "{{WORKING_ON}}":      active_projects(username, token),
        "{{MORE_PROJECTS}}":  more_projects(username, token),
        "{{RECENT_PRS}}":      recent_prs(username, token),
    }.items():
        content = content.replace(key, val)

    try:
        out.write_text(content, encoding="utf-8")
        print(f"Done → {out}")
        return 0
    except OSError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
