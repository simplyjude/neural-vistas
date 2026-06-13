from __future__ import annotations

import json
import threading
import time
import traceback
from datetime import datetime

from .agent import BlogPostRequest, demo_post, generate_post
from .affiliate import apply_affiliate_opportunity
from .compliance import run_compliance_checks
from .config import Settings, load_settings
from .monetization import apply_monetization, context_from_scheduled_post
from .pipeline import run_daily_pipeline
from .publishers import publish_to_wordpress
from .site import write_static_site
from .store import StateStore


class BackgroundScheduler:
    def __init__(self, store: StateStore, settings: Settings):
        self.store = store
        self.settings = settings
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self.run, name="finance-blog-scheduler", daemon=True)

    def start(self) -> None:
        self.thread.start()
        self.store.log("info", "Background scheduler started")

    def stop(self) -> None:
        self.stop_event.set()
        self.thread.join(timeout=10)
        self.store.log("info", "Background scheduler stopped")

    def run(self) -> None:
        while not self.stop_event.is_set():
            try:
                run_daily_pipeline(self.store, load_settings())
                self.process_due_posts()
            except Exception as exc:
                self.store.log("error", f"Scheduler loop error: {exc}")
            self.stop_event.wait(self.settings.scheduler_interval_seconds)

    def process_due_posts(self) -> None:
        due_posts = self.store.due_posts(datetime.now())
        for scheduled_post in due_posts:
            if self.stop_event.is_set():
                return
            self.process_post(scheduled_post)

    def process_post(self, scheduled_post: dict[str, object]) -> None:
        post_id = int(scheduled_post["id"])
        if not self.store.mark_running(post_id):
            return

        settings = load_settings()
        try:
            post = self.generate_blog_post(settings, scheduled_post)
            monetization_context = context_from_scheduled_post(scheduled_post)
            monetization_context = apply_affiliate_opportunity(
                monetization_context,
                f"{post.title}\n{post.subtitle}\n{post.markdown}",
                settings.root,
            )
            post = apply_monetization(post, monetization_context)
            report = run_compliance_checks(post, settings)
            if not report.passed:
                raise RuntimeError("Compliance gate failed: " + "; ".join(report.issues))
            if report.warnings:
                self.store.log("warning", f"Post {post_id} compliance warnings: {'; '.join(report.warnings)}")

            result: dict[str, str] = {}
            publish_target = str(scheduled_post["publish_target"])
            if publish_target in {"local", "wordpress"}:
                result = write_static_site(post, settings)

            wordpress_url = None
            if publish_target == "wordpress":
                wp_result = publish_to_wordpress(
                    post,
                    settings,
                    status=str(scheduled_post["wp_status"]),
                )
                wordpress_url = str(wp_result.get("link", ""))

            self.store.complete_post(
                post_id=post_id,
                title=post.title,
                article_html=result.get("article_html"),
                markdown_path=result.get("markdown"),
                wordpress_url=wordpress_url,
                revenue_score=post.revenue_score,
            )
            self.store.log(
                "info",
                f"Completed scheduled post {post_id}: {post.title} "
                f"(revenue score {post.revenue_score}/100)",
            )
            created_growth = self.store.refresh_growth_opportunities()
            if created_growth:
                self.store.log("info", f"Created {created_growth} growth opportunities.")
            created_updates = self.store.refresh_article_update_queue(settings.article_update_days)
            if created_updates:
                self.store.log("info", f"Created {created_updates} article update opportunities.")
        except Exception as exc:
            self.store.fail_post(post_id, f"{exc}\n{traceback.format_exc(limit=4)}")
            self.store.log("error", f"Failed scheduled post {post_id}: {exc}")

    def generate_blog_post(self, settings: Settings, scheduled_post: dict[str, object]):
        keywords = json.loads(str(scheduled_post.get("keywords_json") or "[]"))
        request = BlogPostRequest(
            topic=str(scheduled_post["topic"]),
            audience=str(scheduled_post["audience"]),
            angle=(
                f"{scheduled_post['angle']} Campaign instruction: "
                f"{scheduled_post['instruction']} This is post "
                f"{scheduled_post['sequence']} of {scheduled_post['total_posts']}; "
                "use a distinct article angle and avoid repeating earlier posts."
            ),
            keywords=keywords,
            monetization_goal=str(scheduled_post.get("monetization_goal") or "email_list"),
            funnel_stage=str(scheduled_post.get("funnel_stage") or "awareness"),
            offer_name=str(scheduled_post.get("offer_name") or ""),
            offer_url=str(scheduled_post.get("offer_url") or ""),
            cta_label=str(scheduled_post.get("cta_label") or ""),
            cta_description=str(scheduled_post.get("cta_description") or ""),
            conversion_event=str(scheduled_post.get("conversion_event") or "lead"),
        )
        if int(scheduled_post["demo_mode"]) == 1:
            return demo_post(request.topic)
        return generate_post(settings, request)
