"""Public filter options for a small, mutable publication feed."""
from collections import Counter

from fastapi import HTTPException
from pymongo.errors import PyMongoError

from src.web.industry_labels import clean_label, grouped_industries
from src.web.job_filter_fields import EXPERIENCE_OPTIONS, SALARY_OPTIONS
from src.web.province_labels import province_label


def feed_filter_options(collection, historical=None):
    base = historical if historical is not None else {
        "title_index_available": False, "bm25_available": False,
        "advanced_filters_available": True, "salary_options": SALARY_OPTIONS,
        "experience_options": EXPERIENCE_OPTIONS, "education_options": [],
    }
    counts = Counter(base.get("industry_counts", {}))
    years = set(base.get("years", []))
    locations = list(base.get("locations", []))
    extra_locations = set()
    fields = {"content.job_industry": 1, "content.year": 1, "content.location": 1, "_id": 0}
    try:
        for row in collection.find({"status": "published"}, fields).max_time_ms(1500):
            content = row["content"]
            label = clean_label(content.get("job_industry"))
            if label:
                counts[label] += 1
            year = content.get("year")
            if type(year) is int:
                years.add(year)
            province = province_label(content.get("location") or "")
            if province:
                extra_locations.add(province)
    except PyMongoError as exc:
        raise HTTPException(503, "Chưa tải được bộ lọc tin đã công bố.") from exc

    industries, grouped = grouped_industries([*base.get("industries", []), *counts], counts)
    if historical is not None and not base.get("title_index_available"):
        grouped = {}  # Partial counts would understate the historical inventory.
    return {
        **base, "industries": industries, "industry_counts": grouped, "years": sorted(years),
        "locations": locations + sorted(extra_locations.difference(locations)),
        "facet_scope": "all_global" if historical is not None else "published_global",
        "location_scope": "observed_province_labels",
    }
