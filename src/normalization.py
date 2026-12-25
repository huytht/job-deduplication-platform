"""Deterministic normalization shared by the Parquet audit and Spark smoke test."""

import hashlib
import html
import json
import re
import unicodedata

HTML_TAG = re.compile(
    r"<!--.*?-->|</?(?:p|br|div|span|b|strong|i|em|u|a|ul|ol|li|table|"
    r"thead|tbody|tr|td|th|h[1-6]|font|hr|img)\b[^>]*>",
    re.IGNORECASE | re.DOTALL,
)


def normalize(value):
    if value is None:
        return None
    text = HTML_TAG.sub(" ", html.unescape(value))
    text = unicodedata.normalize("NFC", text.casefold())
    return " ".join(text.split()) or None


def digest(*parts):
    payload = json.dumps(parts, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
