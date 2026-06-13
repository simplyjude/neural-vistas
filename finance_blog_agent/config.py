from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    root: Path
    output_dir: Path
    public_dir: Path
    prompt_path: Path
    site_name: str
    site_tagline: str
    site_url: str
    author_name: str
    openai_api_key: str | None
    openai_model: str
    reasoning_effort: str
    wordpress_site_url: str | None
    wordpress_username: str | None
    wordpress_app_password: str | None
    wordpress_category_id: str | None
    app_host: str
    app_port: int
    scheduler_interval_seconds: int
    analytics_id: str | None
    google_site_verification: str | None
    adsense_client_id: str | None
    adsense_publisher_id: str | None
    auto_pipeline_enabled: bool
    auto_topics_per_day: int
    auto_min_score: float
    auto_post_times: str
    auto_publish_target: str
    auto_wordpress_status: str
    auto_demo_mode: bool
    article_update_days: int


def load_settings() -> Settings:
    load_env_file(ROOT / ".env")
    return Settings(
        root=ROOT,
        output_dir=ROOT / os.getenv("OUTPUT_DIR", "output"),
        public_dir=ROOT / os.getenv("PUBLIC_DIR", "public"),
        prompt_path=ROOT / os.getenv("PROMPT_PATH", "prompts/finance_blog_system.md"),
        site_name=os.getenv("SITE_NAME", "Future Stack Journal"),
        site_tagline=os.getenv(
            "SITE_TAGLINE",
            "Practical AI tools, coding projects, automation, and software reviews for builders.",
        ),
        site_url=os.getenv("SITE_URL", "https://example.com").rstrip("/"),
        author_name=os.getenv("AUTHOR_NAME", "Future Stack Editorial"),
        openai_api_key=os.getenv("OPENAI_API_KEY"),
        openai_model=os.getenv("OPENAI_MODEL", "gpt-5.4-mini"),
        reasoning_effort=os.getenv("OPENAI_REASONING_EFFORT", "low"),
        wordpress_site_url=os.getenv("WORDPRESS_SITE_URL"),
        wordpress_username=os.getenv("WORDPRESS_USERNAME"),
        wordpress_app_password=os.getenv("WORDPRESS_APP_PASSWORD"),
        wordpress_category_id=os.getenv("WORDPRESS_CATEGORY_ID"),
        app_host=os.getenv("APP_HOST", "127.0.0.1"),
        app_port=int(os.getenv("APP_PORT", "8787")),
        scheduler_interval_seconds=int(os.getenv("SCHEDULER_INTERVAL_SECONDS", "30")),
        analytics_id=os.getenv("ANALYTICS_ID"),
        google_site_verification=os.getenv("GOOGLE_SITE_VERIFICATION"),
        adsense_client_id=os.getenv("ADSENSE_CLIENT_ID"),
        adsense_publisher_id=os.getenv("ADSENSE_PUBLISHER_ID"),
        auto_pipeline_enabled=getenv_bool("AUTO_PIPELINE_ENABLED", True),
        auto_topics_per_day=int(os.getenv("AUTO_TOPICS_PER_DAY", "3")),
        auto_min_score=float(os.getenv("AUTO_MIN_SCORE", "7")),
        auto_post_times=os.getenv("AUTO_POST_TIMES", "09:00, 13:00, 17:00"),
        auto_publish_target=os.getenv("AUTO_PUBLISH_TARGET", "local"),
        auto_wordpress_status=os.getenv("AUTO_WORDPRESS_STATUS", "draft"),
        auto_demo_mode=getenv_bool("AUTO_DEMO_MODE", False),
        article_update_days=int(os.getenv("ARTICLE_UPDATE_DAYS", "45")),
    )


def load_env_file(path: Path) -> None:
    if not path.exists():
        return

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def getenv_bool(key: str, default: bool) -> bool:
    raw = os.getenv(key)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}
