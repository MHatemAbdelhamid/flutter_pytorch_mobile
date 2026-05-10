"""
Edit this file before running. Everything else reads from here.
"""

# ---- Product ----
PRODUCT_NAME = "YourProduct"  # TODO replace
PRODUCT_ONE_LINER = (
    "A virtual AI tour guide app that guides museum visitors as if they had a "
    "personal docent — multilingual, on their phone, no hardware install."
)
PRODUCT_VALUE_BULLETS = [
    "Replaces or augments docent programs; scales to every visitor at once",
    "Multilingual out of the box (handles international tourist demand)",
    "Custom-trained on each museum's collection and curatorial voice",
    "Visitor analytics: which exhibits engage, where dwell time is lost",
    "Mobile-only, no beacons / no kiosks / no IT lift",
]
DEMO_URL = "https://example.com/demo"  # TODO replace
CASE_STUDY_URL = ""  # optional, add if you have one

# ---- Sender identity ----
SENDER_NAME = "Your Name"  # TODO replace
SENDER_TITLE = "Founder"
SENDER_COMPANY = "YourCompany"
SENDER_EMAIL = "you@yourcompany.com"  # TODO replace
SENDER_LINKEDIN = "https://linkedin.com/in/yourhandle"
CALENDAR_URL = "https://cal.com/yourhandle/15min"  # TODO replace

# ---- Deal terms ----
DEAL = {
    "model": "revenue share / referral",
    "rate_year_1": "20% of first-year contract value",
    "rate_recurring": "10% recurring years 2+ (if consultant stays engaged)",
    "payout": "quarterly",
    "attribution_window_days": 30,
    "exclusivity": "none required",
}

# ---- Targeting ----
TARGET_MUSEUM_TYPES = [
    "art museums",
    "history museums",
    "science centers",
    "children's museums",
    "university museums",
    "regional / state museums",
]
MIN_FIT_SCORE_FOR_OUTREACH = 6  # 1-10
TOP_N_PER_BATCH = 50

# ---- Scraping ----
USER_AGENT = (
    "Mozilla/5.0 (compatible; MuseumPartnershipResearch/1.0; "
    "+mailto:you@yourcompany.com)"  # TODO replace email
)
REQUEST_TIMEOUT_SEC = 15
RATE_LIMIT_SEC_PER_HOST = 1.0

# ---- AI provider ----
# Scripts auto-detect: ANTHROPIC_API_KEY > OPENAI_API_KEY > manual prompt file.
ANTHROPIC_MODEL = "claude-haiku-4-5-20251001"  # cheap + fast for scoring
OPENAI_MODEL = "gpt-4o-mini"
