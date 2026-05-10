"""
Generate personalized partnership emails for the top-N scored consultants.

Reads:  data/scored.csv
Writes: data/outreach.csv  (one row per consultant, ready to send)

Usage:
    python outreach.py --top 50               # top 50 by score, min score from config
    python outreach.py --top 50 --min 7       # raise min score
    python outreach.py --only-id consultant-id # generate for a single consultant
"""
from __future__ import annotations

import argparse
import urllib.parse
from datetime import date
from pathlib import Path

import config
from common import AIClient, DATA, ROOT, json_from_text, read_csv, upsert_csv

SCORED_CSV = DATA / "scored.csv"
OUTREACH_CSV = DATA / "outreach.csv"

FIELDS = [
    "id", "name", "to_email", "to_form_url", "linkedin",
    "subject", "body", "personalization_anchor",
    "score", "deal_angle",
    "generated_at", "send_status",  # pending | sent | replied | bounced
    "sent_at", "replied_at",
]

PROMPT_TMPL = (ROOT / "prompts" / "outreach.md").read_text()


def build_prompt(row: dict) -> tuple[str, str]:
    user = PROMPT_TMPL.format(
        product_one_liner=config.PRODUCT_ONE_LINER,
        product_value_bullets="\n".join(f"- {b}" for b in config.PRODUCT_VALUE_BULLETS),
        deal_year_1=config.DEAL["rate_year_1"],
        deal_recurring=config.DEAL["rate_recurring"],
        deal_payout=config.DEAL["payout"],
        deal_attribution_days=config.DEAL["attribution_window_days"],
        deal_exclusivity=f"Exclusivity: {config.DEAL['exclusivity']}",
        sender_name=config.SENDER_NAME,
        sender_title=config.SENDER_TITLE,
        sender_company=config.SENDER_COMPANY,
        calendar_url=config.CALENDAR_URL,
        demo_url=config.DEMO_URL,
        name=row.get("name", ""),
        firm=urllib.parse.urlparse(row.get("url", "")).netloc,
        named_clients=row.get("named_museum_clients", "") or "(none listed on site)",
        deal_angle=row.get("deal_angle", ""),
        services=row.get("services", ""),
        about_excerpt=(row.get("reasoning", "") + " " + row.get("deal_angle", ""))[:1200],
    )
    system = "You write tight, specific, low-pressure B2B cold emails. Output valid JSON only."
    return system, user


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=config.TOP_N_PER_BATCH)
    ap.add_argument("--min", type=int, default=config.MIN_FIT_SCORE_FOR_OUTREACH)
    ap.add_argument("--only-id", type=str, default=None)
    args = ap.parse_args()

    rows = read_csv(SCORED_CSV)
    if not rows:
        print("[outreach] no scored.csv — run score.py first")
        return 1

    # Filter and sort
    def _score(r):
        try:
            return int(r.get("score") or 0)
        except (TypeError, ValueError):
            return 0

    if args.only_id:
        candidates = [r for r in rows if r["id"] == args.only_id]
    else:
        candidates = [r for r in rows if _score(r) >= args.min]
        candidates.sort(key=_score, reverse=True)
        candidates = candidates[: args.top]

    already = {r["id"]: r for r in read_csv(OUTREACH_CSV)}
    ai = AIClient()
    print(f"[outreach] provider={ai.provider}  generating for {len(candidates)} consultants")

    out: list[dict] = []
    deferred = 0
    for i, row in enumerate(candidates, 1):
        if row["id"] in already and already[row["id"]].get("subject"):
            continue
        system, user = build_prompt(row)
        result = ai.complete(system=system, user=user, slot_id=f"outreach-{row['id']}")
        if result is None:
            deferred += 1
            continue
        parsed = json_from_text(result.text) or {}
        out.append({
            "id": row["id"],
            "name": row.get("name", ""),
            "to_email": row.get("contact_email", ""),
            "to_form_url": row.get("contact_form_url", ""),
            "linkedin": row["url"] if row.get("kind") == "person" else "",
            "subject": parsed.get("subject", ""),
            "body": parsed.get("body", ""),
            "personalization_anchor": parsed.get("personalization_anchor", ""),
            "score": row.get("score", ""),
            "deal_angle": row.get("deal_angle", ""),
            "generated_at": date.today().isoformat(),
            "send_status": "pending",
            "sent_at": "",
            "replied_at": "",
        })
        print(f"[{i}/{len(candidates)}] {row['name'][:50]}  subj={parsed.get('subject','')[:50]!r}")

    upsert_csv(OUTREACH_CSV, out, key="id", fieldnames=FIELDS)
    if deferred:
        print(f"[outreach] {deferred} prompts deferred to data/prompts_to_run.txt")
        print("        save responses to data/prompts_responses/outreach-<id>.txt, rerun.")
    final = read_csv(OUTREACH_CSV)
    print(f"[outreach] {len(out)} new emails. total in outreach.csv: {len(final)}")
    print(f"[outreach] next: review data/outreach.csv, then `python tracker.py --mark-sent`")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
