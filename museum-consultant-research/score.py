"""
AI-score each enriched consultant for partnership fit.

Reads:  data/enriched.csv  +  data/sites/<id>.txt
Writes: data/scored.csv  with score, reasoning, deal_angle, risk_flags.

If ANTHROPIC_API_KEY or OPENAI_API_KEY is set, scoring runs end-to-end.
Otherwise prompts are appended to data/prompts_to_run.txt for you to paste
into claude.ai or chatgpt.com; save the JSON response to
data/prompts_responses/score-<id>.txt and rerun.
"""
from __future__ import annotations

import json
from pathlib import Path

import config
from common import AIClient, DATA, ROOT, SITES, json_from_text, read_csv, upsert_csv

ENRICHED_CSV = DATA / "enriched.csv"
SCORED_CSV = DATA / "scored.csv"

FIELDS = [
    "id", "name", "url", "kind", "contact_email", "contact_form_url",
    "services", "named_museum_clients", "location_hint", "team_size_hint",
    "score", "reasoning", "deal_angle", "risk_flags",
]

PROMPT_TMPL = (ROOT / "prompts" / "scoring.md").read_text()


def build_prompt(row: dict) -> tuple[str, str]:
    site_text = ""
    site_path = SITES / f"{row['id']}.txt"
    if site_path.exists():
        site_text = site_path.read_text()[:4000]

    about = row.get("about_excerpt", "") or site_text[:1200]
    user = PROMPT_TMPL.format(
        product_one_liner=config.PRODUCT_ONE_LINER,
        product_value_bullets="\n".join(f"- {b}" for b in config.PRODUCT_VALUE_BULLETS),
        name=row.get("name", ""),
        url=row.get("url", ""),
        kind=row.get("kind", ""),
        location_hint=row.get("location_hint", ""),
        team_size_hint=row.get("team_size_hint", ""),
        services=row.get("services", ""),
        named_museum_clients=row.get("named_museum_clients", ""),
        about_excerpt=about,
    )
    system = "You are a precise B2B partnership analyst. Output valid JSON only."
    return system, user


def main() -> int:
    rows = read_csv(ENRICHED_CSV)
    if not rows:
        print("[score] no enriched.csv — run enrich.py first")
        return 1

    already = {r["id"]: r for r in read_csv(SCORED_CSV)}
    ai = AIClient()
    print(f"[score] provider={ai.provider}  rows={len(rows)}  already_scored={len(already)}")

    out: list[dict] = []
    deferred = 0
    for i, row in enumerate(rows, 1):
        if row["id"] in already and already[row["id"]].get("score"):
            continue
        system, user = build_prompt(row)
        result = ai.complete(system=system, user=user, slot_id=f"score-{row['id']}")
        if result is None:
            deferred += 1
            continue
        parsed = json_from_text(result.text) or {}
        out.append({
            "id": row["id"],
            "name": row.get("name", ""),
            "url": row.get("url", ""),
            "kind": row.get("kind", ""),
            "contact_email": row.get("contact_email", ""),
            "contact_form_url": row.get("contact_form_url", ""),
            "services": row.get("services", ""),
            "named_museum_clients": row.get("named_museum_clients", ""),
            "location_hint": row.get("location_hint", ""),
            "team_size_hint": row.get("team_size_hint", ""),
            "score": parsed.get("score", ""),
            "reasoning": parsed.get("reasoning", ""),
            "deal_angle": parsed.get("deal_angle", ""),
            "risk_flags": "; ".join(parsed.get("risk_flags", []) or []),
        })
        print(f"[{i}/{len(rows)}] {row['name'][:50]}  score={parsed.get('score')}")

    upsert_csv(SCORED_CSV, out, key="id", fieldnames=FIELDS)
    if deferred:
        print(f"[score] {deferred} prompts deferred to data/prompts_to_run.txt")
        print("        paste each prompt into claude.ai / chatgpt.com,")
        print("        save the JSON response to data/prompts_responses/score-<id>.txt,")
        print("        then re-run score.py.")
    print(f"[score] {len(out)} newly scored. total in scored.csv: {len(read_csv(SCORED_CSV))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
