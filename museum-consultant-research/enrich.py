"""
Enrichment: for each candidate consultant, visit their site and extract:
  - About / bio text
  - Services offered
  - Named museum clients
  - Contact email
  - Recent project / case study URLs

Writes enriched.csv and caches plain-text snapshots under data/sites/<id>.txt.

LinkedIn-only rows: we capture the public profile page surface (which is
mostly auth-walled), so for those we just record the URL and snippet for the
scoring step to use.
"""
from __future__ import annotations

import re
import urllib.parse
from pathlib import Path

from common import DATA, SITES, fetch, read_csv, soup, upsert_csv, visible_text

CONSULTANTS_CSV = DATA / "consultants.csv"
ENRICHED_CSV = DATA / "enriched.csv"

FIELDS = [
    "id", "name", "url", "kind",
    "contact_email", "contact_form_url",
    "services", "named_museum_clients",
    "team_size_hint", "location_hint",
    "about_excerpt",
    "enrich_status",  # ok | partial | failed
]

# Pages on a firm site that usually carry the info we want
PROBE_PATHS = [
    "", "/about", "/about-us", "/team", "/people", "/founder",
    "/services", "/what-we-do", "/approach",
    "/clients", "/case-studies", "/work", "/portfolio", "/projects",
    "/contact", "/contact-us",
]

EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")

# Common museum keyword anchors — we use these to extract named clients
MUSEUM_KW = re.compile(
    r"\b("
    r"[A-Z][A-Za-z&'.\- ]{2,40} "
    r"(?:Museum|Gallery|Society|Institute|Center|Centre|Foundation|Hall|Library|Archive|Trust|Collection)"
    r")\b"
)

SERVICE_KW = [
    "interpretation", "exhibit", "exhibition", "visitor experience",
    "audience", "strategic planning", "collections", "digital",
    "interactive", "audio tour", "docent", "education", "engagement",
    "fundraising", "capital campaign", "evaluation", "accessibility",
    "ADA", "DEAI", "diversity", "branding", "wayfinding",
]


def probe_pages(base_url: str) -> dict[str, str]:
    """Fetch homepage + likely info pages. Returns {path: visible_text}."""
    parsed = urllib.parse.urlparse(base_url)
    origin = f"{parsed.scheme or 'https'}://{parsed.netloc}"
    out: dict[str, str] = {}
    for p in PROBE_PATHS:
        url = origin + p if p else base_url
        html = fetch(url)
        if not html:
            continue
        out[p or "/"] = visible_text(html, max_chars=12000)
    return out


def extract_email(blob: str) -> str:
    for m in EMAIL_RE.finditer(blob):
        e = m.group(0).lower()
        if any(s in e for s in ("example.", "@sentry", "@wixpress", "no-reply", "noreply")):
            continue
        return e
    return ""


def extract_contact_form(pages: dict[str, str], base_url: str) -> str:
    parsed = urllib.parse.urlparse(base_url)
    origin = f"{parsed.scheme or 'https'}://{parsed.netloc}"
    for path in ("/contact", "/contact-us"):
        if path in pages:
            return origin + path
    return ""


def extract_museum_clients(blob: str) -> list[str]:
    found = set()
    for m in MUSEUM_KW.finditer(blob):
        name = m.group(1).strip()
        # filter false positives
        if len(name) < 8 or len(name) > 80:
            continue
        if name.lower().startswith(("the museum", "a museum", "this museum")):
            continue
        found.add(name)
    # cap to top 12
    return sorted(found)[:12]


def extract_services(blob: str) -> list[str]:
    lower = blob.lower()
    return [s for s in SERVICE_KW if s.lower() in lower][:10]


def extract_team_size(blob: str) -> str:
    m = re.search(r"team of (\d{1,3})", blob, re.I)
    if m:
        return f"team of {m.group(1)}"
    if re.search(r"\bsole proprietor|\bindependent consultant|\bsolo practice\b", blob, re.I):
        return "solo"
    if re.search(r"\b(boutique|small firm)\b", blob, re.I):
        return "small firm"
    return ""


def extract_location(blob: str) -> str:
    m = re.search(
        r"\b([A-Z][a-z]+(?: [A-Z][a-z]+){0,2}),\s*(AL|AK|AZ|AR|CA|CO|CT|DE|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|NY|NC|ND|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY|DC)\b",
        blob,
    )
    return f"{m.group(1)}, {m.group(2)}" if m else ""


def about_excerpt(pages: dict[str, str]) -> str:
    for p in ("/about", "/about-us", "/"):
        if p in pages:
            t = pages[p]
            if t:
                return t[:1200]
    return ""


def enrich_firm(row: dict) -> dict:
    pages = probe_pages(row["url"])
    blob = " \n ".join(pages.values())
    if not blob:
        return {**row, "enrich_status": "failed"}

    # Cache plain text for later AI scoring
    (SITES / f"{row['id']}.txt").write_text(blob[:60000])

    return {
        **row,
        "contact_email": extract_email(blob),
        "contact_form_url": extract_contact_form(pages, row["url"]),
        "services": "; ".join(extract_services(blob)),
        "named_museum_clients": "; ".join(extract_museum_clients(blob)),
        "team_size_hint": extract_team_size(blob),
        "location_hint": extract_location(blob),
        "about_excerpt": about_excerpt(pages),
        "enrich_status": "ok" if extract_museum_clients(blob) else "partial",
    }


def enrich_linkedin(row: dict) -> dict:
    html = fetch(row["url"])
    text = visible_text(html, 4000) if html else ""
    if text:
        (SITES / f"{row['id']}.txt").write_text(text[:60000])
    return {
        **row,
        "contact_email": "",
        "contact_form_url": row["url"],
        "services": "",
        "named_museum_clients": "",
        "team_size_hint": "",
        "location_hint": "",
        "about_excerpt": text[:1200] if text else row.get("snippet", ""),
        "enrich_status": "partial" if text else "failed",
    }


def main() -> int:
    rows_in = read_csv(CONSULTANTS_CSV)
    if not rows_in:
        print("[enrich] no consultants.csv yet — run discover.py first")
        return 1

    already = {r["id"]: r for r in read_csv(ENRICHED_CSV)}
    print(f"[enrich] {len(rows_in)} candidates ({len(already)} already enriched)")

    out: list[dict] = []
    for i, row in enumerate(rows_in, 1):
        if row["id"] in already and already[row["id"]].get("enrich_status") == "ok":
            continue
        print(f"[{i}/{len(rows_in)}] {row['name'][:60]}  ({row['kind']})")
        try:
            if row["kind"] == "person":
                enriched = enrich_linkedin(row)
            else:
                enriched = enrich_firm(row)
        except Exception as e:
            print(f"  err: {e}")
            enriched = {**row, "enrich_status": "failed"}
        out.append(enriched)

    upsert_csv(ENRICHED_CSV, out, key="id", fieldnames=FIELDS)
    final = read_csv(ENRICHED_CSV)
    ok = sum(1 for r in final if r.get("enrich_status") == "ok")
    print(f"[enrich] done. {ok}/{len(final)} with full data")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
