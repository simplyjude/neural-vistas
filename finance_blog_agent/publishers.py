from __future__ import annotations

from typing import Any

from .agent import BlogPost
from .config import Settings
from .site import render_markdown, render_monetization_block


def publish_to_wordpress(
    post: BlogPost,
    settings: Settings,
    status: str = "draft",
) -> dict[str, Any]:
    if not settings.wordpress_site_url:
        raise RuntimeError("WORDPRESS_SITE_URL is missing.")
    if not settings.wordpress_username:
        raise RuntimeError("WORDPRESS_USERNAME is missing.")
    if not settings.wordpress_app_password:
        raise RuntimeError("WORDPRESS_APP_PASSWORD is missing.")

    try:
        import requests
    except ImportError as exc:
        raise RuntimeError(
            "The requests package is not installed. Run: pip install -r requirements.txt"
        ) from exc

    endpoint = settings.wordpress_site_url.rstrip("/") + "/wp-json/wp/v2/posts"
    content = render_markdown(post.markdown) + render_monetization_block(post)
    payload: dict[str, Any] = {
        "title": post.title,
        "slug": post.slug,
        "excerpt": post.excerpt,
        "content": content,
        "status": status,
    }
    if settings.wordpress_category_id:
        payload["categories"] = [int(settings.wordpress_category_id)]

    response = requests.post(
        endpoint,
        json=payload,
        auth=(settings.wordpress_username, settings.wordpress_app_password),
        timeout=45,
    )
    response.raise_for_status()
    return response.json()
