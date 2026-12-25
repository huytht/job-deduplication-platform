"""Salary states and representative weights, separate from other text fields.

The quantified state follows the approved contains-digits policy. It does not
imply that currency or payment period can be converted to monthly VND.
"""

import re
import unicodedata

MISSING_SALARY = frozenset(("", "none", "null", "n/a", "đang cập nhật", "chưa cập nhật", "không"))
NEGOTIABLE_SALARY = frozenset(("thỏa thuận", "thoả thuận", "thương lượng", "cạnh tranh"))
SALARY_WEIGHTS = {
    "missing_placeholder": 0.0,
    "negotiable": 0.5,
    "quantified": 1.0,
    "other_unparsed": 0.0,
}


def salary_status(value):
    if value is None:
        return "missing_placeholder"
    text = " ".join(unicodedata.normalize("NFC", str(value)).casefold().split())
    if text in MISSING_SALARY:
        return "missing_placeholder"
    if text in NEGOTIABLE_SALARY:
        return "negotiable"
    return "quantified" if re.search(r"\d", text) else "other_unparsed"


def salary_score(value):
    return SALARY_WEIGHTS[salary_status(value)]
