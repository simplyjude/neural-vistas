from __future__ import annotations

import json
import sqlite3
import threading
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

from .research import KeywordCandidate


TIME_FORMAT = "%H:%M"


@dataclass(frozen=True)
class CampaignInput:
    name: str
    instruction: str
    topic: str
    audience: str
    angle: str
    keywords: list[str]
    total_posts: int
    start_date: date
    post_times: list[time]
    publish_target: str
    wp_status: str
    demo_mode: bool
    monetization_goal: str
    funnel_stage: str
    offer_name: str
    offer_url: str
    cta_label: str
    cta_description: str
    affiliate_disclosure: str
    conversion_event: str


class StateStore:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.lock = threading.Lock()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_db()

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path, timeout=30)
        connection.row_factory = sqlite3.Row
        return connection

    def init_db(self) -> None:
        with self.lock, self.connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS campaigns (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    name TEXT NOT NULL,
                    instruction TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    audience TEXT NOT NULL,
                    angle TEXT NOT NULL,
                    keywords_json TEXT NOT NULL,
                    total_posts INTEGER NOT NULL,
                    publish_target TEXT NOT NULL,
                    wp_status TEXT NOT NULL,
                    start_date TEXT NOT NULL,
                    post_times_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    demo_mode INTEGER NOT NULL,
                    monetization_goal TEXT NOT NULL DEFAULT 'email_list',
                    funnel_stage TEXT NOT NULL DEFAULT 'awareness',
                    offer_name TEXT NOT NULL DEFAULT '',
                    offer_url TEXT NOT NULL DEFAULT '',
                    cta_label TEXT NOT NULL DEFAULT '',
                    cta_description TEXT NOT NULL DEFAULT '',
                    affiliate_disclosure TEXT NOT NULL DEFAULT '',
                    conversion_event TEXT NOT NULL DEFAULT 'lead'
                );

                CREATE TABLE IF NOT EXISTS scheduled_posts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    campaign_id INTEGER NOT NULL,
                    sequence INTEGER NOT NULL,
                    scheduled_for TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    status TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    started_at TEXT,
                    finished_at TEXT,
                    title TEXT,
                    post_slug TEXT NOT NULL DEFAULT '',
                    article_html TEXT,
                    markdown_path TEXT,
                    wordpress_url TEXT,
                    revenue_score INTEGER NOT NULL DEFAULT 0,
                    error TEXT,
                    FOREIGN KEY(campaign_id) REFERENCES campaigns(id)
                );

                CREATE INDEX IF NOT EXISTS idx_scheduled_due
                    ON scheduled_posts(status, scheduled_for);

                CREATE TABLE IF NOT EXISTS app_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    level TEXT NOT NULL,
                    message TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS keyword_research (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    keyword TEXT NOT NULL UNIQUE,
                    cluster TEXT NOT NULL,
                    intent TEXT NOT NULL,
                    search_intent_score INTEGER NOT NULL,
                    commercial_score INTEGER NOT NULL,
                    competition_score INTEGER NOT NULL,
                    traffic_score INTEGER NOT NULL,
                    overall_score REAL NOT NULL,
                    rationale TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'candidate'
                );

                CREATE TABLE IF NOT EXISTS automation_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_date TEXT NOT NULL,
                    run_type TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    UNIQUE(run_date, run_type)
                );

                CREATE TABLE IF NOT EXISTS growth_opportunities (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    source_post_id INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    cluster TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'new',
                    details_json TEXT NOT NULL,
                    UNIQUE(source_post_id, title)
                );

                CREATE TABLE IF NOT EXISTS subscribers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    source TEXT NOT NULL,
                    consent_text TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS click_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    post_slug TEXT NOT NULL,
                    offer_name TEXT NOT NULL,
                    destination_url TEXT NOT NULL,
                    conversion_event TEXT NOT NULL,
                    revenue_score INTEGER NOT NULL DEFAULT 0,
                    page_url TEXT NOT NULL,
                    referrer TEXT NOT NULL,
                    user_agent TEXT NOT NULL,
                    ip_hash TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS revenue_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    post_slug TEXT NOT NULL,
                    source TEXT NOT NULL,
                    amount REAL NOT NULL,
                    currency TEXT NOT NULL DEFAULT 'USD',
                    note TEXT NOT NULL DEFAULT ''
                );
                """
            )
            self.ensure_columns(
                connection,
                "campaigns",
                {
                    "monetization_goal": "TEXT NOT NULL DEFAULT 'email_list'",
                    "funnel_stage": "TEXT NOT NULL DEFAULT 'awareness'",
                    "offer_name": "TEXT NOT NULL DEFAULT ''",
                    "offer_url": "TEXT NOT NULL DEFAULT ''",
                    "cta_label": "TEXT NOT NULL DEFAULT ''",
                    "cta_description": "TEXT NOT NULL DEFAULT ''",
                    "affiliate_disclosure": "TEXT NOT NULL DEFAULT ''",
                    "conversion_event": "TEXT NOT NULL DEFAULT 'lead'",
                },
            )
            self.ensure_columns(
                connection,
                "scheduled_posts",
                {
                    "revenue_score": "INTEGER NOT NULL DEFAULT 0",
                    "post_slug": "TEXT NOT NULL DEFAULT ''",
                },
            )

    def ensure_columns(
        self,
        connection: sqlite3.Connection,
        table: str,
        columns: dict[str, str],
    ) -> None:
        existing = {
            str(row["name"])
            for row in connection.execute(f"PRAGMA table_info({table})").fetchall()
        }
        for name, definition in columns.items():
            if name not in existing:
                connection.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")

    def create_campaign(self, campaign: CampaignInput) -> int:
        now = utc_now()
        schedule = build_schedule(campaign.start_date, campaign.post_times, campaign.total_posts)
        with self.lock, self.connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO campaigns (
                    created_at, updated_at, name, instruction, topic, audience,
                    angle, keywords_json, total_posts, publish_target, wp_status,
                    start_date, post_times_json, status, demo_mode,
                    monetization_goal, funnel_stage, offer_name, offer_url,
                    cta_label, cta_description, affiliate_disclosure, conversion_event
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    now,
                    now,
                    campaign.name,
                    campaign.instruction,
                    campaign.topic,
                    campaign.audience,
                    campaign.angle,
                    json.dumps(campaign.keywords),
                    campaign.total_posts,
                    campaign.publish_target,
                    campaign.wp_status,
                    campaign.start_date.isoformat(),
                    json.dumps([item.strftime(TIME_FORMAT) for item in campaign.post_times]),
                    "active",
                    1 if campaign.demo_mode else 0,
                    campaign.monetization_goal,
                    campaign.funnel_stage,
                    campaign.offer_name,
                    campaign.offer_url,
                    campaign.cta_label,
                    campaign.cta_description,
                    campaign.affiliate_disclosure,
                    campaign.conversion_event,
                ),
            )
            campaign_id = int(cursor.lastrowid)
            rows = [
                (
                    campaign_id,
                    index + 1,
                    scheduled_at.isoformat(timespec="seconds"),
                    build_run_topic(
                        campaign.topic,
                        index + 1,
                        campaign.total_posts,
                        campaign.funnel_stage,
                        campaign.monetization_goal,
                    ),
                    "queued",
                )
                for index, scheduled_at in enumerate(schedule)
            ]
            connection.executemany(
                """
                INSERT INTO scheduled_posts (
                    campaign_id, sequence, scheduled_for, topic, status
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                rows,
            )
        self.log("info", f"Created campaign {campaign_id}: {campaign.name}")
        return campaign_id

    def list_campaigns(self) -> list[dict[str, Any]]:
        with self.lock, self.connect() as connection:
            rows = connection.execute(
                """
                SELECT
                    c.*,
                    SUM(CASE WHEN s.status = 'completed' THEN 1 ELSE 0 END) AS completed_posts,
                    SUM(CASE WHEN s.status = 'failed' THEN 1 ELSE 0 END) AS failed_posts,
                    SUM(CASE WHEN s.status = 'queued' THEN 1 ELSE 0 END) AS queued_posts,
                    MIN(CASE WHEN s.status = 'queued' THEN s.scheduled_for END) AS next_run_at
                FROM campaigns c
                LEFT JOIN scheduled_posts s ON s.campaign_id = c.id
                GROUP BY c.id
                ORDER BY c.created_at DESC
                """
            ).fetchall()
            return [dict(row) for row in rows]

    def list_posts(self, limit: int = 100) -> list[dict[str, Any]]:
        with self.lock, self.connect() as connection:
            rows = connection.execute(
                """
                SELECT
                    s.*,
                    c.name AS campaign_name,
                    c.publish_target,
                    c.demo_mode
                FROM scheduled_posts s
                JOIN campaigns c ON c.id = s.campaign_id
                ORDER BY s.scheduled_for ASC, s.id ASC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(row) for row in rows]

    def list_logs(self, limit: int = 80) -> list[dict[str, Any]]:
        with self.lock, self.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM app_logs ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(row) for row in rows]

    def list_keyword_research(self, limit: int = 80) -> list[dict[str, Any]]:
        with self.lock, self.connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM keyword_research
                ORDER BY created_at DESC, overall_score DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(row) for row in rows]

    def save_keyword_candidates(self, candidates: list[KeywordCandidate]) -> None:
        if not candidates:
            return
        now = utc_now()
        with self.lock, self.connect() as connection:
            connection.executemany(
                """
                INSERT INTO keyword_research (
                    created_at, keyword, cluster, intent, search_intent_score,
                    commercial_score, competition_score, traffic_score,
                    overall_score, rationale, status
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(keyword) DO UPDATE SET
                    created_at = excluded.created_at,
                    cluster = excluded.cluster,
                    intent = excluded.intent,
                    search_intent_score = excluded.search_intent_score,
                    commercial_score = excluded.commercial_score,
                    competition_score = excluded.competition_score,
                    traffic_score = excluded.traffic_score,
                    overall_score = excluded.overall_score,
                    rationale = excluded.rationale
                """,
                [
                    (
                        now,
                        candidate.keyword,
                        candidate.cluster,
                        candidate.intent,
                        candidate.search_intent_score,
                        candidate.commercial_score,
                        candidate.competition_score,
                        candidate.traffic_score,
                        candidate.overall_score,
                        candidate.rationale,
                        "candidate",
                    )
                    for candidate in candidates
                ],
            )

    def existing_keywords(self) -> set[str]:
        with self.lock, self.connect() as connection:
            research = connection.execute("SELECT keyword FROM keyword_research").fetchall()
            posts = connection.execute("SELECT topic FROM scheduled_posts").fetchall()
        return {
            str(row[0]).strip().lower()
            for row in [*research, *posts]
            if str(row[0]).strip()
        }

    def automation_ran_today(self, run_type: str) -> bool:
        with self.lock, self.connect() as connection:
            row = connection.execute(
                """
                SELECT 1 FROM automation_runs
                WHERE run_date = ? AND run_type = ?
                """,
                (date.today().isoformat(), run_type),
            ).fetchone()
            return row is not None

    def mark_automation_run(self, run_type: str, details: dict[str, object]) -> None:
        with self.lock, self.connect() as connection:
            connection.execute(
                """
                INSERT INTO automation_runs (run_date, run_type, created_at, details_json)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(run_date, run_type) DO UPDATE SET
                    created_at = excluded.created_at,
                    details_json = excluded.details_json
                """,
                (
                    date.today().isoformat(),
                    run_type,
                    utc_now(),
                    json.dumps(details),
                ),
            )

    def mark_keyword_status(self, keyword: str, status: str) -> None:
        with self.lock, self.connect() as connection:
            connection.execute(
                "UPDATE keyword_research SET status = ? WHERE keyword = ?",
                (status, keyword),
            )

    def list_growth_opportunities(self, limit: int = 40) -> list[dict[str, Any]]:
        with self.lock, self.connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM growth_opportunities
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(row) for row in rows]

    def add_subscriber(self, email: str, source: str, consent_text: str) -> bool:
        normalized = email.strip().lower()
        if not normalized or "@" not in normalized or "." not in normalized.rsplit("@", 1)[-1]:
            raise ValueError("Enter a valid email address.")
        with self.lock, self.connect() as connection:
            cursor = connection.execute(
                """
                INSERT OR IGNORE INTO subscribers (created_at, email, source, consent_text)
                VALUES (?, ?, ?, ?)
                """,
                (
                    utc_now(),
                    normalized,
                    source.strip()[:120] or "newsletter",
                    consent_text.strip()[:500]
                    or "Requested email updates from the website newsletter form.",
                ),
            )
            return cursor.rowcount == 1

    def subscriber_count(self) -> int:
        with self.lock, self.connect() as connection:
            row = connection.execute("SELECT COUNT(*) AS count FROM subscribers").fetchone()
            return int(row["count"] or 0)

    def list_subscribers(self, limit: int = 50) -> list[dict[str, Any]]:
        with self.lock, self.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM subscribers ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(row) for row in rows]

    def record_click(self, event: dict[str, object]) -> None:
        with self.lock, self.connect() as connection:
            connection.execute(
                """
                INSERT INTO click_events (
                    created_at, event_type, post_slug, offer_name, destination_url,
                    conversion_event, revenue_score, page_url, referrer, user_agent, ip_hash
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    utc_now(),
                    str(event.get("event_type") or "click")[:80],
                    str(event.get("post_slug") or "")[:180],
                    str(event.get("offer_name") or "")[:180],
                    str(event.get("destination_url") or "")[:500],
                    str(event.get("conversion_event") or "click")[:80],
                    int(float(event.get("revenue_score") or 0)),
                    str(event.get("page_url") or "")[:500],
                    str(event.get("referrer") or "")[:500],
                    str(event.get("user_agent") or "")[:250],
                    str(event.get("ip_hash") or "")[:80],
                ),
            )

    def record_revenue(self, post_slug: str, source: str, amount: float, currency: str, note: str) -> None:
        with self.lock, self.connect() as connection:
            connection.execute(
                """
                INSERT INTO revenue_events (created_at, post_slug, source, amount, currency, note)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    utc_now(),
                    post_slug.strip()[:180],
                    source.strip()[:120] or "manual",
                    amount,
                    currency.strip()[:12] or "USD",
                    note.strip()[:500],
                ),
            )

    def click_summary(self, limit: int = 20) -> list[dict[str, Any]]:
        with self.lock, self.connect() as connection:
            rows = connection.execute(
                """
                SELECT
                    post_slug,
                    offer_name,
                    conversion_event,
                    COUNT(*) AS clicks,
                    MAX(created_at) AS last_click_at,
                    AVG(revenue_score) AS avg_revenue_score
                FROM click_events
                GROUP BY post_slug, offer_name, conversion_event
                ORDER BY clicks DESC, last_click_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(row) for row in rows]

    def revenue_summary(self, limit: int = 20) -> list[dict[str, Any]]:
        with self.lock, self.connect() as connection:
            rows = connection.execute(
                """
                SELECT
                    post_slug,
                    source,
                    currency,
                    COUNT(*) AS events,
                    SUM(amount) AS revenue,
                    MAX(created_at) AS last_revenue_at
                FROM revenue_events
                GROUP BY post_slug, source, currency
                ORDER BY revenue DESC, last_revenue_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(row) for row in rows]

    def content_performance(self, limit: int = 30) -> list[dict[str, Any]]:
        with self.lock, self.connect() as connection:
            rows = connection.execute(
                """
                SELECT
                    s.id,
                    COALESCE(s.title, s.topic) AS title,
                    s.post_slug,
                    s.revenue_score,
                    s.finished_at,
                    COALESCE(click_rollup.click_count, 0) AS clicks,
                    COALESCE(revenue_rollup.total_revenue, 0) AS revenue
                FROM scheduled_posts s
                LEFT JOIN (
                    SELECT post_slug, COUNT(*) AS click_count
                    FROM click_events
                    GROUP BY post_slug
                ) click_rollup ON click_rollup.post_slug = s.post_slug
                LEFT JOIN (
                    SELECT post_slug, SUM(amount) AS total_revenue
                    FROM revenue_events
                    GROUP BY post_slug
                ) revenue_rollup ON revenue_rollup.post_slug = s.post_slug
                WHERE s.status = 'completed'
                ORDER BY clicks DESC, revenue DESC, s.revenue_score DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(row) for row in rows]

    def refresh_article_update_queue(self, days: int = 45) -> int:
        cutoff = (datetime.now() - timedelta(days=max(1, days))).isoformat(timespec="seconds")
        with self.lock, self.connect() as connection:
            rows = connection.execute(
                """
                SELECT id, COALESCE(title, topic) AS title, revenue_score, finished_at
                FROM scheduled_posts
                WHERE status = 'completed'
                  AND finished_at IS NOT NULL
                  AND finished_at <= ?
                ORDER BY revenue_score DESC, finished_at ASC
                LIMIT 20
                """,
                (cutoff,),
            ).fetchall()
            created = 0
            for row in rows:
                title = f"Update and improve: {row['title']}"
                cursor = connection.execute(
                    """
                    INSERT OR IGNORE INTO growth_opportunities (
                        created_at, source_post_id, title, cluster, status, details_json
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        utc_now(),
                        int(row["id"]),
                        title,
                        infer_cluster_from_text(str(row["title"])),
                        "update_due",
                        json.dumps(
                            {
                                "reason": "Article reached update interval",
                                "finished_at": str(row["finished_at"]),
                                "revenue_score": int(row["revenue_score"] or 0),
                            }
                        ),
                    ),
                )
                created += cursor.rowcount
            return created

    def refresh_growth_opportunities(self) -> int:
        with self.lock, self.connect() as connection:
            rows = connection.execute(
                """
                SELECT id, title, topic, revenue_score
                FROM scheduled_posts
                WHERE status = 'completed'
                  AND revenue_score >= 70
                ORDER BY revenue_score DESC
                LIMIT 20
                """
            ).fetchall()
            created = 0
            for row in rows:
                source_title = str(row["title"] or row["topic"])
                cluster = infer_cluster_from_text(source_title)
                ideas = follow_up_titles(source_title, cluster)
                for idea in ideas:
                    cursor = connection.execute(
                        """
                        INSERT OR IGNORE INTO growth_opportunities (
                            created_at, source_post_id, title, cluster, status, details_json
                        )
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            utc_now(),
                            int(row["id"]),
                            idea,
                            cluster,
                            "new",
                            json.dumps(
                                {
                                    "source_title": source_title,
                                    "source_revenue_score": int(row["revenue_score"] or 0),
                                }
                            ),
                        ),
                    )
                    created += cursor.rowcount
            return created

    def due_posts(self, now: datetime, limit: int = 3) -> list[dict[str, Any]]:
        with self.lock, self.connect() as connection:
            rows = connection.execute(
                """
                SELECT
                    s.*,
                    c.name AS campaign_name,
                    c.instruction,
                    c.audience,
                    c.angle,
                    c.keywords_json,
                    c.publish_target,
                    c.wp_status,
                    c.demo_mode,
                    c.total_posts,
                    c.monetization_goal,
                    c.funnel_stage,
                    c.offer_name,
                    c.offer_url,
                    c.cta_label,
                    c.cta_description,
                    c.affiliate_disclosure,
                    c.conversion_event
                FROM scheduled_posts s
                JOIN campaigns c ON c.id = s.campaign_id
                WHERE s.status = 'queued'
                    AND c.status = 'active'
                    AND s.scheduled_for <= ?
                ORDER BY s.scheduled_for ASC, s.id ASC
                LIMIT ?
                """,
                (now.isoformat(timespec="seconds"), limit),
            ).fetchall()
            return [dict(row) for row in rows]

    def mark_running(self, post_id: int) -> bool:
        now = utc_now()
        with self.lock, self.connect() as connection:
            cursor = connection.execute(
                """
                UPDATE scheduled_posts
                SET status = 'running', attempts = attempts + 1, started_at = ?, error = NULL
                WHERE id = ? AND status = 'queued'
                """,
                (now, post_id),
            )
            return cursor.rowcount == 1

    def complete_post(
        self,
        post_id: int,
        title: str,
        article_html: str | None,
        markdown_path: str | None,
        wordpress_url: str | None,
        revenue_score: int,
    ) -> None:
        now = utc_now()
        with self.lock, self.connect() as connection:
            connection.execute(
                """
                UPDATE scheduled_posts
                SET status = 'completed',
                    finished_at = ?,
                    title = ?,
                    post_slug = ?,
                    article_html = ?,
                    markdown_path = ?,
                    wordpress_url = ?,
                    revenue_score = ?,
                    error = NULL
                WHERE id = ?
                """,
                (
                    now,
                    title,
                    slug_from_path(markdown_path),
                    article_html,
                    markdown_path,
                    wordpress_url,
                    revenue_score,
                    post_id,
                ),
            )
            self._complete_finished_campaigns(connection)

    def fail_post(self, post_id: int, error: str) -> None:
        now = utc_now()
        with self.lock, self.connect() as connection:
            connection.execute(
                """
                UPDATE scheduled_posts
                SET status = 'failed', finished_at = ?, error = ?
                WHERE id = ?
                """,
                (now, error[:2000], post_id),
            )
            self._complete_finished_campaigns(connection)

    def update_campaign_status(self, campaign_id: int, status: str) -> None:
        if status not in {"active", "paused", "cancelled"}:
            raise ValueError("Invalid campaign status")
        with self.lock, self.connect() as connection:
            connection.execute(
                "UPDATE campaigns SET status = ?, updated_at = ? WHERE id = ?",
                (status, utc_now(), campaign_id),
            )
        self.log("info", f"Campaign {campaign_id} set to {status}")

    def log(self, level: str, message: str) -> None:
        with self.lock, self.connect() as connection:
            connection.execute(
                "INSERT INTO app_logs (created_at, level, message) VALUES (?, ?, ?)",
                (utc_now(), level, message[:2000]),
            )

    def _complete_finished_campaigns(self, connection: sqlite3.Connection) -> None:
        connection.execute(
            """
            UPDATE campaigns
            SET status = 'complete', updated_at = ?
            WHERE status = 'active'
                AND NOT EXISTS (
                    SELECT 1 FROM scheduled_posts
                    WHERE scheduled_posts.campaign_id = campaigns.id
                        AND scheduled_posts.status IN ('queued', 'running')
                )
            """,
            (utc_now(),),
        )


