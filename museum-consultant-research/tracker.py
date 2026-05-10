"""
Lightweight CRM-lite. No DB — operates on data/outreach.csv.

Usage:
  python tracker.py --status                  # summary
  python tracker.py --mark-sent               # mark all pending as sent today
  python tracker.py --mark-sent --id <id>     # mark one as sent
  python tracker.py --mark-replied --id <id>  # log a reply
  python tracker.py --mark-bounced --id <id>  # log a bounce
  python tracker.py --generate-followups      # AI-write next touches for non-responders
  python tracker.py --export-mailmerge        # write mailmerge.csv ready for Gmail mail-merge
"""
from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta
from pathlib import Path

import config
from common import AIClient, DATA, ROOT, json_from_text, read_csv, upsert_csv, write_csv

OUTREACH_CSV = DATA / "outreach.csv"
FOLLOWUP_CSV = DATA / "followups.csv"
MAILMERGE_CSV = DATA / "mailmerge.csv"

FOLLOWUP_FIELDS = [
    "id", "name", "to_email", "touch", "subject", "body",
    "generated_at", "send_status", "sent_at", "scheduled_for",
]

PROMPT_TMPL = (ROOT / "prompts" / "followup.md").read_text()

TOUCH_SCHEDULE = {
    2: {"days_after_prior": 4,  "goal": "one-line bump, same thread, ask for 15 min"},
    3: {"days_after_prior": 7,  "goal": "add a fresh angle — a stat, case study, or conference reference"},
    4: {"days_after_prior": 10, "goal": "polite break-up, closing the file, open door later"},
}


def _today() -> str:
    return date.today().isoformat()


def status() -> None:
    rows = read_csv(OUTREACH_CSV)
    by = {"pending": 0, "sent": 0, "replied": 0, "bounced": 0}
    for r in rows:
        by[r.get("send_status", "pending")] = by.get(r.get("send_status", "pending"), 0) + 1
    print("[tracker] outreach status")
    for k, v in by.items():
        print(f"  {k:8s} {v}")

    fu = read_csv(FOLLOWUP_CSV)
    fu_by = {}
    for r in fu:
        key = f"touch-{r['touch']}-{r.get('send_status', 'pending')}"
        fu_by[key] = fu_by.get(key, 0) + 1
    if fu_by:
        print("[tracker] follow-ups")
        for k, v in sorted(fu_by.items()):
            print(f"  {k:25s} {v}")


def mark(field_status: str, only_id: str | None) -> None:
    rows = read_csv(OUTREACH_CSV)
    if not rows:
        print("[tracker] no outreach.csv")
        return
    changed = 0
    for r in rows:
        if only_id and r["id"] != only_id:
            continue
        if not only_id and r.get("send_status") != "pending":
            continue
        r["send_status"] = field_status
        if field_status == "sent":
            r["sent_at"] = _today()
        elif field_status == "replied":
            r["replied_at"] = _today()
        changed += 1
    write_csv(OUTREACH_CSV, rows, fieldnames=list(rows[0].keys()))
    print(f"[tracker] {field_status}: updated {changed} rows")


