from __future__ import annotations

from datetime import date

from .config import Settings
from .research import discover_keywords
from .store import CampaignInput, StateStore, parse_times


def run_daily_pipeline(store: StateStore, settings: Settings, force: bool = False) -> list[int]:
    if not settings.auto_pipeline_enabled and not force:
        return []
    if store.automation_ran_today("keyword_discovery") and not force:
        return []

    existing = store.existing_keywords()
    candidates = discover_keywords(existing, limit=30)
    store.save_keyword_candidates(candidates)

    selected = select_diverse_candidates(
        candidates,
        min_score=settings.auto_min_score,
        limit=max(1, min(settings.auto_topics_per_day, 5)),
    )

    created_campaign_ids: list[int] = []
    post_times = parse_times(settings.auto_post_times)
    demo_mode = settings.auto_demo_mode or not bool(settings.openai_api_key)

    for index, candidate in enumerate(selected):
        post_time = post_times[index % len(post_times)]
        campaign = CampaignInput(
            name=f"Auto: {candidate.keyword}",
            instruction=(
                "Create a high-quality, useful technology article. Satisfy the search "
                "intent completely, include real-world examples, step-by-step guidance "
                "when useful, FAQs, a strong conclusion, internal linking opportunities, "
                "and one monetization path without spam or keyword stuffing."
            ),
            topic=candidate.keyword,
            audience="students, creators, entrepreneurs, and tech enthusiasts",
            angle=(
                f"SEO brief: intent={candidate.intent}; cluster={candidate.cluster}; "
                f"score={candidate.overall_score}/10; rationale={candidate.rationale}. "
                "Write 1500-3000 words for real publishing quality."
            ),
            keywords=[candidate.keyword, candidate.cluster, candidate.intent],
            total_posts=1,
            start_date=date.today(),
            post_times=[post_time],
            publish_target=settings.auto_publish_target,
            wp_status=settings.auto_wordpress_status,
            demo_mode=demo_mode,
            monetization_goal=infer_monetization_goal(candidate.keyword),
            funnel_stage=infer_funnel_stage(candidate.intent),
            offer_name=offer_name_for(candidate.keyword),
            offer_url="",
            cta_label="Join the weekly tool brief",
            cta_description=(
                "Get a concise weekly email with AI tools, automation workflows, "
                "coding project ideas, and software picks worth testing."
            ),
            affiliate_disclosure="",
            conversion_event="newsletter_signup",
        )
        created_campaign_ids.append(store.create_campaign(campaign))
        store.mark_keyword_status(candidate.keyword, "selected")

    for candidate in candidates:
        if candidate not in selected:
            store.mark_keyword_status(candidate.keyword, "rejected" if candidate.overall_score < settings.auto_min_score else "candidate")

    store.mark_automation_run(
        "keyword_discovery",
        {
            "candidates": len(candidates),
            "selected": len(selected),
            "campaign_ids": created_campaign_ids,
        },
    )
    store.log(
        "info",
        f"Daily pipeline selected {len(selected)} of {len(candidates)} keyword candidates.",
    )
    return created_campaign_ids


def select_diverse_candidates(candidates, min_score: float, limit: int):
    selected = []
    cluster_counts: dict[str, int] = {}
    fingerprints: set[str] = set()
    for candidate in candidates:
        if candidate.overall_score < min_score:
            continue
        fingerprint = keyword_fingerprint(candidate.keyword)
        if fingerprint in fingerprints:
            continue
        if cluster_counts.get(candidate.cluster, 0) >= 2:
            continue
        selected.append(candidate)
        fingerprints.add(fingerprint)
        cluster_counts[candidate.cluster] = cluster_counts.get(candidate.cluster, 0) + 1
        if len(selected) >= limit:
            return selected

    for candidate in candidates:
        if candidate.overall_score < min_score or candidate in selected:
            continue
        selected.append(candidate)
        if len(selected) >= limit:
            break
    return selected


def keyword_fingerprint(keyword: str) -> str:
    stopwords = {"for", "with", "the", "a", "an", "to", "and", "or", "students", "creators", "freelancers", "entrepreneurs", "coders", "small", "businesses"}
    words = [word for word in keyword.lower().replace("-", " ").split() if word not in stopwords]
    return " ".join(words[:5])


def infer_monetization_goal(keyword: str) -> str:
    lowered = keyword.lower()
    if any(term in lowered for term in ["best", "vs", "alternatives", "tools", "apps"]):
        return "affiliate"
    if any(term in lowered for term in ["make money", "sell", "business"]):
        return "digital_product"
    return "email_list"


def infer_funnel_stage(intent: str) -> str:
    if intent == "commercial":
        return "consideration"
    if intent == "monetization":
        return "conversion"
    return "awareness"


def offer_name_for(keyword: str) -> str:
    lowered = keyword.lower()
    if "raspberry pi" in lowered:
        return "Raspberry Pi Project Checklist"
    if "coding" in lowered or "build" in lowered:
        return "Coding Project Starter Kit"
    if "automation" in lowered:
        return "Automation Workflow Checklist"
    return "Weekly AI Tool Brief"
