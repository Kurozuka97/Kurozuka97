"""Generate a compact GitHub activity card using GitHub's own APIs."""
from collections import Counter
from datetime import datetime, timezone
from html import escape
import json
import os
from pathlib import Path
from urllib.parse import urlencode, quote
from urllib.request import Request, urlopen

API = "https://api.github.com"
QUERY = """
query Profile($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar { totalContributions }
    }
  }
}
"""

def request(path, token, payload=None):
    headers = {"Accept": "application/vnd.github+json", "Authorization": f"Bearer {token}",
               "User-Agent": "XvyraHub-Profile-Stats", "X-GitHub-Api-Version": "2022-11-28"}
    if payload is not None:
        headers["Content-Type"] = "application/json"
    body = None if payload is None else json.dumps(payload).encode()
    with urlopen(Request(API + path, data=body, headers=headers), timeout=30) as response:
        return json.load(response)

def collect(login, token):
    data = request("/graphql", token, {"query": QUERY, "variables": {"login": login}})
    if data.get("errors") or not data.get("data", {}).get("user"):
        raise RuntimeError("GitHub did not return a contribution calendar.")
    contributions = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]["totalContributions"]
    repos = []
    page = 1
    while True:
        params = urlencode({"type": "owner", "per_page": 100, "page": page})
        batch = request(f"/users/{quote(login, safe='')}/repos?{params}", token)
        repos.extend(repo for repo in batch if not repo.get("private"))
        if len(batch) < 100:
            break
        page += 1
    original = [repo for repo in repos if not repo["fork"]]
    languages = Counter(repo["language"] for repo in original if repo.get("language"))
    return {
        "contributions": contributions,
        "repos": len(repos),
        "stars": sum(repo["stargazers_count"] for repo in original),
        "languages": languages.most_common(3),
    }

def render(stats, date):
    labels = [("CALENDAR CONTRIBUTIONS", stats["contributions"]),
              ("PUBLIC REPOSITORIES", stats["repos"]),
              ("STARS ON NON-FORK REPOS", stats["stars"])]
    metrics = []
    for index, (label, value) in enumerate(labels):
        x = 30 + index * 300
        metrics.append(f'<text x="{x}" y="103" font-size="34" font-weight="700" fill="#f4f5f7">{int(value):,}</text>')
        metrics.append(f'<text x="{x}" y="128" font-size="12" letter-spacing=".6" fill="#adb4c0">{escape(label)}</text>')
    languages = " · ".join(f"{name} ({count})" for name, count in stats["languages"]) or "No primary languages yet"
    # The text is a count of repositories by primary language, not a proficiency score.
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="960" height="205" viewBox="0 0 960 205" role="img" aria-labelledby="title desc">
<title id="title">GitHub activity</title>
<desc id="desc">{int(stats['contributions'])} calendar contributions, {int(stats['repos'])} public repositories, {int(stats['stars'])} stars on non-fork repositories.</desc>
<rect x=".5" y=".5" width="959" height="204" rx="13" fill="#11151c" stroke="#30343e"/>
<g font-family="Arial, Helvetica, sans-serif">
<text x="30" y="35" font-size="15" font-weight="700" fill="#e66b7c" letter-spacing="2">GITHUB / ACTIVITY</text>
<text x="930" y="35" font-size="12" fill="#adb4c0" text-anchor="end">Updated {escape(date)} UTC</text>
<path d="M30 53H930M30 147H930" stroke="#30343e"/>
<path d="M306 70V130M606 70V130" stroke="#30343e"/>
{''.join(metrics)}
<text x="30" y="169" font-size="11" letter-spacing=".5" fill="#adb4c0">PRIMARY LANGUAGES IN NON-FORK PUBLIC REPOS</text>
<text x="30" y="189" font-size="15" fill="#f4f5f7">{escape(languages)}</text>
</g>
</svg>"""

def main():
    stats = collect(os.environ["GITHUB_USER"], os.environ["GITHUB_TOKEN"])
    date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    output = Path("dist/github-stats.svg")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(render(stats, date), encoding="utf-8")

if __name__ == "__main__":
    main()
