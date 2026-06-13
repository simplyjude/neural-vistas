from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .agent import BlogPost
from .config import Settings
from .quality import quality_report


@dataclass
class ComplianceReport:
    passed: bool
    issues: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


RISKY_FACT_PATTERNS = [
    r"\$\d",
    r"\bfree\b",
    r"\bunlimited\b",
    r"\bsecure\b",
    r"\bfastest\b",
    r"\bbest\b",
    r"\bcheapest\b",
    r"\bpricing\b",
    r"\bprivacy\b",
    r"\bsecurity\b",
    r"\bperformance\b",
]


def run_compliance_checks(post: BlogPost, settings: Settings) -> ComplianceReport:
    issues: list[str] = []
    warnings: list[str] = []

    quality = quality_report(post)
    issues.extend(quality.issues)
    warnings.extend(quality.warnings)

    similarity = max_self_similarity(post, settings.output_dir / "posts")
    if similarity >= 0.28:
        issues.append(f"Potential self-plagiarism: article similarity is {similarity:.0%}.")
    elif similarity >= 0.18:
        warnings.append(f"Similarity warning: article overlaps existing content by {similarity:.0%}.")

    risky_claims = find_risky_claims(post.markdown)
    if risky_claims and "http" not in post.markdown.lower():
        warnings.append(
            "Potential factual claims need source verification: "
            + ", ".join(sorted(set(risky_claims))[:8])
        )

    if post.monetization_goal == "affiliate" and not post.affiliate_disclosure:
        issues.append("Affiliate content requires clear disclosure before publishing.")

    if "I tested" in post.markdown or "my experience" in post.markdown.lower():
        warnings.append("Article appears to imply personal experience; verify this is true before publishing.")

    return ComplianceReport(passed=not issues, issues=issues, warnings=warnings)


def max_self_similarity(post: BlogPost, posts_dir: Path) -> float:
    if not posts_dir.exists():
        return 0.0
    current = shingles(post.markdown)
    if not current:
        return 0.0
    highest = 0.0
    for path in posts_dir.glob("*.md"):
        if path.stem == post.slug:
            continue
        other = shingles(path.read_text(encoding="utf-8", errors="ignore"))
        if not other:
            continue
        highest = max(highest, len(current & other) / max(1, len(current | other)))
    return highest


def shingles(text: str, size: int = 8) -> set[tuple[str, ...]]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {tuple(words[index : index + size]) for index in range(max(0, len(words) - size + 1))}


def find_risky_claims(markdown: str) -> list[str]:
    claims: list[str] = []
    for pattern in RISKY_FACT_PATTERNS:
        if re.search(pattern, markdown, flags=re.IGNORECASE):
            claims.append(pattern.strip(r"\b").replace("\\", ""))
    return claims
