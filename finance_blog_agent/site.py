from __future__ import annotations

import html
import json
import re
from datetime import datetime
from email.utils import format_datetime
from pathlib import Path
from typing import Iterable
from urllib.parse import quote, urljoin

from .agent import BlogPost
from .config import Settings
from .monetization import tracked_offer_url


def write_static_site(post: BlogPost, settings: Settings) -> dict[str, str]:
    posts_dir = settings.output_dir / "posts"
    article_dir = settings.public_dir / "posts" / post.slug
    assets_dir = settings.public_dir / "assets"

    posts_dir.mkdir(parents=True, exist_ok=True)
    article_dir.mkdir(parents=True, exist_ok=True)
    assets_dir.mkdir(parents=True, exist_ok=True)

    markdown_path = posts_dir / f"{post.slug}.md"
    metadata_path = posts_dir / f"{post.slug}.json"
    article_path = article_dir / "index.html"
    index_path = settings.public_dir / "index.html"
    css_path = assets_dir / "styles.css"
    tracking_path = assets_dir / "tracking.js"

    markdown_path.write_text(render_markdown_file(post), encoding="utf-8")
    metadata_path.write_text(
        json.dumps(post.as_metadata(), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    css_path.write_text(STYLES, encoding="utf-8")
    tracking_path.write_text(TRACKING_SCRIPT, encoding="utf-8")

    all_posts = load_all_posts(posts_dir)
    article_path.write_text(render_article_page(post, settings, all_posts), encoding="utf-8")
    index_path.write_text(render_index_page(all_posts, settings), encoding="utf-8")
    write_support_pages(settings)
    write_ads_txt(settings)
    write_discovery_files(settings, all_posts)
    write_og_images(settings, all_posts)

    return {
        "markdown": str(markdown_path),
        "metadata": str(metadata_path),
        "article_html": str(article_path),
        "index_html": str(index_path),
        "css": str(css_path),
        "sitemap": str(settings.public_dir / "sitemap.xml"),
        "rss": str(settings.public_dir / "feed.xml"),
        "robots": str(settings.public_dir / "robots.txt"),
    }


def build_static_site(settings: Settings) -> dict[str, str]:
    posts_dir = settings.output_dir / "posts"
    assets_dir = settings.public_dir / "assets"
    settings.public_dir.mkdir(parents=True, exist_ok=True)
    assets_dir.mkdir(parents=True, exist_ok=True)

    all_posts = load_all_posts(posts_dir)
    (assets_dir / "styles.css").write_text(STYLES, encoding="utf-8")
    (assets_dir / "tracking.js").write_text(TRACKING_SCRIPT, encoding="utf-8")
    (settings.public_dir / "index.html").write_text(render_index_page(all_posts, settings), encoding="utf-8")
    write_support_pages(settings)
    write_ads_txt(settings)
    write_discovery_files(settings, all_posts)
    write_og_images(settings, all_posts)
    return {
        "index_html": str(settings.public_dir / "index.html"),
        "sitemap": str(settings.public_dir / "sitemap.xml"),
        "rss": str(settings.public_dir / "feed.xml"),
        "robots": str(settings.public_dir / "robots.txt"),
    }


def render_markdown_file(post: BlogPost) -> str:
    metadata = post.as_metadata()
    lines = ["---"]
    for key, value in metadata.items():
        if isinstance(value, list):
            lines.append(f"{key}:")
            for item in value:
                lines.append(f"  - {item}")
        else:
            lines.append(f"{key}: {value}")
    lines.append("---")
    lines.append("")
    lines.append(post.markdown)
    return "\n".join(lines)


def load_all_posts(posts_dir: Path) -> list[dict[str, object]]:
    posts: list[dict[str, object]] = []
    for metadata_path in sorted(posts_dir.glob("*.json")):
        try:
            posts.append(json.loads(metadata_path.read_text(encoding="utf-8")))
        except json.JSONDecodeError:
            continue
    return sorted(posts, key=lambda item: str(item.get("created_at", "")), reverse=True)


def render_article_page(
    post: BlogPost,
    settings: Settings,
    all_posts: Iterable[dict[str, object]] | None = None,
) -> str:
    article_html = render_markdown(post.markdown)
    takeaways = "".join(f"<li>{html.escape(item)}</li>" for item in post.key_takeaways)
    tags = "".join(f"<span>{html.escape(tag)}</span>" for tag in post.tags)
    monetization_block = render_monetization_block(post)
    schema = render_article_schema(post, settings)
    analytics = render_analytics(settings)
    related = render_related_posts(post, list(all_posts or []))
    canonical = absolute_url(settings, f"posts/{post.slug}/")
    og_image = absolute_url(settings, f"assets/og-{post.slug}.svg")

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(post.seo_title)}</title>
  <meta name="description" content="{html.escape(post.seo_description)}">
  <link rel="canonical" href="{html.escape(canonical, quote=True)}">
  <meta name="author" content="{html.escape(settings.author_name)}">
  <meta name="robots" content="index, follow, max-image-preview:large">
  <meta property="og:type" content="article">
  <meta property="og:site_name" content="{html.escape(settings.site_name)}">
  <meta property="og:title" content="{html.escape(post.title)}">
  <meta property="og:description" content="{html.escape(post.excerpt or post.seo_description)}">
  <meta property="og:url" content="{html.escape(canonical, quote=True)}">
  <meta property="og:image" content="{html.escape(og_image, quote=True)}">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="{html.escape(post.title)}">
  <meta name="twitter:description" content="{html.escape(post.excerpt or post.seo_description)}">
  <meta name="twitter:image" content="{html.escape(og_image, quote=True)}">
  {schema}
  {analytics}
  <link rel="stylesheet" href="../../assets/styles.css">
  <link rel="alternate" type="application/rss+xml" title="{html.escape(settings.site_name)} RSS" href="{html.escape(absolute_url(settings, "feed.xml"), quote=True)}">
</head>
<body>
  <header class="site-header">
    <a class="brand" href="../../index.html">{html.escape(settings.site_name)}</a>
    <nav class="site-nav" aria-label="Primary">
      <a href="../../index.html#ai-tools">AI Tools</a>
      <a href="../../index.html#coding">Coding</a>
      <a href="../../index.html#automation">Automation</a>
      <a href="../../index.html#reviews">Reviews</a>
    </nav>
  </header>

  <main>
    <section class="article-hero">
      <div class="article-hero__inner">
        <p class="kicker">{html.escape(post.category)} / {html.escape(post.created_at)}</p>
        <h1>{html.escape(post.title)}</h1>
        <p class="subtitle">{html.escape(post.subtitle)}</p>
        <div class="tag-row">{tags}</div>
      </div>
    </section>

    <section class="article-shell">
      <aside class="takeaways" aria-label="Key takeaways">
        <h2>Key Takeaways</h2>
        <ul>{takeaways}</ul>
      </aside>
      <article class="article-content">
        {article_html}
        {monetization_block}
        {related}
      </article>
    </section>
  </main>
  {render_footer("../../")}
  <script src="../../assets/tracking.js" defer></script>
</body>
</html>
"""


def render_index_page(posts: Iterable[dict[str, object]], settings: Settings) -> str:
    posts_list = list(posts)
    featured = posts_list[:3]
    latest = posts_list[3:] or posts_list
    featured_cards = "\n".join(render_featured_card(post, large=index == 0) for index, post in enumerate(featured))
    latest_cards = "\n".join(render_post_card(post) for post in latest) or "<p>No posts yet.</p>"
    category_cards = render_category_cards(posts_list)
    analytics = render_analytics(settings)
    canonical = absolute_url(settings, "")
    og_image = absolute_url(settings, "assets/og-default.svg")
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(settings.site_name)}</title>
  <meta name="description" content="{html.escape(settings.site_tagline)}">
  <link rel="canonical" href="{html.escape(canonical, quote=True)}">
  <meta name="author" content="{html.escape(settings.author_name)}">
  <meta name="robots" content="index, follow, max-image-preview:large">
  <meta property="og:type" content="website">
  <meta property="og:site_name" content="{html.escape(settings.site_name)}">
  <meta property="og:title" content="{html.escape(settings.site_name)}">
  <meta property="og:description" content="{html.escape(settings.site_tagline)}">
  <meta property="og:url" content="{html.escape(canonical, quote=True)}">
  <meta property="og:image" content="{html.escape(og_image, quote=True)}">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="{html.escape(settings.site_name)}">
  <meta name="twitter:description" content="{html.escape(settings.site_tagline)}">
  <meta name="twitter:image" content="{html.escape(og_image, quote=True)}">
  {analytics}
  <link rel="stylesheet" href="assets/styles.css">
  <link rel="alternate" type="application/rss+xml" title="{html.escape(settings.site_name)} RSS" href="{html.escape(absolute_url(settings, "feed.xml"), quote=True)}">
</head>
<body>
  <header class="site-header">
    <a class="brand" href="index.html">{html.escape(settings.site_name)}</a>
    <nav class="site-nav" aria-label="Primary">
      <a href="#ai-tools">AI Tools</a>
      <a href="#coding">Coding</a>
      <a href="#automation">Automation</a>
      <a href="#reviews">Reviews</a>
    </nav>
  </header>

  <main>
    <section class="index-hero">
      <div>
        <p class="kicker">AI Tools / Coding / Automation / Software Reviews</p>
        <h1>{html.escape(settings.site_name)}</h1>
        <p>{html.escape(settings.site_tagline)}</p>
        <form class="search-box" role="search" onsubmit="return false;">
          <input id="postSearch" type="search" placeholder="Search AI tools, coding projects, reviews, automation..." aria-label="Search articles">
        </form>
      </div>
    </section>

    <section class="featured-section" aria-label="Featured articles">
      <div class="section-heading">
        <p class="kicker">Featured</p>
        <h2>Useful systems for learning faster, building smarter, and earning online</h2>
      </div>
      <div class="featured-grid">
        {featured_cards or latest_cards}
      </div>
    </section>

    <section class="category-section" aria-label="Categories">
      <div class="section-heading">
        <p class="kicker">Categories</p>
        <h2>Explore the stack</h2>
      </div>
      <div class="category-grid">
        {category_cards}
      </div>
    </section>

    <section class="content-band">
      <section class="post-grid" aria-label="Latest posts" id="latestPosts">
        {latest_cards}
      </section>
      <aside class="home-sidebar">
        <section class="newsletter-box">
          <p class="kicker">Newsletter</p>
          <h2>Get the weekly tool brief</h2>
          <p>One practical email with useful AI tools, project ideas, automation workflows, and software notes.</p>
          <form method="post" action="/subscribers">
            <input name="email" type="email" placeholder="you@example.com" aria-label="Email address" required>
            <input name="source" type="hidden" value="homepage_newsletter">
            <input name="consent" type="hidden" value="Requested weekly technology updates from the website newsletter form.">
            <button type="submit">Join Free</button>
          </form>
          <p class="fine-print">By joining, you agree to receive email updates. You can unsubscribe anytime.</p>
        </section>
        <section class="author-box">
          <p class="kicker">Author</p>
          <h2>{html.escape(settings.author_name)}</h2>
          <p>Independent technology research for students, creators, entrepreneurs, and builders who want practical leverage.</p>
        </section>
      </aside>
    </section>
  </main>
  {render_footer("")}
  <script>{SEARCH_SCRIPT}</script>
  <script src="assets/tracking.js" defer></script>
</body>
</html>
"""


def render_post_card(post: dict[str, object], prefix: str = "") -> str:
    title = html.escape(str(post.get("title", "Untitled")))
    excerpt = html.escape(str(post.get("excerpt", "")))
    category = html.escape(str(post.get("category", "Technology")))
    created_at = html.escape(str(post.get("created_at", "")))
    slug = html.escape(str(post.get("slug", "")))
    tags = " ".join(str(tag) for tag in post.get("tags", []) if tag)
    search_blob = html.escape(f"{title} {excerpt} {category} {tags}".lower(), quote=True)
    return f"""<a class="post-card" data-search="{search_blob}" href="{prefix}posts/{slug}/index.html">
  <span>{category} / {created_at}</span>
  <h2>{title}</h2>
  <p>{excerpt}</p>
</a>"""


def render_featured_card(post: dict[str, object], large: bool = False) -> str:
    base = render_post_card(post)
    extra = " post-card--large" if large else ""
    return base.replace('class="post-card"', f'class="post-card featured-card{extra}"', 1)


def render_category_cards(posts: list[dict[str, object]]) -> str:
    preferred = ["AI Tools", "Coding Projects", "Software Reviews", "Automation", "Productivity Apps", "Emerging Tech"]
    counts: dict[str, int] = {category: 0 for category in preferred}
    for post in posts:
        category = str(post.get("category") or "Technology")
        counts[category] = counts.get(category, 0) + 1
    cards = []
    for category in preferred:
        anchor = category.lower().replace(" ", "-")
        cards.append(
            f"""<a class="category-card" id="{anchor}" href="#latestPosts">
  <span>{counts.get(category, 0)} articles</span>
  <strong>{html.escape(category)}</strong>
</a>"""
        )
    return "\n".join(cards)


def render_related_posts(post: BlogPost, all_posts: list[dict[str, object]]) -> str:
    related = [
        item
        for item in all_posts
        if str(item.get("slug")) != post.slug
        and (
            str(item.get("category")) == post.category
            or bool(set(post.tags).intersection(set(item.get("tags", []))))
        )
    ][:3]
    if not related:
        related = [item for item in all_posts if str(item.get("slug")) != post.slug][:3]
    if not related:
        return ""
    cards = "\n".join(render_post_card(item, prefix="../../") for item in related)
    return f"""<section class="related-posts" aria-label="Related posts">
  <p class="kicker">Related</p>
  <h2>Read next</h2>
  <div class="related-grid">{cards}</div>
</section>"""


def render_article_schema(post: BlogPost, settings: Settings) -> str:
    payload = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": post.title,
        "description": post.seo_description,
        "datePublished": post.created_at,
        "dateModified": post.created_at,
        "author": {"@type": "Person", "name": settings.author_name},
        "publisher": {"@type": "Organization", "name": settings.site_name},
        "articleSection": post.category,
        "keywords": post.tags,
    }
    return (
        '<script type="application/ld+json">'
        f"{json.dumps(payload, ensure_ascii=False)}"
        "</script>"
    )


