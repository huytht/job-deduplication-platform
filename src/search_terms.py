"""Shared title-token semantics for Spark index, API and scan reference."""
import html
import re
import unicodedata


def fold(value):
    return unicodedata.normalize('NFC', str(value or '')).casefold()


def tokens(value):
    text = re.sub(r'<[^>]*>', ' ', html.unescape(fold(value)))
    words = ''.join(c if c.isalnum() or c in '+#' else ' ' for c in text).split()
    return [w for w in words if any(c.isalnum() for c in w)]


def terms(value):
    return sorted(set(tokens(value)))


def title_string(value):
    return ' ' + ' '.join(terms(value)) + ' '