def generate_followups() -> None:
    rows = read_csv(OUTREACH_CSV)
    sent = [r for r in rows if r.get("send_status") == "sent" and r.get("sent_at")]
    existing = {(r["id"], r["touch"]): r for r in read_csv(FOLLOWUP_CSV)}
    ai = AIClient()
    print(f"[followups] provider={ai.provider}  candidates={len(sent)}")

    out: list[dict] = []
    deferred = 0
    today = date.today()

    for r in sent:
        sent_at = datetime.fromisoformat(r["sent_at"]).date()

        # Build a chain of prior touches in order to feed the prompt
        chain = [{"touch": 1, "subject": r["subject"], "body": r["body"], "sent_at": r["sent_at"]}]

        for touch, meta in TOUCH_SCHEDULE.items():
            key = (r["id"], str(touch))
            if key in existing and existing[key].get("body"):
                # Already generated. Add to chain in case touch+1 needs context.
                chain.append({
                    "touch": touch,
                    "subject": existing[key]["subject"],
                    "body": existing[key]["body"],
                    "sent_at": existing[key].get("sent_at", ""),
                })
                continue
            prior = chain[-1]
            # Schedule date = prior sent_at (or today) + days_after_prior
            base = datetime.fromisoformat(prior["sent_at"]).date() if prior.get("sent_at") else today
            scheduled = base + timedelta(days=meta["days_after_prior"])

            user = PROMPT_TMPL.format(
                prior_touch=prior["touch"],
                prior_subject=prior["subject"],
                prior_body=prior["body"],
                this_touch=touch,
                this_goal=meta["goal"],
            )
            system = "You write tight, low-pressure cold-email follow-ups. Output valid JSON only."
            result = ai.complete(system=system, user=user, slot_id=f"followup-{r['id']}-t{touch}")
            if result is None:
                deferred += 1
                break  # can't generate touch N+1 without touch N
            parsed = json_from_text(result.text) or {}
            row = {
                "id": r["id"],
                "name": r["name"],
                "to_email": r["to_email"],
                "touch": str(touch),
                "subject": parsed.get("subject", ""),
                "body": parsed.get("body", ""),
                "generated_at": _today(),
                "send_status": "pending",
                "sent_at": "",
                "scheduled_for": scheduled.isoformat(),
            }
            out.append(row)
            chain.append({"touch": touch, **row})
            print(f"  [{r['id']}] touch {touch} scheduled {scheduled}")

    upsert_csv(
        FOLLOWUP_CSV,
        out,
        key="id",  # not unique — we override below with composite
        fieldnames=FOLLOWUP_FIELDS,
    )
    # Manual rewrite for composite (id, touch) uniqueness:
    all_rows = read_csv(FOLLOWUP_CSV)
    seen: dict[tuple[str, str], dict] = {}
    for r in all_rows:
        seen[(r["id"], r["touch"])] = r
    for r in out:
        seen[(r["id"], r["touch"])] = r
    write_csv(FOLLOWUP_CSV, list(seen.values()), fieldnames=FOLLOWUP_FIELDS)

    if deferred:
        print(f"[followups] {deferred} prompts deferred — see data/prompts_to_run.txt")
    print(f"[followups] {len(out)} new follow-ups generated")


def export_mailmerge() -> None:
    """
    Produce a single CSV with all sendable rows (initial + due follow-ups),
    formatted for Gmail mail-merge add-ons (YAMM, GMass) or pasting into your
    sending tool of choice.
    """
    today = date.today()
    rows = []

    for r in read_csv(OUTREACH_CSV):
        if r.get("send_status") == "pending" and r.get("to_email"):
            rows.append({
                "to": r["to_email"],
                "name": r["name"],
                "subject": r["subject"],
                "body": r["body"],
                "touch": "1",
                "consultant_id": r["id"],
            })

    for r in read_csv(FOLLOWUP_CSV):
        if r.get("send_status") != "pending" or not r.get("to_email"):
            continue
        try:
            due = datetime.fromisoformat(r["scheduled_for"]).date() <= today
        except (ValueError, TypeError):
            due = False
        if not due:
            continue
        rows.append({
            "to": r["to_email"],
            "name": r["name"],
            "subject": r["subject"],
            "body": r["body"],
            "touch": r["touch"],
            "consultant_id": r["id"],
        })

    write_csv(
        MAILMERGE_CSV,
        rows,
        fieldnames=["to", "name", "subject", "body", "touch", "consultant_id"],
    )
    print(f"[mailmerge] wrote {len(rows)} rows to {MAILMERGE_CSV}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--mark-sent", action="store_true")
    ap.add_argument("--mark-replied", action="store_true")
    ap.add_argument("--mark-bounced", action="store_true")
    ap.add_argument("--id", type=str, default=None)
    ap.add_argument("--generate-followups", action="store_true")
    ap.add_argument("--export-mailmerge", action="store_true")
    args = ap.parse_args()

    if args.status or not any([
        args.mark_sent, args.mark_replied, args.mark_bounced,
        args.generate_followups, args.export_mailmerge,
    ]):
        status()
    if args.mark_sent:
        mark("sent", args.id)
    if args.mark_replied:
        if not args.id:
            print("--mark-replied requires --id")
            return 1
        mark("replied", args.id)
    if args.mark_bounced:
        if not args.id:
            print("--mark-bounced requires --id")
            return 1
        mark("bounced", args.id)
    if args.generate_followups:
        generate_followups()
    if args.export_mailmerge:
        export_mailmerge()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
