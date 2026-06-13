from __future__ import annotations

import argparse
import sys

from .agent import BlogPostRequest, demo_post, generate_post
from .affiliate import apply_affiliate_opportunity
from .compliance import run_compliance_checks
from .config import load_settings
from .monetization import apply_monetization, MonetizationContext
from .publishers import publish_to_wordpress
from .site import build_static_site, write_static_site


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "draft":
        return draft_command(args)
    if args.command == "app":
        from .app import run_app

        return run_app(args.host, args.port)
    if args.command == "build":
        return build_command()

    parser.error("Unknown command")
    return 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="technology-blog-agent",
        description="Create polished AI, coding, automation, and technology blog posts.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    app = subparsers.add_parser("app", help="Run the background web application")
    app.add_argument("--host", default="127.0.0.1", help="Host to bind")
    app.add_argument("--port", type=int, default=8787, help="Port to bind")

    draft = subparsers.add_parser("draft", help="Generate and publish a blog draft")
    draft.add_argument("--topic", required=True, help="Blog topic or working title")
    draft.add_argument(
        "--audience",
        default="students, creators, entrepreneurs, and tech enthusiasts",
        help="Target reader",
    )
    draft.add_argument(
        "--angle",
        default="practical, modern, and action-oriented with clear examples",
        help="Editorial angle",
    )
    draft.add_argument(
        "--keywords",
        default="",
        help="Comma-separated SEO keywords",
    )
    draft.add_argument(
        "--length",
        default="1,200 to 1,500 words",
        help="Target article length",
    )
    draft.add_argument(
        "--publish",
        choices=["local", "wordpress", "none"],
        default="local",
        help="Where to publish after generation",
    )
    draft.add_argument(
        "--status",
        choices=["draft", "publish", "private"],
        default="draft",
        help="WordPress post status",
    )
    draft.add_argument(
        "--demo",
        action="store_true",
        help="Create a local sample without calling the OpenAI API",
    )
    draft.add_argument(
        "--skip-quality-gate",
        action="store_true",
        help="Allow publishing even if the quality gate flags issues",
    )

    subparsers.add_parser("build", help="Rebuild the static website assets for production deployment")

    return parser


def build_command() -> int:
    settings = load_settings()
    result = build_static_site(settings)
    print("Built static site:")
    for label, path in result.items():
        print(f"- {label}: {path}")
    return 0


def draft_command(args: argparse.Namespace) -> int:
    settings = load_settings()
    keywords = [item.strip() for item in args.keywords.split(",") if item.strip()]
    request = BlogPostRequest(
        topic=args.topic,
        audience=args.audience,
        angle=args.angle,
        keywords=keywords,
        length=args.length,
    )

    try:
        post = demo_post(args.topic) if args.demo else generate_post(settings, request)
    except Exception as exc:
        print(f"Generation failed: {exc}", file=sys.stderr)
        return 1

    context = apply_affiliate_opportunity(
        MonetizationContext(
            monetization_goal="email_list",
            funnel_stage="awareness",
            offer_name="Weekly AI Tool Brief",
            offer_url="",
            cta_label="Join the weekly tool brief",
            cta_description=(
                "Get a concise weekly email with AI tools, automation workflows, "
                "coding project ideas, and software picks worth testing."
            ),
            affiliate_disclosure="",
            conversion_event="newsletter_signup",
        ),
        f"{post.title}\n{post.subtitle}\n{post.markdown}",
        settings.root,
    )
    post = apply_monetization(post, context)
    report = run_compliance_checks(post, settings)
    if not report.passed:
        print("Compliance gate flagged this draft:", file=sys.stderr)
        for issue in report.issues:
            print(f"- {issue}", file=sys.stderr)
        if not args.skip_quality_gate:
            print("Use --skip-quality-gate to save anyway after review.", file=sys.stderr)
            return 2

    result = {}
    if args.publish in {"local", "wordpress"}:
        result = write_static_site(post, settings)

    if args.publish == "wordpress":
        try:
            wp_result = publish_to_wordpress(post, settings, status=args.status)
        except Exception as exc:
            print(f"WordPress publishing failed: {exc}", file=sys.stderr)
            return 1
        result["wordpress_url"] = wp_result.get("link", "")
        result["wordpress_id"] = str(wp_result.get("id", ""))

    print(f"Created: {post.title}")
    if result.get("index_html"):
        print(f"Site index: {result['index_html']}")
    if result.get("article_html"):
        print(f"Article page: {result['article_html']}")
    if result.get("markdown"):
        print(f"Markdown: {result['markdown']}")
    if result.get("wordpress_url"):
        print(f"WordPress: {result['wordpress_url']}")
    if report.warnings:
        print("Warnings:")
        for warning in report.warnings:
            print(f"- {warning}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
