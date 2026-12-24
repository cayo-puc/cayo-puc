#!/usr/bin/env python3
"""Generate self-hosted profile cards from GitHub's GraphQL API."""

import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from xml.sax.saxutils import escape


ROOT = Path(__file__).resolve().parent
USERNAME = os.environ.get("GITHUB_USERNAME", "cayo-puc")
TOKEN = os.environ.get("GITHUB_TOKEN")
API_URL = "https://api.github.com/graphql"

QUERY = """
query($login: String!) {
  user(login: $login) {
    repositories(privacy: PUBLIC, first: 100, ownerAffiliations: OWNER) {
      totalCount
      nodes {
        stargazerCount
        defaultBranchRef {
          target {
            ... on Commit {
              history(first: 0) { totalCount }
            }
          }
        }
        languages(first: 20, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name } }
        }
      }
    }
    contributionsCollection { contributionCalendar { totalContributions } }
  }
}
"""


def fetch_data():
    if not TOKEN:
        raise SystemExit("GITHUB_TOKEN is required to query GitHub GraphQL API")
    body = json.dumps({"query": QUERY, "variables": {"login": USERNAME}}).encode()
    request = urllib.request.Request(
        API_URL,
        data=body,
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "cayo-puc-profile-stats",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = json.load(response)
    except (urllib.error.URLError, TimeoutError) as error:
        raise SystemExit(f"GitHub API request failed: {error}") from error
    if payload.get("errors"):
        raise SystemExit("GitHub API query failed: " + "; ".join(e["message"] for e in payload["errors"]))
    user = payload.get("data", {}).get("user")
    if not user:
        raise SystemExit(f"GitHub user not found: {USERNAME}")
    return user


def card(title, rows, width=460, height=220):
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img">',
        f'<rect width="{width}" height="{height}" rx="8" fill="#0D1117"/>',
        f'<text x="24" y="38" fill="#39D98A" font-family="Segoe UI,Arial,sans-serif" font-size="18" font-weight="600">{escape(title)}</text>',
        '<line x1="24" y1="54" x2="436" y2="54" stroke="#21262D"/>',
    ]
    for index, (label, value) in enumerate(rows):
        y = 88 + index * 34
        parts.append(f'<text x="24" y="{y}" fill="#C9D1D9" font-family="Segoe UI,Arial,sans-serif" font-size="14">{escape(label)}</text>')
        parts.append(f'<text x="436" y="{y}" text-anchor="end" fill="#A78BFA" font-family="Segoe UI,Arial,sans-serif" font-size="14" font-weight="600">{escape(str(value))}</text>')
    parts.append('</svg>')
    return "\n".join(parts) + "\n"


def main():
    user = fetch_data()
    repos = user["repositories"]["nodes"]
    commits = sum(
        (repo.get("defaultBranchRef") or {}).get("target", {}).get("history", {}).get("totalCount", 0)
        for repo in repos
    )
    stars = sum(repo["stargazerCount"] for repo in repos)
    contributions = user["contributionsCollection"]["contributionCalendar"]["totalContributions"]
    (ROOT / "stats.svg").write_text(
        card("GitHub Statistics", [
            ("Public repositories", user["repositories"]["totalCount"]),
            ("Stars received", stars),
            ("Commits · public default branches", commits),
            ("Contributions · last 12 months", contributions),
        ]),
        encoding="utf-8",
    )

    language_sizes = {}
    for repo in repos:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            language_sizes[name] = language_sizes.get(name, 0) + edge["size"]
    total = sum(language_sizes.values())
    ordered = sorted(language_sizes.items(), key=lambda item: item[1], reverse=True)[:8]
    language_rows = [(name, f"{size / total:.1%}" if total else "0.0%") for name, size in ordered]
    if not language_rows:
        language_rows = [("No language data", "—")]
    (ROOT / "languages.svg").write_text(card("Most Used Languages", language_rows, height=88 + len(language_rows) * 34), encoding="utf-8")


if __name__ == "__main__":
    main()
