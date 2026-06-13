from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass
from datetime import date


@dataclass(frozen=True)
class KeywordCandidate:
    keyword: str
    cluster: str
    intent: str
    search_intent_score: int
    commercial_score: int
    competition_score: int
    traffic_score: int
    overall_score: float
    rationale: str

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


CLUSTERS = {
    "AI tools": [
        "best AI tools for {audience}",
        "AI tools for {task}",
        "how to use AI to {outcome}",
        "best AI apps for {audience}",
    ],
    "Coding with AI": [
        "how to build {project} with AI",
        "best AI coding assistant for {audience}",
        "AI coding workflow for {task}",
        "{tool_a} vs {tool_b} for coding",
    ],
    "Software comparisons": [
        "{tool_a} vs {tool_b} for {audience}",
        "best {software_type} for {audience}",
        "how to choose {software_type}",
        "{software_type} alternatives for {audience}",
    ],
    "Tech side hustles": [
        "how to make money with AI as a {audience}",
        "AI side hustle ideas for {audience}",
        "coding projects that make money",
        "automation services to sell to {audience}",
    ],
    "Raspberry Pi projects": [
        "Raspberry Pi projects for beginners",
        "Raspberry Pi automation projects",
        "Raspberry Pi home server tutorial",
        "Raspberry Pi AI projects",
    ],
    "Mac productivity": [
        "best Mac productivity apps for {audience}",
        "Mac automation workflows for {task}",
        "how to automate {task} on Mac",
        "best menu bar apps for Mac productivity",
    ],
}

AUDIENCES = [
    "students",
    "creators",
    "entrepreneurs",
    "coders",
    "freelancers",
    "small businesses",
]

TASKS = [
    "summarizing research",
    "planning content",
    "writing code faster",
    "managing client work",
    "building websites",
    "editing videos",
    "creating newsletters",
    "tracking expenses",
]

OUTCOMES = [
    "save five hours a week",
    "learn coding faster",
    "build a portfolio project",
    "start a small online business",
    "automate repetitive work",
    "create better content",
]

PROJECTS = [
    "a portfolio website",
    "an AI research assistant",
    "a task automation bot",
    "a newsletter generator",
    "a personal finance tracker",
    "a lead capture app",
]

TOOLS = [
    ("ChatGPT", "Claude"),
    ("Notion AI", "ChatGPT"),
    ("Cursor", "GitHub Copilot"),
    ("Zapier", "Make"),
    ("Notion", "Obsidian"),
    ("Airtable", "Notion"),
]

SOFTWARE_TYPES = [
    "AI note taking apps",
    "automation tools",
    "coding assistants",
    "project management apps",
    "newsletter platforms",
    "screen recording tools",
]

BROAD_REJECTS = {
    "ai",
    "technology",
    "coding",
    "software",
    "automation",
    "productivity",
    "make money online",
}


def discover_keywords(existing_keywords: set[str], limit: int = 30) -> list[KeywordCandidate]:
    today = date.today().isoformat()
    generated: list[str] = []

    for cluster, templates in CLUSTERS.items():
        for template in templates:
            for audience in AUDIENCES:
                for task in TASKS[:3]:
                    tool_a, tool_b = TOOLS[stable_index(f"{today}:{template}:{audience}:{task}", len(TOOLS))]
                    keyword = template.format(
                        audience=audience,
                        task=task,
                        outcome=OUTCOMES[stable_index(f"{today}:{task}", len(OUTCOMES))],
                        project=PROJECTS[stable_index(f"{today}:{audience}", len(PROJECTS))],
                        tool_a=tool_a,
                        tool_b=tool_b,
                        software_type=SOFTWARE_TYPES[
                            stable_index(f"{today}:{template}:{cluster}", len(SOFTWARE_TYPES))
                        ],
                    )
                    if keyword.lower() not in existing_keywords and not is_broad(keyword):
                        generated.append((cluster, keyword))

    unique: dict[str, str] = {}
    for cluster, keyword in generated:
        unique.setdefault(keyword.lower(), cluster)

    candidates = [
        score_keyword(keyword=keyword, cluster=cluster)
        for keyword, cluster in unique.items()
    ]
    candidates.sort(key=lambda item: item.overall_score, reverse=True)
    return candidates[:limit]


def score_keyword(keyword: str, cluster: str) -> KeywordCandidate:
    intent = detect_intent(keyword)
    search_intent_score = score_search_intent(keyword, intent)
    commercial_score = score_commercial(keyword)
    competition_score = score_competition(keyword)
    traffic_score = score_traffic(keyword)
    overall = round(
        (
            search_intent_score * 0.32
            + commercial_score * 0.28
            + competition_score * 0.22
            + traffic_score * 0.18
        ),
        1,
    )
    rationale = (
        f"{intent} intent, {cluster} cluster, commercial score {commercial_score}, "
        f"competition score {competition_score}."
    )
    return KeywordCandidate(
        keyword=keyword,
        cluster=cluster,
        intent=intent,
        search_intent_score=search_intent_score,
        commercial_score=commercial_score,
        competition_score=competition_score,
        traffic_score=traffic_score,
        overall_score=overall,
        rationale=rationale,
    )


def detect_intent(keyword: str) -> str:
    lowered = keyword.lower()
    if "best " in lowered or " vs " in lowered or "alternatives" in lowered:
        return "commercial"
    if lowered.startswith("how to") or "tutorial" in lowered:
        return "problem-solving"
    if "make money" in lowered or "to sell" in lowered:
        return "monetization"
    return "practical"


def score_search_intent(keyword: str, intent: str) -> int:
    score = 5
    if intent in {"commercial", "problem-solving", "monetization"}:
        score += 3
    if any(word in keyword for word in ["for ", "with ", "how to", "best ", " vs "]):
        score += 1
    return min(score, 10)


def score_commercial(keyword: str) -> int:
    lowered = keyword.lower()
    score = 4
    if any(term in lowered for term in ["best", "tools", "apps", "software", "assistant", "platform"]):
        score += 3
    if any(term in lowered for term in ["vs", "alternatives", "choose", "review"]):
        score += 2
    if any(term in lowered for term in ["make money", "sell", "client", "business"]):
        score += 1
    return min(score, 10)


def score_competition(keyword: str) -> int:
    words = keyword.split()
    score = 4
    if len(words) >= 6:
        score += 3
    if any(term in keyword for term in ["for students", "for creators", "for freelancers", "Raspberry Pi"]):
        score += 2
    if len(words) <= 3:
        score -= 3
    return max(1, min(score, 10))


def score_traffic(keyword: str) -> int:
    score = 5
    if any(term in keyword.lower() for term in ["ai", "chatgpt", "coding", "automation", "mac", "raspberry pi"]):
        score += 2
    if any(term in keyword.lower() for term in ["best", "how to", "vs"]):
        score += 1
    return min(score, 10)


def is_broad(keyword: str) -> bool:
    lowered = keyword.strip().lower()
    return lowered in BROAD_REJECTS or len(lowered.split()) < 4


def stable_index(value: str, length: int) -> int:
    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()
    return int(digest[:8], 16) % length
