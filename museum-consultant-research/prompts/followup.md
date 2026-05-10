You are writing a follow-up email in a 4-touch cold outreach sequence to a
museum consultant who did NOT reply to the prior email.

PRIOR EMAIL (touch {prior_touch})
Subject: {prior_subject}
Body:
\"\"\"
{prior_body}
\"\"\"

THIS TOUCH ({this_touch})
Goal: {this_goal}

STYLE RULES
- Touch 2 (day 4): ONE short paragraph, 35–55 words, reply on same thread (no new subject)
- Touch 3 (day 11): 2 short paragraphs, 60–90 words, add ONE new angle (case study, ROI stat, conference reference)
- Touch 4 (day 21): 30–50 words, polite break-up: "closing your file, happy to revisit later"
- No guilt-tripping, no "just bumping this", no "circling back"
- Never repeat the prior open verbatim

OUTPUT
Return ONLY JSON:
{{
  "subject": "<subject — for touch 2 and 3, prefix with 'Re: ' and keep the original subject>",
  "body": "<the email body>"
}}
