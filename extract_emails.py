"""
extract_emails.py
─────────────────
Pure regex / string-based extraction of emails, websites, and
social media handles from raw page text or HTML.
"""

from __future__ import annotations

import re
from urllib.parse import urlparse

# ── Regex Patterns ────────────────────────────────────────────────────────────

_EMAIL_RE = re.compile(
    r"""
    (?<![a-z0-9._%+\-])          # no preceding email chars
    ([a-z0-9._%+\-]+              # local part
    @
    [a-z0-9\-]+                   # domain
    (?:\.[a-z0-9\-]+)*            # sub-domains
    \.[a-z]{2,})                  # TLD
    (?![a-z0-9._%+\-])            # no trailing email chars
    """,
    re.IGNORECASE | re.VERBOSE,
)

_URL_RE = re.compile(
    r"https?://[^\s\"'<>\]\[)]+",
    re.IGNORECASE,
)

# A social domain must not be the tail of a longer one, otherwise
# "netflix.com/title" is read as the X profile "x.com/title".
_DOMAIN_START = r"(?<![A-Za-z0-9\-])"

_INSTAGRAM_RE = re.compile(
    _DOMAIN_START + r"instagram\.com/([A-Za-z0-9_.]+)/?",
    re.IGNORECASE,
)

_TWITTER_RE = re.compile(
    _DOMAIN_START + r"(?:twitter|x)\.com/([A-Za-z0-9_]+)/?",
    re.IGNORECASE,
)

_LINKEDIN_RE = re.compile(
    _DOMAIN_START + r"linkedin\.com/(in|company)/([A-Za-z0-9_\-]+)/?",
    re.IGNORECASE,
)

_TIKTOK_RE = re.compile(
    _DOMAIN_START + r"tiktok\.com/@([A-Za-z0-9_.]+)/?",
    re.IGNORECASE,
)

_FACEBOOK_RE = re.compile(
    _DOMAIN_START + r"facebook\.com/([A-Za-z0-9_.]+)/?",
    re.IGNORECASE,
)

# First path segments that are site features, not profiles
_NON_PROFILE_PATHS: set[str] = {
    # Instagram
    "p", "reel", "reels", "explore", "stories", "tv",
    # X / Twitter
    "i", "intent", "share", "home", "search", "hashtag",
    # Facebook
    "sharer", "sharer.php", "share.php", "login", "dialog", "watch", "groups",
}

# Noise filter – skip addresses commonly found in page boilerplate
_EMAIL_BLOCKLIST: set[str] = {
    "example@example.com",
    "info@youtube.com",
    "support@google.com",
    "noreply@youtube.com",
    "no-reply@youtube.com",
}

_DOMAIN_BLOCKLIST: set[str] = {
    "youtube.com",
    "youtu.be",
    "google.com",
    "goo.gl",
    "bit.ly",
    "tinyurl.com",
    "instagram.com",
    "twitter.com",
    "x.com",
    "facebook.com",
    "tiktok.com",
    "linkedin.com",
    "t.co",
    "linktr.ee",       # keep the profile URL but not as "website"
}


def extract_emails(text: str) -> list[str]:
    """Return unique, cleaned business emails found in *text*."""
    matches = _EMAIL_RE.findall(text)
    emails = []
    seen: set[str] = set()
    for m in matches:
        addr = m.lower().strip()
        if addr in _EMAIL_BLOCKLIST or addr in seen:
            continue
        # Ignore image/file extensions mistakenly matched
        if re.search(r"\.(png|jpg|jpeg|gif|svg|webp|pdf)$", addr):
            continue
        seen.add(addr)
        emails.append(addr)
    return emails


def extract_website(text: str) -> str:
    """
    Return the first external website URL that isn't a known social platform
    or Google/YouTube domain.
    """
    for url in _URL_RE.findall(text):
        try:
            parsed = urlparse(url)
            domain = parsed.netloc.lower().removeprefix("www.")
            root_domain = ".".join(domain.split(".")[-2:])
            if root_domain in _DOMAIN_BLOCKLIST:
                continue
            # Strip trailing punctuation / query params noise
            clean = url.rstrip(".,;:!?\"'/")
            return clean
        except Exception:
            continue
    return ""


def _first_profile(pattern: re.Pattern[str], text: str) -> str:
    """Return the first handle matched by *pattern* that is a real profile."""
    for m in pattern.finditer(text):
        if m.group(1).lower() not in _NON_PROFILE_PATHS:
            return m.group(1)
    return ""


def extract_instagram(text: str) -> str:
    handle = _first_profile(_INSTAGRAM_RE, text)
    return f"https://instagram.com/{handle}" if handle else ""


def extract_twitter(text: str) -> str:
    handle = _first_profile(_TWITTER_RE, text)
    return f"https://x.com/{handle}" if handle else ""


def extract_linkedin(text: str) -> str:
    m = _LINKEDIN_RE.search(text)
    if m:
        return f"https://linkedin.com/{m.group(1)}/{m.group(2)}"
    return ""


def extract_tiktok(text: str) -> str:
    m = _TIKTOK_RE.search(text)
    return f"https://tiktok.com/@{m.group(1)}" if m else ""


def extract_facebook(text: str) -> str:
    handle = _first_profile(_FACEBOOK_RE, text)
    return f"https://facebook.com/{handle}" if handle else ""


def extract_all(text: str) -> dict[str, str | list[str]]:
    """
    Run every extractor on *text* and return a consolidated dict.

    Returns
    -------
    {
        "emails":    ["a@b.com", ...],
        "email":     "a@b.com",          # first email, empty string if none
        "website":   "https://...",
        "instagram": "https://...",
        "twitter":   "https://...",
        "linkedin":  "https://...",
        "tiktok":    "https://...",
        "facebook":  "https://...",
    }
    """
    emails = extract_emails(text)
    return {
        "emails":    emails,
        "email":     emails[0] if emails else "",
        "website":   extract_website(text),
        "instagram": extract_instagram(text),
        "twitter":   extract_twitter(text),
        "linkedin":  extract_linkedin(text),
        "tiktok":    extract_tiktok(text),
        "facebook":  extract_facebook(text),
    }
