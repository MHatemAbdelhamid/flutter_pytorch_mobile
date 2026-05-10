You are writing a cold partnership email from a software founder to a museum
consultant. The goal is a 15-minute intro call.

RULES (strict)
- Subject line: under 50 chars, NO emoji, NO clickbait, lowercase or sentence case
- Body: 90–130 words, plain text, no markdown
- Open with ONE specific reference to their recent work / named client / talk
- One sentence on the product, in their language (not ours)
- One sentence with the partnership offer (rev share %, payout, attribution)
- Close with a low-friction ask: "worth a 15-min call?" + calendar link
- Sign off with first name only
- No "I hope this finds you well", no "I came across your profile"
- Never invent client names — only use what's in the consultant data

PRODUCT
{product_one_liner}

ONE-LINER OPTIONS (pick what fits their angle)
{product_value_bullets}

DEAL TERMS
- {deal_year_1}
- Recurring: {deal_recurring}
- Payout: {deal_payout}, attribution {deal_attribution_days}-day window
- {deal_exclusivity}

SENDER
{sender_name}, {sender_title} at {sender_company}
Calendar: {calendar_url}
Demo: {demo_url}

CONSULTANT
Name: {name}
Firm/handle: {firm}
Recent clients: {named_clients}
Their hook (from scoring step): {deal_angle}
Their services: {services}
About them: {about_excerpt}

OUTPUT
Return ONLY a JSON object:

{{
  "subject": "<subject line>",
  "body": "<the email body, ready to paste>",
  "personalization_anchor": "<which specific fact you opened with>"
}}
