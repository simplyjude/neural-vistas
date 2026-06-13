from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from .agent import BlogPost


DEFAULT_DISCLOSURE = (
    "Disclosure: This page may contain affiliate or partner links. If you use "
    "one, this site may receive compensation at no extra cost to you."
)


@dataclass(frozen=True)
class MonetizationContext:
    monetization_goal: str
    funnel_stage: str
    offer_name: str
    offer_url: str
    cta_label: str
    cta_description: str
    affiliate_disclosure: str
    conversion_event: str


def context_from_scheduled_post(scheduled_post: dict[str, object]) -> MonetizationContext:
    return MonetizationContext(
        monetization_goal=str(scheduled_post.get("monetization_goal") or "email_list"),
        funnel_stage=str(scheduled_post.get("funnel_stage") or "awareness"),
        offer_name=str(scheduled_post.get("offer_name") or ""),
        offer_url=str(scheduled_post.get("offer_url") or ""),
        cta_label=str(scheduled_post.get("cta_label") or ""),
        cta_description=str(scheduled_post.get("cta_description") or ""),
        affiliate_disclosure=str(scheduled_post.get("affiliate_disclosure") or ""),
        conversion_event=str(scheduled_post.get("conversion_event") or "lead"),
    )


def apply_monetization(post: BlogPost, context: MonetizationContext) -> BlogPost:
    post.monetization_goal = context.monetization_goal
    post.funnel_stage = context.funnel_stage
    post.offer_name = context.offer_name
    post.offer_url = context.offer_url
    post.cta_label = context.cta_label or default_cta_label(context)
    post.cta_description = context.cta_description or default_cta_description(context)
    post.affiliate_disclosure = disclosure_for(context)
    post.conversion_event = context.conversion_event

    if post.affiliate_disclosure:
        post.markdown = ensure_disclosure_near_top(post.markdown, post.affiliate_disclosure)

    post.revenue_score = estimate_revenue_score(post)
    return post


def disclosure_for(context: MonetizationContext) -> str:
    if context.affiliate_disclosure.strip():
        return context.affiliate_disclosure.strip()
    if context.monetization_goal == "affiliate":
        return DEFAULT_DISCLOSURE
    return ""


def default_cta_label(context: MonetizationContext) -> str:
    if context.monetization_goal == "email_list":
        return "Get the free checklist"
    if context.monetization_goal == "digital_product":
        return "View the full guide"
    if context.monetization_goal == "consultation":
        return "Book a strategy call"
    if context.monetization_goal == "affiliate":
        return "Compare the tool"
    return "Take the next step"


def default_cta_description(context: MonetizationContext) -> str:
    if context.offer_name:
        return f"Use {context.offer_name} as the next step after reading this guide."
    if context.monetization_goal == "email_list":
        return "Turn the article into a simple action plan with a free downloadable checklist."
    return "Continue with a practical next step that matches the topic of this article."


def ensure_disclosure_near_top(markdown: str, disclosure: str) -> str:
    if disclosure.lower() in markdown.lower():
        return markdown

    lines = markdown.splitlines()
    if lines and lines[0].startswith("# "):
        return "\n".join([lines[0], "", f"> {disclosure}", *lines[1:]])
    return f"> {disclosure}\n\n{markdown}"


def tracked_offer_url(post: BlogPost) -> str:
    if not post.offer_url:
        return ""

    parsed = urlparse(post.offer_url)
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    query.setdefault("utm_source", "finance_blog_agent")
    query.setdefault("utm_medium", "content")
    query.setdefault("utm_campaign", post.slug)
    query.setdefault("utm_content", post.funnel_stage or "article")
    return urlunparse(parsed._replace(query=urlencode(query)))


def estimate_revenue_score(post: BlogPost) -> int:
    score = 20
    text = post.markdown.lower()

    if 45 <= len(post.title) <= 85:
        score += 8
    if 110 <= len(post.seo_description) <= 170:
        score += 10
    if len(post.key_takeaways) >= 3:
        score += 8
    if post.markdown.count("## ") >= 4:
        score += 8
    if post.offer_url and post.cta_label:
        score += 16
    if post.cta_description and len(post.cta_description) >= 40:
        score += 8
    if post.funnel_stage in {"consideration", "conversion"}:
        score += 8
    if post.affiliate_disclosure or post.monetization_goal != "affiliate":
        score += 7
    if re.search(r"\b(checklist|framework|template|compare|mistakes|steps)\b", text):
        score += 7

    return min(score, 100)