def utc_now() -> str:
    return datetime.now().replace(microsecond=0).isoformat()


def slug_from_path(path: str | None) -> str:
    if not path:
        return ""
    return Path(path).stem


def build_schedule(start: date, post_times: list[time], total_posts: int) -> list[datetime]:
    if total_posts < 1:
        raise ValueError("Total posts must be at least 1.")
    if not post_times:
        raise ValueError("At least one posting time is required.")

    now = datetime.now().replace(microsecond=0)
    current_day = start
    scheduled: list[datetime] = []
    sorted_times = sorted(post_times)

    while len(scheduled) < total_posts:
        for post_time in sorted_times:
            candidate = datetime.combine(current_day, post_time)
            if candidate < now:
                continue
            scheduled.append(candidate)
            if len(scheduled) >= total_posts:
                break
        current_day += timedelta(days=1)

    return scheduled


def build_run_topic(
    topic: str,
    sequence: int,
    total_posts: int,
    funnel_stage: str = "awareness",
    monetization_goal: str = "email_list",
) -> str:
    if total_posts == 1:
        return topic

    stage_angles = {
        "awareness": [
            "beginner guide",
            "mistakes to avoid",
            "core framework",
            "plain-English checklist",
        ],
        "consideration": [
            "comparison framework",
            "decision checklist",
            "cost and risk tradeoffs",
            "questions to ask before choosing",
        ],
        "conversion": [
            "implementation checklist",
            "next-step action plan",
            "tool selection framework",
            "readiness checklist",
        ],
        "retention": [
            "review routine",
            "optimization checklist",
            "maintenance framework",
            "habits for consistency",
        ],
    }
    goal_angles = {
        "email_list": "with a practical downloadable checklist angle",
        "affiliate": "with a fair comparison angle",
        "digital_product": "with a deeper guide or template angle",
        "consultation": "with a strategy-call readiness angle",
        "course": "with a learning path angle",
    }
    angles = stage_angles.get(funnel_stage, stage_angles["awareness"])
    angle = angles[(sequence - 1) % len(angles)]
    goal_angle = goal_angles.get(monetization_goal, "with a practical next-step angle")
    return f"{topic}: {angle} ({goal_angle}, part {sequence} of {total_posts})"


