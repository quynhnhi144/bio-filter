"""Pull an e-mail address and a link out of free text (name, bio)."""

import re

# Labels after the first are lower-case: search snippets glue sentences on without a space
# ("anna@gmail.com.Watch Anna's videos"), and real addresses are almost always lower-case.
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,}(?![A-Za-z])")
_EMAIL_ANY_CASE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
# "anna [at] gmail [dot] com", "anna(at)gmail.com"
_AT = re.compile(r"\s*[\[(]\s*at\s*[\])]\s*|\s+at\s+(?=[\w-]+\s*(?:[\[(]\s*dot\s*[\])]|\.)\s*\w)", re.I)
_DOT = re.compile(r"\s*[\[(]\s*dot\s*[\])]\s*", re.I)

# Explicit URLs, www.…, and bare domains on TLDs creators actually use.
_TLDS = ("com|net|org|io|co|me|bio|site|store|shop|link|page|online|eu|de|nl|se|fi|es|dk|ch|at|be|no|"
         "uk|fr|it|ee|to|cc|ly|gg|app|studio|art|blog|xyz")
_URL = re.compile(
    rf"(?<![@\w.-])(?:https?://\S+|www\.\S+|(?:[a-z0-9-]+\.)+(?:{_TLDS})(?:/[^\s,;)\]]*)?)(?![\w@])",
    re.I,
)
_TRAILING = ".,;:!?)]}\"'’”"


def extract_email(*texts: str) -> str:
    for text in texts:
        text = _DOT.sub(".", _AT.sub("@", text or ""))
        if m := _EMAIL.search(text) or _EMAIL_ANY_CASE.search(text):
            return m.group(0).rstrip(".").lower()
    return ""


def extract_link(*texts: str) -> str:
    """First link in the text that is not part of an e-mail address."""
    for text in texts:
        for m in _URL.finditer(text or ""):
            link = m.group(0).rstrip(_TRAILING)
            if "@" not in link and not re.fullmatch(r"[\d.]+", link):
                return link
    return ""


_TRACKING = re.compile(r"^(utm_\w+|fbclid|igshid|igsh|si|ref|e)$", re.I)


def clean_link(url: str) -> str:
    """Unwrap Instagram/Facebook/TikTok redirect wrappers and drop tracking parameters:
    l.instagram.com/?u=https%3A%2F%2Fx.io%2Fa%3Futm_source%3Dig&e=… → https://x.io/a"""
    from urllib.parse import parse_qsl, unquote, urlencode, urlparse, urlunparse

    url = (url or "").strip()
    for _ in range(3):  # wrappers can nest
        parsed = urlparse(url if "://" in url else f"https://{url}")
        host = (parsed.hostname or "").removeprefix("www.")
        target = dict(parse_qsl(parsed.query)).get("u") or dict(parse_qsl(parsed.query)).get("target")
        if host in ("l.instagram.com", "l.facebook.com", "lm.facebook.com") and target:
            url = unquote(target)
            continue
        break
    if not url:
        return ""
    parsed = urlparse(url)
    query = [(k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=True) if not _TRACKING.match(k)]
    return urlunparse(parsed._replace(query=urlencode(query), fragment="")) if parsed.scheme else url
