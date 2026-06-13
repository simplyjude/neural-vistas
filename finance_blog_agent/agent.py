from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from .config import Settings


DISCLOSURE = (
    "This article is for informational and educational purposes. Product details, "
    "pricing, and availability can change, so verify important information before "
    "making a purchase or business decision."
)


POST_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "title": {"type": "string"},
        "subtitle": {"type": "string"},
        "slug": {"type": "string"},
        "excerpt": {"type": "string"},
        "seo_title": {"type": "string"},
        "seo_description": {"type": "string"},
        "category": {"type": "string"},
        "tags": {"type": "array", "items": {"type": "string"}},
        "key_takeaways": {"type": "array", "items": {"type": "string"}},
        "compliance_notes": {"type": "array", "items": {"type": "string"}},
        "hero_prompt": {"type": "string"},
        "markdown": {"type": "string"},
    },
    "required": [
        "title",
        "subtitle",
        "slug",
        "excerpt",
        "seo_title",
        "seo_description",
        "category",
        "tags",
        "key_takeaways",
        "compliance_notes",
        "hero_prompt",
        "markdown",
    ],
}


@dataclass
class BlogPostRequest:
    topic: str
    audience: str = "students, creators, entrepreneurs, and tech enthusiasts"
    angle: str = "practical, modern, and action-oriented with clear examples"
    keywords: list[str] = field(default_factory=list)
    length: str = "1,500 to 3,000 words"
    voice: str = "professional, sharp, practical, and future-focused"
    monetization_goal: str = "email_list"
    funnel_stage: str = "awareness"
    offer_name: str = ""
    offer_url: str = ""
    cta_label: str = ""
    cta_description: str = ""
    conversion_event: str = "lead"


@dataclass
class BlogPost:
    title: str
    subtitle: str
    slug: str
    excerpt: str
    seo_title: str
    seo_description: str
    category: str
    tags: list[str]
    key_takeaways: list[str]
    compliance_notes: list[str]
    hero_prompt: str
    markdown: str
    monetization_goal: str = ""
    funnel_stage: str = ""
    offer_name: str = ""
    offer_url: str = ""
    cta_label: str = ""
    cta_description: str = ""
    affiliate_disclosure: str = ""
    conversion_event: str = ""
    revenue_score: int = 0
    disclosure: str = DISCLOSURE
    created_at: str = field(default_factory=lambda: date.today().isoformat())

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> "BlogPost":
        slug = slugify(str(payload.get("slug") or payload.get("title") or "finance-post"))
        markdown = str(payload.get("markdown", "")).strip()
        if DISCLOSURE.lower() not in markdown.lower():
            markdown = f"{markdown}\n\n---\n\n**Disclosure:** {DISCLOSURE}"

        return cls(
            title=str(payload["title"]).strip(),
            subtitle=str(payload["subtitle"]).strip(),
            slug=slug,
            excerpt=str(payload["excerpt"]).strip(),
            seo_title=str(payload["seo_title"]).strip(),
            seo_description=str(payload["seo_description"]).strip(),
            category=str(payload["category"]).strip() or "AI Tools",
            tags=[str(tag).strip() for tag in payload.get("tags", []) if str(tag).strip()],
            key_takeaways=[
                str(item).strip()
                for item in payload.get("key_takeaways", [])
                if str(item).strip()
            ],
            compliance_notes=[
                str(item).strip()
                for item in payload.get("compliance_notes", [])
                if str(item).strip()
            ],
            hero_prompt=str(payload["hero_prompt"]).strip(),
            markdown=markdown,
            monetization_goal=str(payload.get("monetization_goal", "email_list")).strip(),
            funnel_stage=str(payload.get("funnel_stage", "awareness")).strip(),
            offer_name=str(payload.get("offer_name", "")).strip(),
            offer_url=str(payload.get("offer_url", "")).strip(),
            cta_label=str(payload.get("cta_label", "Join the weekly tool brief")).strip(),
            cta_description=str(
                payload.get(
                    "cta_description",
                    "Get one practical weekly email with useful AI tools, automation workflows, coding project ideas, and software picks.",
                )
            ).strip(),
            affiliate_disclosure=str(payload.get("affiliate_disclosure", "")).strip(),
            conversion_event=str(payload.get("conversion_event", "")).strip(),
            revenue_score=int(payload.get("revenue_score", 0) or 0),
        )

    def as_metadata(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "subtitle": self.subtitle,
            "slug": self.slug,
            "excerpt": self.excerpt,
            "seo_title": self.seo_title,
            "seo_description": self.seo_description,
            "category": self.category,
            "tags": self.tags,
            "key_takeaways": self.key_takeaways,
            "compliance_notes": self.compliance_notes,
            "hero_prompt": self.hero_prompt,
            "monetization_goal": self.monetization_goal,
            "funnel_stage": self.funnel_stage,
            "offer_name": self.offer_name,
            "offer_url": self.offer_url,
            "cta_label": self.cta_label,
            "cta_description": self.cta_description,
            "affiliate_disclosure": self.affiliate_disclosure,
            "conversion_event": self.conversion_event,
            "revenue_score": self.revenue_score,
            "created_at": self.created_at,
        }


