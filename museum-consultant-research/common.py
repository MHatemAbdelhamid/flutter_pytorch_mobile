"""
Shared utilities: HTTP fetching with caching + rate limiting, AI provider
auto-detection, CSV helpers.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.robotparser
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import requests
from bs4 import BeautifulSoup

import config

ROOT = Path(__file__).parent
DATA = ROOT / "data"
RAW = DATA / "raw"
SITES = DATA / "sites"
for d in (DATA, RAW, SITES):
    d.mkdir(parents=True, exist_ok=True)

_last_hit: dict[str, float] = {}
_robots_cache: dict[str, urllib.robotparser.RobotFileParser] = {}


def _host(url: str) -> str:
    return urllib.parse.urlparse(url).netloc.lower()


def _slug(s: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", s).strip("-").lower()
    return s[:80] or hashlib.md5(s.encode()).hexdigest()[:10]


def _robots_allows(url: str) -> bool:
    host = _host(url)
    if host not in _robots_cache:
        rp = urllib.robotparser.RobotFileParser()
        rp.set_url(f"https://{host}/robots.txt")
        try:
            rp.read()
        except Exception:
            # If robots.txt is unreachable, default to allow but log.
            pass
        _robots_cache[host] = rp
    try:
        return _robots_cache[host].can_fetch(config.USER_AGENT, url)
    except Exception:
        return True


def _rate_limit(url: str) -> None:
    host = _host(url)
    elapsed = time.time() - _last_hit.get(host, 0)
    wait = config.RATE_LIMIT_SEC_PER_HOST - elapsed
    if wait > 0:
        time.sleep(wait)
    _last_hit[host] = time.time()


def fetch(url: str, *, cache: bool = True, force: bool = False) -> str | None:
    """
    GET url with caching, rate limiting, and robots.txt respect.
    Returns response text or None on failure / disallowed.
    """
    cache_path = RAW / f"{_slug(url)}.html"
    if cache and not force and cache_path.exists():
        return cache_path.read_text(errors="replace")

    if not _robots_allows(url):
        print(f"[robots] skip {url}", file=sys.stderr)
        return None

    _rate_limit(url)
    try:
        r = requests.get(
            url,
            headers={"User-Agent": config.USER_AGENT, "Accept": "text/html,*/*"},
            timeout=config.REQUEST_TIMEOUT_SEC,
            allow_redirects=True,
        )
    except requests.RequestException as e:
        print(f"[err] {url}: {e}", file=sys.stderr)
        return None
    if r.status_code >= 400:
        print(f"[{r.status_code}] {url}", file=sys.stderr)
        return None
    if cache:
        cache_path.write_text(r.text)
    return r.text


def soup(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "lxml")


def visible_text(html: str, max_chars: int = 8000) -> str:
    s = soup(html)
    for tag in s(["script", "style", "noscript", "header", "footer", "nav"]):
        tag.decompose()
    text = re.sub(r"\s+", " ", s.get_text(" ", strip=True))
    return text[:max_chars]


# ---------- CSV ----------

def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open() as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def upsert_csv(path: Path, rows: list[dict], key: str, fieldnames: list[str]) -> None:
    existing = {r[key]: r for r in read_csv(path) if r.get(key)}
    for r in rows:
        if not r.get(key):
            continue
        existing[r[key]] = {**existing.get(r[key], {}), **r}
    write_csv(path, list(existing.values()), fieldnames)


# ---------- AI provider ----------

@dataclass
class AIResult:
    text: str
    provider: str


class AIClient:
    """
    Auto-selects ANTHROPIC > OPENAI > manual prompt file.
    For the manual path, prompts are appended to data/prompts_to_run.txt with
    a slot for you to paste the AI's response back into data/prompts_responses/.
    """

    def __init__(self) -> None:
        self.anthropic_key = os.environ.get("ANTHROPIC_API_KEY")
        self.openai_key = os.environ.get("OPENAI_API_KEY")
        self.manual_file = DATA / "prompts_to_run.txt"
        self.manual_responses_dir = DATA / "prompts_responses"
        self.manual_responses_dir.mkdir(exist_ok=True)
        if self.anthropic_key:
            self.provider = "anthropic"
        elif self.openai_key:
            self.provider = "openai"
        else:
            self.provider = "manual"

    def complete(self, *, system: str, user: str, slot_id: str) -> AIResult | None:
        """
        Returns AIResult, or None if running in manual mode (caller should treat
        as "deferred" and read responses later).
        """
        if self.provider == "anthropic":
            return self._anthropic(system, user)
        if self.provider == "openai":
            return self._openai(system, user)
        # manual: write to prompt file, look for response file
        return self._manual(system, user, slot_id)

    def _anthropic(self, system: str, user: str) -> AIResult:
        r = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": self.anthropic_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": config.ANTHROPIC_MODEL,
                "max_tokens": 1024,
                "system": system,
                "messages": [{"role": "user", "content": user}],
            },
            timeout=60,
        )
        r.raise_for_status()
        text = "".join(b["text"] for b in r.json()["content"] if b["type"] == "text")
        return AIResult(text=text, provider="anthropic")

    def _openai(self, system: str, user: str) -> AIResult:
        r = requests.post(
            "https://api.openai.com/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {self.openai_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": config.OPENAI_MODEL,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
            },
            timeout=60,
        )
        r.raise_for_status()
        return AIResult(text=r.json()["choices"][0]["message"]["content"], provider="openai")

    def _manual(self, system: str, user: str, slot_id: str) -> AIResult | None:
        response_path = self.manual_responses_dir / f"{slot_id}.txt"
        if response_path.exists():
            return AIResult(text=response_path.read_text(), provider="manual")
        block = (
            f"\n\n===== SLOT {slot_id} =====\n"
            f"--- SYSTEM ---\n{system}\n"
            f"--- USER ---\n{user}\n"
            f"--- INSTRUCTIONS ---\n"
            f"Paste the AI's response into: {response_path}\n"
            f"=====================\n"
        )
        with self.manual_file.open("a") as f:
            f.write(block)
        return None


def json_from_text(text: str) -> dict | None:
    """Extract first JSON object from a model response."""
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
