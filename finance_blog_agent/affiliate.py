from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from .monetization import MonetizationContext


def apply_affiliate_opportunity(
    context: MonetizationContext,
    article_text: str,
    root: Path,
) -> MonetizationContext:
    catalog = load_catalog(root / "config" / "affiliate_programs.json")
    if context.offer_url or not catalog:
        return context

    lowered = article_text.lower()
    for item in catalog:
        terms = [str(term).lower() for term in item.get("match_terms", [])]
        if any(term in lowered for term in terms) and item.get("url"):
            return replace(
                context,
                monetization_goal="affiliate",
                offer_name=str(item.get("name") or context.offer_name or "Recommended Tool"),
                offer_url=str(item["url"]),
                cta_label=str(item.get("cta_label") or context.cta_label or "Compare the tool"),
                affiliate_disclosure=str(
                    item.get("disclosure")
                    or context.affiliate_disclosure
                    or "Disclosure: This page may contain affiliate links. If you use one, this site may receive compensation at no extra cost to you."
                ),
            )
    return context


def load_catalog(path: Path) -> list[dict[str, object]]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []
    if not isinstance(data, list):
        return []
    return [item for item in data if isinstance(item, dict)]