def parse_times(value: str) -> list[time]:
    raw_items = [item.strip() for item in value.replace("\n", ",").split(",")]
    parsed: list[time] = []
    for item in raw_items:
        if not item:
            continue
        try:
            parsed.append(datetime.strptime(item, TIME_FORMAT).time())
        except ValueError as exc:
            raise ValueError(f"Invalid posting time '{item}'. Use HH:MM, for example 09:30.") from exc
    return parsed


def infer_cluster_from_text(text: str) -> str:
    lowered = text.lower()
    if "raspberry pi" in lowered:
        return "Raspberry Pi projects"
    if "mac" in lowered:
        return "Mac productivity"
    if "coding" in lowered or "code" in lowered:
        return "Coding with AI"
    if "make money" in lowered or "side hustle" in lowered:
        return "Tech side hustles"
    return "AI tools"


def follow_up_titles(source_title: str, cluster: str) -> list[str]:
    if cluster == "Coding with AI":
        return [
            f"{source_title}: Beginner Project Walkthrough",
            f"Best Tools to Extend {source_title}",
            f"Common Mistakes When You Try {source_title}",
        ]
    if cluster == "Raspberry Pi projects":
        return [
            f"{source_title}: Parts List and Setup Guide",
            f"{source_title}: Beginner Troubleshooting Checklist",
            f"Best Accessories for {source_title}",
        ]
    if cluster == "Mac productivity":
        return [
            f"{source_title}: Automation Workflow Examples",
            f"Best Mac Apps to Pair With {source_title}",
            f"{source_title}: Advanced Setup Guide",
        ]
    return [
        f"{source_title}: Best Alternatives and Comparisons",
        f"How to Use {source_title} in a Real Workflow",
        f"{source_title}: Free and Paid Tool Stack",
    ]