def generate_post(settings: Settings, request: BlogPostRequest) -> BlogPost:
    if not settings.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is missing. Add it to .env or run with --demo.")

    try:
        from openai import OpenAI
    except ImportError as exc:
        raise RuntimeError(
            "The OpenAI Python package is not installed. Run: pip install -r requirements.txt"
        ) from exc

    client = OpenAI(api_key=settings.openai_api_key)
    prompt = load_system_prompt(settings.prompt_path)

    response = client.responses.create(
        model=settings.openai_model,
        reasoning={"effort": settings.reasoning_effort},
        instructions=prompt,
        input=build_user_brief(request),
        text={
            "format": {
                "type": "json_schema",
                "name": "finance_blog_post",
                "strict": True,
                "schema": POST_SCHEMA,
            }
        },
    )

    payload = json.loads(response.output_text)
    return BlogPost.from_payload(payload)


def build_user_brief(request: BlogPostRequest) -> str:
    keywords = ", ".join(request.keywords) if request.keywords else "none provided"
    offer = request.offer_name or "none configured"
    cta = request.cta_label or "none configured"
    return f"""
Create a professional technology blog post for a high-end tech publication.

Topic: {request.topic}
Audience: {request.audience}
Angle: {request.angle}
Target length: {request.length}
Voice: {request.voice}
SEO keywords: {keywords}
Monetization goal: {request.monetization_goal}
Funnel stage: {request.funnel_stage}
Offer: {offer}
CTA label: {cta}
CTA description: {request.cta_description or "none configured"}
Conversion event: {request.conversion_event}
Current date: {date.today().isoformat()}

Return only the JSON object matching the schema. The markdown field must contain
the full article body with:
- an H1 title
- a concise introduction
- H2 and H3 sections
- an SEO brief section near the top with search intent, reader goal, and article promise
- a practical checklist or framework
- real-world examples
- step-by-step instructions when the topic is procedural
- a comparison table when the topic involves tools, apps, alternatives, or "vs"
- an FAQ section with at least 4 questions
- a balanced limitations, risks, or tradeoffs section
- a final summary
- a natural bridge to the configured offer when one is relevant
- the required informational disclosure
- a "Sources and verification notes" section listing factual claims the owner
  should verify before publishing, especially pricing, security, privacy, and
  performance claims
- suggested image alt text
- schema markup notes

Originality and compliance guidance:
- Generate original explanations, examples, comparisons, and opinions.
- Do not copy, closely paraphrase, or rewrite competitor articles.
- Do not reproduce product documentation, marketing copy, copyrighted tables, or
  long quotes.
- Do not claim personal testing or hands-on experience unless the brief explicitly
  provides that evidence.
- Do not use copyrighted images; describe only licensed, generated, or properly
  attributed image options.
- For affiliate-style recommendations, include a clear disclosure and separate
  editorial reasoning from commercial CTAs.

Internal linking guidance:
- Include a short "Related reading" section with at least 5 descriptive internal
  link placeholders using relative URLs like /posts/example-topic/.
- Build or reinforce one of these clusters: AI tools, Coding with AI, Tech side
  hustles, Raspberry Pi projects, or Mac productivity.

Revenue guidance:
- Prioritize reader trust and concrete usefulness over aggressive selling.
- Match the CTA to the funnel stage: awareness should invite learning, consideration
  should invite comparison or a checklist, conversion should invite a clear next step.
- Do not make earnings promises, investment recommendations, or urgency-based claims.
- Every article must include at least one monetization path: affiliate/software
  recommendation, email signup CTA, or digital product CTA.
""".strip()


def load_system_prompt(prompt_path: Path) -> str:
    if prompt_path.exists():
        return prompt_path.read_text(encoding="utf-8")
    return (
        "You are a senior technology editor and SEO strategist. Create clear, "
        "accurate, useful content about AI tools, coding, automation, software, "
        "productivity, and emerging technology. Never invent current pricing, "
        "features, benchmarks, or earnings claims."
    )