def render_analytics(settings: Settings) -> str:
    chunks: list[str] = []
    if settings.google_site_verification:
        verification = html.escape(settings.google_site_verification, quote=True)
        chunks.append(f'<meta name="google-site-verification" content="{verification}">')
    if settings.analytics_id:
        analytics_id = html.escape(settings.analytics_id, quote=True)
        chunks.append(
            f"""<script async src="https://www.googletagmanager.com/gtag/js?id={analytics_id}"></script>
  <script>
    window.dataLayer = window.dataLayer || [];
    function gtag(){{dataLayer.push(arguments);}}
    gtag('js', new Date());
    gtag('config', '{analytics_id}');
  </script>"""
        )
    if settings.adsense_client_id:
        client_id = html.escape(settings.adsense_client_id, quote=True)
        chunks.append(
            f'<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={client_id}" crossorigin="anonymous"></script>'
        )
    return "\n  ".join(chunks)


def render_footer(prefix: str) -> str:
    return f"""<footer class="site-footer">
  <a href="{prefix}privacy.html">Privacy Policy</a>
  <a href="{prefix}terms.html">Terms</a>
  <a href="{prefix}affiliate-disclosure.html">Affiliate Disclosure</a>
  <a href="{prefix}cookie-policy.html">Cookie Policy</a>
</footer>"""


