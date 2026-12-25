"""Conservative industry aliases for product filters; source values remain intact."""
import unicodedata


def clean_label(value):
    return " ".join(unicodedata.normalize("NFC", str(value or "")).split())


def industry_key(value):
    return clean_label(value).casefold()


def aliases_for(value, labels):
    key = industry_key(value)
    return sorted({v for v in labels if isinstance(v, str) and industry_key(v) == key}) or [clean_label(value)]


def grouped_industries(labels, counts=None):
    counts = counts or {}
    groups = {}
    for value in labels:
        if isinstance(value, str) and industry_key(value):
            groups.setdefault(industry_key(value), set()).add(value)
    # Include every source alias of an allowed group when summing its count.
    for value in counts:
        if industry_key(value) in groups:
            groups[industry_key(value)].add(value)
    result = {}
    for key, values in groups.items():
        preferred = min(values, key=lambda v: (-counts.get(v, 0), clean_label(v), v))
        label = "IT phần mềm" if key == "it phần mềm" else clean_label(preferred)
        result[label] = sum(counts.get(v, 0) for v in values)
    return sorted(result), result