def demo_post(topic: str) -> BlogPost:
    title = title_from_topic(topic)
    slug = slugify(title)
    category = category_from_topic(topic)
    payload = {
        "title": title,
        "subtitle": "A practical framework for choosing tools, building faster, and turning tech skills into leverage.",
        "slug": slug,
        "excerpt": (
            "A practical guide to the tools, workflows, tradeoffs, and next steps "
            "builders should understand before adopting new technology."
        ),
        "seo_title": f"{title} | AI Tools and Tech Guide",
        "seo_description": (
            "Learn a practical technology framework with clear steps, tool checks, "
            "automation ideas, and useful workflows for modern builders."
        ),
        "category": category,
        "tags": tags_for_category(category),
        "key_takeaways": [
            "Start with the workflow problem before choosing a tool.",
            "Automation is most valuable when it removes repeated decisions, not just clicks.",
            "A small, tested stack beats a large collection of disconnected apps.",
        ],
        "compliance_notes": [
            "Informational tone only.",
            "No guaranteed income or productivity claims.",
            "Includes verification and disclosure language.",
        ],
        "hero_prompt": (
            "Editorial technology image: a clean workstation, code editor, AI app "
            "dashboard, automation flow notes, and modern device setup."
        ),
        "markdown": f"""# {title}

Technology decisions are easier to make when they begin with a workflow instead of hype. AI tools, automation apps, coding frameworks, and productivity platforms can all save time, but only when they solve a real bottleneck.

## SEO Brief

- Search intent: The reader wants a practical way to evaluate tools, workflows, or projects before spending time or money.
- Reader goal: Find a clear process that helps them save time, learn faster, or create an online income opportunity.
- Article promise: This guide gives a repeatable framework, examples, comparison criteria, and next steps without hype.

## Start With The Job The Tool Has To Do

Before comparing apps or frameworks, define the job. A student trying to learn faster, a creator producing more content, and an entrepreneur automating client operations need different stacks.

Ask three questions:

- What task is repeated often enough to automate?
- What output needs to improve: speed, quality, revenue, learning, or consistency?
- What would make the tool worth keeping after 30 days?

These questions keep the focus on fit. A powerful tool for one workflow can be unnecessary complexity for another.

## Build Around Leverage, Not Novelty

The best tools create leverage: they reduce repeated work, improve output quality, or unlock a capability that was previously too slow or expensive. Novelty alone is not enough.

For example, a student might use an AI summarizer to turn lecture notes into study questions. A creator might use an automation tool to move video ideas from a notes app into a publishing calendar. An entrepreneur might connect a form, spreadsheet, and email tool so new leads are organized without manual copying.

### A Simple Tool Checklist

- Setup: Can you get value in the first hour?
- Integration: Does it connect with tools you already use?
- Output: Does it improve the final work or only make the process feel busier?
- Cost: Is the paid plan justified by time saved or revenue created?
- Reliability: Can you trust it for repeated work?

## Design A Small Stack

A practical tech stack usually has a few clear layers: creation, storage, automation, publishing, analytics, and learning. Most people do not need more apps. They need cleaner handoffs between the apps they already use.

Start with one workflow. Map the steps. Remove one repeated action. Then decide whether a new AI tool, script, template, or automation is the right fix.

| Need | Useful tool type | What to check |
| --- | --- | --- |
| Learn faster | AI tutor or note app | Accuracy, citations, export options |
| Build faster | Coding assistant | Project context, code quality, privacy |
| Save admin time | Automation platform | Integrations, error handling, cost |
| Publish consistently | Content workflow app | Templates, approvals, analytics |

## Step-by-Step Setup

1. Choose one workflow that repeats every week.
2. Write down every step from start to finish.
3. Mark the steps that are boring, repetitive, or easy to forget.
4. Pick one tool or script to improve only those steps.
5. Run the workflow three times and document what changed.
6. Keep the system only if it saves time, improves quality, or creates a useful new capability.

## Watch The Tradeoffs

Every tool has tradeoffs. AI systems can be wrong. No-code automations can break silently. Software pricing changes. Integrations disappear. Coding projects need maintenance. Treat new tools as systems to test, not magic.

Use a lightweight review process:

1. Test the tool on one real workflow.
2. Measure the before-and-after result.
3. Document the setup.
4. Keep it only if it saves time, improves output, or creates a new opportunity.

## Common Mistakes To Avoid

The most common mistake is collecting tools instead of building workflows. Another is automating a bad process too early. A third is assuming that AI output is ready without review.

The better approach is simple: learn enough to understand the system, automate the repeatable parts, and keep human judgment where accuracy and taste matter.

## FAQ

### What is the best way to choose a new AI tool?

Start with the workflow, not the tool. If the tool does not improve a specific repeated task, it probably adds clutter.

### Should students use AI tools for learning?

Yes, when they use them to practice, summarize, quiz themselves, and understand concepts. They should still verify answers and avoid submitting unreviewed AI output as their own work.

### Can automation tools help creators make money online?

They can help creators publish more consistently, organize leads, and reduce admin work. They do not guarantee income; the offer, audience, and quality of work still matter.

### When is coding better than no-code automation?

Coding is usually better when the workflow needs custom logic, repeatability, version control, or lower long-term cost. No-code is better for fast tests and simple integrations.

## Related Reading

- [Best AI tools for creators](/posts/best-ai-tools-for-creators/)
- [AI coding assistants comparison](/posts/ai-coding-assistants-comparison/)
- [Automation workflows for beginners](/posts/automation-workflows-for-beginners/)
- [Mac productivity apps for students](/posts/mac-productivity-apps-for-students/)
- [Raspberry Pi automation projects](/posts/raspberry-pi-automation-projects/)

## Image Alt Text

Suggested image alt text: Modern desk setup showing an AI tool dashboard, code editor, automation workflow diagram, and productivity notes.

## Schema Markup Notes

Use Article schema with headline, description, author, publisher, datePublished, articleSection, and keywords. Add FAQPage schema later if the publishing platform supports page-level FAQ markup.

## Final Thoughts

The strongest technology habits are practical: define the workflow, choose a small stack, test before committing, and measure the result. The point is not to use every new tool. The point is to build useful systems that help you learn faster, create more, and capture more opportunity.

---

**Disclosure:** {DISCLOSURE}
""",
    }
    return BlogPost.from_payload(payload)


