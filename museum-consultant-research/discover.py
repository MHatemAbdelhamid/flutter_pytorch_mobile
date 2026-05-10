"""
Discovery: turn seed queries into a list of candidate consultants.

Strategy:
  1. For each seed query, hit DuckDuckGo HTML endpoint (no JS, no API key).
  2. Extract result URLs + titles + snippets.
  3. Heuristic-classify each result as a likely consultant (firm site,
     LinkedIn profile, or association directory page).
  4. Also crawl the AAM "Find a Pro" public listing if reachable.
  5. Dedup by domain + name. Append to data/consultants.csv.

Re-run to add more rows; existing rows are preserved.
"""
from __future__ import annotations

import re
import sys
import urllib.parse
from pathlib import Path

from common import DATA, ROOT, fetch, soup, upsert_csv, read_csv

CONSULTANTS_CSV = DATA / "consultants.csv"
FIELDS = [
    "id",            # stable slug
    "name",          # person or firm
    "url",           # primary URL (homepage or LI profile)
    "kind",          # firm | person | directory
    "source_query",  # which seed found them
    "snippet",       # search snippet
    "linkedin",
    "discovered_at",
]

DDG_HTML = "https://html.duckduckgo.com/html/?q={q}"

# Domains we don't want as primary results
NEGATIVE_DOMAINS = {
    "wikipedia.org", "youtube.com", "facebook.com", "twitter.com", "x.com",
    "instagram.com", "tiktok.com", "amazon.com", "indeed.com", "glassdoor.com",
    "ziprecruiter.com", "reddit.com", "quora.com", "pinterest.com",
}

DIRECTORY_HOSTS = {"aam-us.org", "aaslh.org", "aamg-us.org", "mcn.edu"}


def load_seeds() -> list[str]:
    path = ROOT / "seeds.txt"
    lines = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            lines.append(line)
    return lines


def ddg_search(query: str) -> list[dict]:
    url = DDG_HTML.format(q=urllib.parse.quote_plus(query))
    html = fetch(url)
    if not html:
        return []
    s = soup(html)
    results = []
    for res in s.select("div.result, div.web-result"):
        a = res.select_one("a.result__a")
        snippet_el = res.select_one(".result__snippet")
        if not a:
            continue
        link = a.get("href") or ""
        # DDG wraps in redirect — extract uddg param
        parsed = urllib.parse.urlparse(link)
        if parsed.netloc.endswith("duckduckgo.com"):
            qs = urllib.parse.parse_qs(parsed.query)
            if "uddg" in qs:
                link = urllib.parse.unquote(qs["uddg"][0])
        results.append({
            "title": a.get_text(strip=True),
            "url": link,
            "snippet": snippet_el.get_text(" ", strip=True) if snippet_el else "",
        })
    return results


def classify(url: str) -> str | None:
    host = urllib.parse.urlparse(url).netloc.lower()
    if not host:
        return None
    if any(host.endswith(d) for d in NEGATIVE_DOMAINS):
        return None
    if "linkedin.com/in/" in url:
        return "person"
    if any(host.endswith(d) for d in DIRECTORY_HOSTS):
        return "directory"
    return "firm"


def normalize_url(url: str) -> str:
    # Strip query, fragment for firm domains; keep LinkedIn path intact.
    p = urllib.parse.urlparse(url)
    if "linkedin.com" in p.netloc:
        return f"https://{p.netloc}{p.path.rstrip('/')}"
    return f"{p.scheme or 'https'}://{p.netloc}{p.path.rstrip('/')}"


def make_id(url: str, title: str) -> str:
    p = urllib.parse.urlparse(url)
    base = p.netloc.replace("www.", "")
    if "linkedin.com" in base:
        base = "li-" + p.path.rsplit("/", 1)[-1]
    return re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-")[:60]


def extract_name(title: str, url: str, kind: str) -> str:
    title = re.sub(r"\s*\|.*$", "", title).strip()
    title = re.sub(r"\s*-\s*LinkedIn.*$", "", title, flags=re.I).strip()
    if not title and kind == "firm":
        return urllib.parse.urlparse(url).netloc.replace("www.", "")
    return title[:120]


def aam_find_a_pro() -> list[dict]:
    """
    Best-effort scrape of the AAM 'Find a Pro' directory landing page.
    The directory is partly dynamic; we capture whatever is server-rendered.
    """
    rows = []
    for url in [
        "https://www.aam-us.org/programs/find-a-pro/",
        "https://www.aam-us.org/find-a-pro/",
    ]:
        html = fetch(url)
        if not html:
            continue
        s = soup(html)
        for a in s.select("a[href]"):
            href = a.get("href", "")
            text = a.get_text(" ", strip=True)
            if not href.startswith("http"):
                continue
            if any(href.endswith(d) for d in NEGATIVE_DOMAINS):
                continue
            if "aam-us.org" in href:
                continue  # internal nav
            if len(text) < 3 or len(text) > 120:
                continue
            rows.append({
                "title": text,
                "url": href,
                "snippet": "via AAM Find a Pro",
            })
    return rows


def main() -> int:
    from datetime import datetime, timezone
    today = datetime.now(timezone.utc).date().isoformat()

    existing = {r["id"]: r for r in read_csv(CONSULTANTS_CSV)}
    print(f"[discover] starting with {len(existing)} existing consultants")

    all_results: list[dict] = []
    seeds = load_seeds()
    print(f"[discover] {len(seeds)} seed queries")

    for q in seeds:
        print(f"[ddg] {q}")
        try:
            results = ddg_search(q)
        except Exception as e:
            print(f"[ddg-err] {q}: {e}", file=sys.stderr)
            continue
        for r in results:
            r["source_query"] = q
            all_results.append(r)
        print(f"  -> {len(results)} results")

    print("[aam] scanning Find a Pro page")
    for r in aam_find_a_pro():
        r["source_query"] = "aam-find-a-pro"
        all_results.append(r)

    rows = []
    seen_ids = set()
    for r in all_results:
        url = normalize_url(r["url"])
        kind = classify(url)
        if not kind:
            continue
        rid = make_id(url, r["title"])
        if rid in seen_ids:
            continue
        seen_ids.add(rid)
        name = extract_name(r["title"], url, kind)
        linkedin = url if kind == "person" else ""
        rows.append({
            "id": rid,
            "name": name,
            "url": url,
            "kind": kind,
            "source_query": r["source_query"],
            "snippet": r.get("snippet", ""),
            "linkedin": linkedin,
            "discovered_at": today,
        })

    upsert_csv(CONSULTANTS_CSV, rows, key="id", fieldnames=FIELDS)
    final = read_csv(CONSULTANTS_CSV)
    print(f"[discover] {len(rows)} new candidates this run, {len(final)} total")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