def write_ads_txt(settings: Settings) -> None:
    if not settings.adsense_publisher_id:
        return
    publisher_id = settings.adsense_publisher_id.strip()
    if not publisher_id:
        return
    (settings.public_dir / "ads.txt").write_text(
        f"google.com, {publisher_id}, DIRECT, f08c47fec0942fa0\n",
        encoding="utf-8",
    )


def write_support_pages(settings: Settings) -> None:
    pages = {
        "privacy.html": (
            "Privacy Policy",
            [
                "This site collects information you choose to provide, such as newsletter email addresses.",
                "Analytics, advertising, and affiliate tools may use cookies or similar technologies after they are configured by the site owner.",
                "Subscriber data is stored for email updates and should be exported only to compliant email marketing tools with unsubscribe support.",
                "Contact the site owner to request access, correction, or deletion of personal data.",
            ],
        ),
        "terms.html": (
            "Terms of Service",
            [
                "Content is provided for educational and informational purposes only.",
                "Software, pricing, product, and availability details can change; readers should verify important details with the vendor.",
                "No article should be interpreted as financial, legal, security, or professional advice.",
                "The site owner is responsible for reviewing generated content before relying on it commercially.",
            ],
        ),
        "affiliate-disclosure.html": (
            "Affiliate Disclosure",
            [
                "Some pages may contain affiliate links. If a reader buys through those links, this site may earn compensation at no extra cost to the reader.",
                "Recommendations must remain editorially independent, clearly labeled, and based on useful fit rather than commission alone.",
                "The system must not claim personal testing, ownership, or results unless the site owner has supplied that evidence.",
            ],
        ),
        "cookie-policy.html": (
            "Cookie Policy",
            [
                "This site may use cookies for analytics, ads, affiliate tracking, and newsletter functionality.",
                "AdSense, Analytics, affiliate networks, and email tools can add their own cookies after configuration.",
                "The site owner should add a consent banner if required by the jurisdictions where the site operates.",
            ],
        ),
        "thanks.html": (
            "You're subscribed",
            [
                "Thanks for joining the weekly technology brief.",
                "You can return to the latest articles from the homepage.",
            ],
        ),
    }
    settings.public_dir.mkdir(parents=True, exist_ok=True)
    for filename, (title, paragraphs) in pages.items():
        body = "\n".join(f"<p>{html.escape(paragraph)}</p>" for paragraph in paragraphs)
        (settings.public_dir / filename).write_text(
            f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(title)} - {html.escape(settings.site_name)}</title>
  {render_analytics(settings)}
  <link rel="stylesheet" href="assets/styles.css">