def title_from_topic(topic: str) -> str:
    clean = " ".join(topic.strip().split())
    if not clean:
        return "A Practical Investing Framework"
    if len(clean) > 85:
        clean = clean[:82].rstrip() + "..."
    if clean.endswith("?"):
        return editorial_title_case(clean)
    if re.match(r"^(how|why|when|what|best|build|review|compare|automate)\b", clean, flags=re.IGNORECASE):
        return editorial_title_case(clean)
    return f"How To Think About {editorial_title_case(clean)}"


def editorial_title_case(value: str) -> str:
    small_words = {"a", "an", "and", "as", "at", "but", "by", "for", "in", "of", "on", "or", "the", "to", "with"}
    acronyms = {"ai": "AI", "api": "API", "seo": "SEO", "ui": "UI", "ux": "UX", "saas": "SaaS"}
    words = value.split()
    titled: list[str] = []
    for index, word in enumerate(words):
        lowered = word.lower()
        is_edge = index == 0 or index == len(words) - 1
        if lowered in small_words and not is_edge:
            titled.append(lowered)
            continue
        titled.append(
            "-".join(acronyms.get(part.lower(), part[:1].upper() + part[1:].lower()) for part in word.split("-"))
        )
    return " ".join(titled)


def category_from_topic(topic: str) -> str:
    lowered = topic.lower()
    if any(term in lowered for term in ["coding", "code", "python", "javascript", "project", "developer"]):
        return "Coding Projects"
    if any(term in lowered for term in ["review", "software", "app", "tool stack"]):
        return "Software Reviews"
    if any(term in lowered for term in ["automation", "automates", "workflow", "zapier", "make.com"]):
        return "Automation"
    if any(term in lowered for term in ["productivity", "notion", "calendar", "task"]):
        return "Productivity Apps"
    if any(term in lowered for term in ["emerging", "future", "robotics", "spatial", "agent"]):
        return "Emerging Tech"
    return "AI Tools"


def tags_for_category(category: str) -> list[str]:
    mapping = {
        "AI Tools": ["AI Tools", "Automation", "Productivity", "Make Money Online"],
        "Coding Projects": ["Coding", "Projects", "Automation", "Learning"],
        "Software Reviews": ["Software Reviews", "Productivity Apps", "Tool Stack", "Buying Guide"],
        "Automation": ["Automation", "Workflows", "No-Code", "Productivity"],
        "Productivity Apps": ["Productivity Apps", "Systems", "Creators", "Students"],
        "Emerging Tech": ["Emerging Tech", "AI", "Future of Work", "Trends"],
    }
    return mapping.get(category, ["Technology", "AI", "Productivity", "Software"])


def slugify(value: str) -> str:
    value = value.lower()
    value = re.sub(r"[^a-z0-9]+", "-", value)
    value = value.strip("-")
    return value or "finance-post"
