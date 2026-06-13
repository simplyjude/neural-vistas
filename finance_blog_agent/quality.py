from __future__ import annotations

import re
from dataclasses import dataclass, field

from .agent import BlogPost


BANNED_PATTERNS = [
    r"\bguaranteed (income|earnings|results?)\b",
    r"\brisk[- ]free\b",
    r"\bget rich\b",
    r"\bbuy now\b",
    r"\bcan'?t lose\b",
    r"\bsure thing\b",
    r"\bwill make you money\b",
    r"\bpassive income guaranteed\b",
]


@dataclass
class QualityReport:
    passed: bool
    issues: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def quality_report(post: BlogPost) -> QualityReport:
    issues: list[str] = []
    warnings: list[str] = []
    full_text = f"{post.title}\n{post.subtitle}\n{post.excerpt}\n{post.markdown}"

    for pattern in BANNED_PATTERNS:
        if re.search(pattern, full_text, flags=re.IGNORECASE):
            issues.append(f"Contains prohibited finance wording matching: {pattern}")

    if "informational" not in post.markdown.lower() or "verify" not in post.markdown.lower():
        issues.append("Missing the required informational/verification disclosure.")

    word_count = len(re.findall(r"\b\w+\b", post.markdown))
    if word_count < 900:
        issues.append("Article is too thin for automated publishing.")
    if post.markdown.count("## ") < 5:
        issues.append("Article needs at least five major sections for this publishing system.")
    if "faq" not in post.markdown.lower():
        issues.append("Missing FAQ section.")
    if not any(term in post.markdown.lower() for term in ["step-by-step", "steps", "checklist", "framework"]):
        issues.append("Missing practical step-by-step, checklist, or framework content.")
    if not any(term in post.markdown.lower() for term in ["example", "workflow", "use case"]):
        issues.append("Missing real-world examples or use cases.")
    if not any(term in post.markdown.lower() for term in ["related reading", "internal link", "/posts/"]):
        warnings.append("Missing internal linking section or placeholders.")
    if not (post.offer_url or post.cta_label or post.cta_description or post.monetization_goal):
        issues.append("Missing monetization path.")
    if post.revenue_score and post.revenue_score < 55:
        issues.append("Revenue score is below the publishing threshold.")

    if len(post.title) < 30:
        warnings.append("Title is short for SEO; consider adding a clearer benefit or angle.")
    if len(post.seo_description) < 110 or len(post.seo_description) > 170:
        warnings.append("SEO description should usually land around 110-170 characters.")
    if len(post.key_takeaways) < 3:
        warnings.append("Add at least three key takeaways for a stronger professional layout.")
    if post.offer_url and not post.cta_label:
        warnings.append("Offer URL is configured but CTA label is missing.")
    if post.monetization_goal == "affiliate" and not post.affiliate_disclosure:
        issues.append("Affiliate campaigns require a clear relationship disclosure.")
    if post.offer_url and post.revenue_score < 60:
        warnings.append("Revenue score is low; improve title, CTA, funnel fit, or practical value.")

    return QualityReport(passed=not issues, issues=issues, warnings=warnings)