</head>
<body>
  <header class="site-header">
    <a class="brand" href="index.html">{html.escape(settings.site_name)}</a>
    <nav class="site-nav" aria-label="Primary">
      <a href="index.html#ai-tools">AI Tools</a>
      <a href="index.html#coding">Coding</a>
      <a href="index.html#automation">Automation</a>
      <a href="index.html#reviews">Reviews</a>
    </nav>
  </header>
  <main class="legal-page">
    <p class="kicker">Compliance</p>
    <h1>{html.escape(title)}</h1>
    {body}
  </main>
  {render_footer("")}
</body>
</html>
""",
            encoding="utf-8",
        )


def write_discovery_files(settings: Settings, posts: list[dict[str, object]]) -> None:
    settings.public_dir.mkdir(parents=True, exist_ok=True)
    urls = [
        ("", today_iso(), "daily", "1.0"),
        ("privacy.html", today_iso(), "monthly", "0.3"),
        ("terms.html", today_iso(), "monthly", "0.3"),
        ("affiliate-disclosure.html", today_iso(), "monthly", "0.3"),
        ("cookie-policy.html", today_iso(), "monthly", "0.3"),
    ]
    for post in posts:
        slug = str(post.get("slug") or "").strip()
        if slug:
            urls.append(
                (
                    f"posts/{slug}/",
                    str(post.get("updated_at") or post.get("created_at") or today_iso()),
                    "weekly",
                    "0.8",
                )
            )

    sitemap_items = "\n".join(
        f"""  <url>
    <loc>{xml_escape(absolute_url(settings, path))}</loc>
    <lastmod>{xml_escape(lastmod)}</lastmod>
    <changefreq>{changefreq}</changefreq>
    <priority>{priority}</priority>
  </url>"""
        for path, lastmod, changefreq, priority in urls
    )
    (settings.public_dir / "sitemap.xml").write_text(
        f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
{sitemap_items}
</urlset>
""",
        encoding="utf-8",
    )

    (settings.public_dir / "robots.txt").write_text(
        "\n".join(
            [
                "User-agent: *",
                "Allow: /",
                "",
                f"Sitemap: {absolute_url(settings, 'sitemap.xml')}",
                "",
            ]
        ),
        encoding="utf-8",
    )

    rss_items = "\n".join(render_rss_item(settings, post) for post in posts[:20])
    (settings.public_dir / "feed.xml").write_text(
        f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>{xml_escape(settings.site_name)}</title>
    <link>{xml_escape(absolute_url(settings, ""))}</link>
    <description>{xml_escape(settings.site_tagline)}</description>
    <language>en-us</language>
    <lastBuildDate>{format_datetime(datetime.now().astimezone())}</lastBuildDate>
{rss_items}
  </channel>
</rss>
""",
        encoding="utf-8",
    )


def render_rss_item(settings: Settings, post: dict[str, object]) -> str:
    slug = str(post.get("slug") or "")
    title = str(post.get("title") or "Untitled")
    description = str(post.get("excerpt") or post.get("seo_description") or "")
    created = parse_date(str(post.get("created_at") or today_iso()))
    return f"""    <item>
      <title>{xml_escape(title)}</title>
      <link>{xml_escape(absolute_url(settings, f"posts/{slug}/"))}</link>
      <guid>{xml_escape(absolute_url(settings, f"posts/{slug}/"))}</guid>
      <pubDate>{format_datetime(created.astimezone())}</pubDate>
      <description>{xml_escape(description)}</description>
    </item>"""


def write_og_images(settings: Settings, posts: list[dict[str, object]]) -> None:
    assets_dir = settings.public_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    (assets_dir / "og-default.svg").write_text(
        render_og_svg(settings.site_name, settings.site_tagline, settings),
        encoding="utf-8",
    )
    for post in posts:
        slug = str(post.get("slug") or "").strip()
        if not slug:
            continue
        title = str(post.get("title") or settings.site_name)
        subtitle = str(post.get("excerpt") or post.get("seo_description") or settings.site_tagline)
        (assets_dir / f"og-{slug}.svg").write_text(
            render_og_svg(title, subtitle, settings),
            encoding="utf-8",
        )


def render_og_svg(title: str, subtitle: str, settings: Settings) -> str:
    safe_title = xml_escape(truncate(title, 76))
    safe_subtitle = xml_escape(truncate(subtitle, 128))
    safe_site = xml_escape(settings.site_name)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" viewBox="0 0 1200 630">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#f7f8fb"/>
      <stop offset="0.55" stop-color="#eef6f7"/>
      <stop offset="1" stop-color="#ffffff"/>
    </linearGradient>
  </defs>
  <rect width="1200" height="630" fill="url(#bg)"/>
  <rect x="64" y="64" width="1072" height="502" rx="24" fill="#ffffff" stroke="#dce3ec"/>
  <text x="104" y="142" fill="#ad681a" font-family="Inter, Arial, sans-serif" font-size="28" font-weight="700">{safe_site}</text>
  <text x="104" y="258" fill="#101419" font-family="Inter, Arial, sans-serif" font-size="58" font-weight="800">{safe_title}</text>
  <text x="104" y="340" fill="#5d6472" font-family="Inter, Arial, sans-serif" font-size="30">{safe_subtitle}</text>
  <rect x="104" y="458" width="320" height="8" rx="4" fill="#2457f5"/>
  <rect x="444" y="458" width="160" height="8" rx="4" fill="#0f8b8d"/>
  <rect x="624" y="458" width="100" height="8" rx="4" fill="#6d5dfc"/>
</svg>
"""


def absolute_url(settings: Settings, path: str) -> str:
    base = settings.site_url.rstrip("/") + "/"
    return urljoin(base, path.lstrip("/"))


def today_iso() -> str:
    return datetime.now().date().isoformat()


def parse_date(value: str) -> datetime:
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return datetime.now()


def truncate(value: str, limit: int) -> str:
    normalized = " ".join(value.split())
    if len(normalized) <= limit:
        return normalized
    return normalized[: limit - 1].rstrip() + "..."


def xml_escape(value: str) -> str:
    return html.escape(value, quote=True)


def render_monetization_block(post: BlogPost) -> str:
    if not post.offer_url and not post.cta_description:
        return ""

    offer_name = post.offer_name or "Next Step"
    cta_label = post.cta_label or "Continue"
    cta_description = post.cta_description or "Use this as the next practical step after reading."
    tracked_url = tracked_offer_url(post)
    link = ""
    if tracked_url:
        link = (
            f'<a class="revenue-cta__button" href="{html.escape(tracked_url, quote=True)}" '
            f'data-conversion="{html.escape(post.conversion_event or "lead", quote=True)}" '
            f'data-track-click="affiliate" '
            f'data-post-slug="{html.escape(post.slug, quote=True)}" '
            f'data-offer-name="{html.escape(offer_name, quote=True)}" '
            f'data-revenue-score="{post.revenue_score}" '
            'rel="sponsored noopener noreferrer">'
            f"{html.escape(cta_label)}</a>"
        )
    disclosure = ""
    if post.affiliate_disclosure:
        disclosure = f'<p class="revenue-cta__disclosure">{html.escape(post.affiliate_disclosure)}</p>'

    return f"""<section class="revenue-cta" aria-label="Recommended next step">
  <p class="revenue-cta__eyebrow">{html.escape(post.funnel_stage or "Next step")}</p>
  <h2>{html.escape(offer_name)}</h2>
  <p>{html.escape(cta_description)}</p>
  {link}
  {disclosure}
</section>"""


def render_markdown(markdown_text: str) -> str:
    blocks: list[str] = []
    list_mode: str | None = None

    def close_list() -> None:
        nonlocal list_mode
        if list_mode:
            blocks.append(f"</{list_mode}>")
            list_mode = None

    for raw_line in markdown_text.splitlines():
        line = raw_line.rstrip()
        stripped = line.strip()
        if not stripped:
            close_list()
            continue
        if stripped == "---":
            close_list()
            blocks.append("<hr>")
            continue
        if stripped.startswith("# "):
            close_list()
            blocks.append(f"<h1>{format_inline(stripped[2:])}</h1>")
            continue
        if stripped.startswith("## "):
            close_list()
            blocks.append(f"<h2>{format_inline(stripped[3:])}</h2>")
            continue
        if stripped.startswith("### "):
            close_list()
            blocks.append(f"<h3>{format_inline(stripped[4:])}</h3>")
            continue
        if stripped.startswith("> "):
            close_list()
            blocks.append(f"<blockquote>{format_inline(stripped[2:])}</blockquote>")
            continue
        unordered = re.match(r"^[-*]\s+(.+)$", stripped)
        if unordered:
            if list_mode != "ul":
                close_list()
                blocks.append("<ul>")
                list_mode = "ul"
            blocks.append(f"<li>{format_inline(unordered.group(1))}</li>")
            continue
        ordered = re.match(r"^\d+\.\s+(.+)$", stripped)
        if ordered:
            if list_mode != "ol":
                close_list()
                blocks.append("<ol>")
                list_mode = "ol"
            blocks.append(f"<li>{format_inline(ordered.group(1))}</li>")
            continue

        close_list()
        blocks.append(f"<p>{format_inline(stripped)}</p>")

    close_list()
    return "\n".join(blocks)


def format_inline(text: str) -> str:
    escaped = html.escape(text)
    escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
    escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", escaped)
    escaped = re.sub(
        r"\[([^\]]+)\]\((https?://[^)]+)\)",
        lambda match: (
            f'<a href="{html.escape(match.group(2), quote=True)}" '
            f'rel="noopener noreferrer">{match.group(1)}</a>'
        ),
        escaped,
    )
    return escaped


SEARCH_SCRIPT = """
const searchInput = document.getElementById('postSearch');
if (searchInput) {
  searchInput.addEventListener('input', () => {
    const query = searchInput.value.trim().toLowerCase();
    document.querySelectorAll('[data-search]').forEach((card) => {
      const haystack = card.getAttribute('data-search') || '';
      card.style.display = !query || haystack.includes(query) ? '' : 'none';
    });
  });
}
"""


TRACKING_SCRIPT = """
document.addEventListener('click', (event) => {
  const link = event.target.closest('a[data-track-click]');
  if (!link) return;

  const payload = {
    event_type: link.dataset.trackClick || 'click',
    post_slug: link.dataset.postSlug || document.location.pathname,
    offer_name: link.dataset.offerName || link.textContent.trim(),
    destination_url: link.href,
    conversion_event: link.dataset.conversion || 'click',
    revenue_score: Number(link.dataset.revenueScore || 0),
    page_url: document.location.href,
    referrer: document.referrer || ''
  };

  if (typeof window.gtag === 'function') {
    window.gtag('event', payload.conversion_event, {
      event_category: payload.event_type,
      event_label: payload.offer_name,
      outbound: true,
      destination_url: payload.destination_url
    });
  }

  try {
    const body = JSON.stringify(payload);
    if (navigator.sendBeacon) {
      navigator.sendBeacon('/track/click', new Blob([body], { type: 'application/json' }));
    } else {
      fetch('/track/click', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body,
        keepalive: true
      }).catch(() => {});
    }
  } catch (error) {
    // Tracking should never block the reader.
  }
});
"""


STYLES = """
:root {
  color-scheme: light;
  --bg: #f7f8fb;
  --ink: #101419;
  --muted: #5d6472;
  --surface: #ffffff;
  --line: #dce3ec;
  --teal: #0f8b8d;
  --teal-dark: #0b5960;
  --blue: #2457f5;
  --violet: #6d5dfc;
  --gold: #ad681a;
  --soft: #eef6f7;
}

* {
  box-sizing: border-box;
}

body {
  margin: 0;
  background: var(--bg);
  color: var(--ink);
  font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  line-height: 1.65;
}

a {
  color: inherit;
}

.site-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 24px;
  padding: 18px clamp(18px, 4vw, 56px);
  border-bottom: 1px solid var(--line);
  background: rgba(255, 255, 255, 0.92);
  backdrop-filter: blur(14px);
  position: sticky;
  top: 0;
  z-index: 2;
}

.brand {
  color: var(--ink);
  font-size: 1.18rem;
  font-weight: 700;
  text-decoration: none;
}

.site-nav {
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
}

.site-nav a {
  color: var(--muted);
  font-size: 0.9rem;
  font-weight: 700;
  text-decoration: none;
}

.index-hero,
.article-hero {
  border-bottom: 1px solid var(--line);
  background:
    linear-gradient(115deg, rgba(36, 87, 245, 0.1), rgba(15, 139, 141, 0.1), rgba(109, 93, 252, 0.08)),
    var(--surface);
}

.index-hero > div,
.article-hero__inner {
  width: min(1120px, calc(100% - 36px));
  margin: 0 auto;
  padding: clamp(44px, 8vw, 92px) 0;
}

.index-hero h1,
.article-hero h1 {
  margin: 0;
  max-width: 920px;
  font-size: clamp(2.3rem, 7vw, 5.2rem);
  line-height: 0.98;
  letter-spacing: 0;
}

.index-hero p:not(.kicker),
.subtitle {
  max-width: 760px;
  color: var(--muted);
  font-size: clamp(1.05rem, 2vw, 1.28rem);
  margin: 22px 0 0;
}

.kicker {
  margin: 0 0 16px;
  color: var(--gold);
  font-size: 0.78rem;
  font-weight: 800;
  letter-spacing: 0;
  text-transform: uppercase;
}

.search-box {
  max-width: 760px;
  margin-top: 28px;
}

.search-box input,
.newsletter-box input {
  width: 100%;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: #fff;
  color: var(--ink);
  font: inherit;
  padding: 13px 14px;
}

.featured-section,
.category-section,
.content-band {
  width: min(1120px, calc(100% - 36px));
  margin: 42px auto 0;
}

.section-heading {
  display: flex;
  align-items: end;
  justify-content: space-between;
  gap: 24px;
  margin-bottom: 18px;
}

.section-heading h2 {
  max-width: 760px;
  margin: 0;
  font-size: clamp(1.45rem, 3vw, 2.2rem);
  line-height: 1.12;
}

.featured-grid {
  display: grid;
  grid-template-columns: 1.35fr 1fr;
  gap: 18px;
}

.featured-grid .post-card--large {
  grid-row: span 2;
  min-height: 420px;
}

.category-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
  gap: 12px;
}

.category-card {
  display: grid;
  gap: 8px;
  min-height: 112px;
  padding: 18px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: var(--surface);
  text-decoration: none;
}

.category-card span {
  color: var(--muted);
  font-size: 0.78rem;
  font-weight: 800;
  text-transform: uppercase;
}

.category-card strong {
  font-size: 1.08rem;
}

.content-band {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 320px;
  gap: 24px;
  align-items: start;
  margin-bottom: 84px;
}

.post-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
  gap: 18px;
}

.post-card {
  display: block;
  min-height: 260px;
  padding: 26px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: var(--surface);
  text-decoration: none;
  transition: border-color 160ms ease, transform 160ms ease;
}

.post-card:hover {
  border-color: rgba(15, 118, 110, 0.45);
  transform: translateY(-2px);
}

.post-card span {
  color: var(--gold);
  font-size: 0.76rem;
  font-weight: 800;
  text-transform: uppercase;
}

.post-card h2 {
  margin: 16px 0 12px;
  font-size: 1.7rem;
  line-height: 1.15;
  letter-spacing: 0;
}

.post-card p {
  margin: 0;
  color: var(--muted);
}

.home-sidebar {
  display: grid;
  gap: 18px;
  position: sticky;
  top: 88px;
}

.newsletter-box,
.author-box {
  border: 1px solid var(--line);
  border-radius: 8px;
  background: var(--surface);
  padding: 22px;
}

.newsletter-box h2,
.author-box h2 {
  margin: 0;
  font-size: 1.35rem;
}

.newsletter-box p,
.author-box p {
  color: var(--muted);
}

.newsletter-box .fine-print {
  margin: 2px 0 0;
  font-size: 0.82rem;
}

.newsletter-box form {
  display: grid;
  gap: 10px;
}

.newsletter-box button {
  border: 0;
  border-radius: 8px;
  background: var(--blue);
  color: #fff;
  cursor: pointer;
  font: inherit;
  font-weight: 800;
  padding: 11px 14px;
}

.tag-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 24px;
}

.tag-row span {
  border: 1px solid rgba(15, 118, 110, 0.25);
  border-radius: 999px;
  color: var(--teal-dark);
  background: rgba(255, 255, 255, 0.72);
  padding: 6px 10px;
  font-size: 0.82rem;
  font-weight: 700;
}

.article-shell {
  width: min(1120px, calc(100% - 36px));
  margin: 48px auto 88px;
  display: grid;
  grid-template-columns: 280px minmax(0, 760px);
  gap: clamp(28px, 5vw, 72px);
  align-items: start;
}

.takeaways {
  position: sticky;
  top: 88px;
  padding: 22px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: var(--soft);
}

.takeaways h2 {
  margin: 0 0 14px;
  font-size: 0.9rem;
  text-transform: uppercase;
  letter-spacing: 0;
}

.takeaways ul {
  margin: 0;
  padding-left: 18px;
}

.takeaways li {
  margin: 10px 0;
  color: var(--muted);
}

.article-content {
  min-width: 0;
  font-size: 1.05rem;
}

.article-content h1 {
  display: none;
}

.article-content h2 {
  margin: 42px 0 12px;
  font-size: clamp(1.65rem, 4vw, 2.35rem);
  line-height: 1.15;
  letter-spacing: 0;
}

.article-content h3 {
  margin: 30px 0 8px;
  font-size: 1.13rem;
  line-height: 1.25;
  letter-spacing: 0;
}

.article-content p {
  margin: 16px 0;
}

.article-content ul,
.article-content ol {
  padding-left: 24px;
}

.article-content li {
  margin: 8px 0;
}

.article-content blockquote {
  margin: 28px 0;
  padding: 18px 22px;
  border-left: 4px solid var(--teal);
  background: var(--soft);
  color: var(--teal-dark);
}

.article-content hr {
  margin: 40px 0 24px;
  border: 0;
  border-top: 1px solid var(--line);
}

.article-content strong {
  color: var(--teal-dark);
}

.revenue-cta {
  margin: 46px 0 0;
  padding: 24px;
  border: 1px solid rgba(15, 118, 110, 0.24);
  border-radius: 8px;
  background: #f4faf8;
}

.revenue-cta h2 {
  margin-top: 0;
}

.revenue-cta__eyebrow {
  margin: 0 0 8px;
  color: var(--gold);
  font-size: 0.76rem;
  font-weight: 800;
  text-transform: uppercase;
}

.revenue-cta__button {
  display: inline-block;
  margin-top: 8px;
  border-radius: 7px;
  background: var(--teal);
  color: #fff;
  font-weight: 800;
  padding: 10px 14px;
  text-decoration: none;
}

.revenue-cta__disclosure {
  color: var(--muted);
  font-size: 0.88rem;
}

.related-posts {
  margin-top: 48px;
  padding-top: 28px;
  border-top: 1px solid var(--line);
}

.related-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 14px;
}

.related-grid .post-card {
  min-height: 220px;
}

.legal-page {
  width: min(820px, calc(100% - 36px));
  margin: 56px auto 88px;
  padding: 0;
}

.legal-page h1 {
  margin: 0 0 24px;
  font-size: clamp(2rem, 5vw, 3.2rem);
  line-height: 1.05;
}

.legal-page p {
  color: var(--muted);
  font-size: 1.05rem;
}

.site-footer {
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
  width: min(1120px, calc(100% - 36px));
  margin: 0 auto;
  padding: 28px 0 42px;
  border-top: 1px solid var(--line);
}

.site-footer a {
  color: var(--muted);
  font-size: 0.9rem;
  font-weight: 800;
  text-decoration: none;
}

@media (max-width: 820px) {
  .site-header {
    align-items: flex-start;
    flex-direction: column;
    gap: 6px;
  }

  .site-header span {
    text-align: left;
  }

  .site-nav {
    gap: 10px;
  }

  .featured-grid,
  .content-band {
    grid-template-columns: 1fr;
  }

  .home-sidebar {
    position: static;
  }

  .article-shell {
    grid-template-columns: 1fr;
  }

  .takeaways {
    position: static;
  }
}
"""
