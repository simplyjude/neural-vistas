from __future__ import annotations

import html
import hashlib
import json
import mimetypes
import re
import sys
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from .config import Settings, load_settings
from .pipeline import run_daily_pipeline
from .scheduler import BackgroundScheduler
from .store import CampaignInput, StateStore, parse_times


def main(argv: list[str] | None = None) -> int:
    import argparse

    settings = load_settings()
    parser = argparse.ArgumentParser(description="Run the technology blog agent app.")
    parser.add_argument("--host", default=settings.app_host)
    parser.add_argument("--port", type=int, default=settings.app_port)
    args = parser.parse_args(argv)
    return run_app(args.host, args.port)


def run_app(host: str, port: int) -> int:
    settings = load_settings()
    store = StateStore(settings.root / "data" / "app.sqlite")
    scheduler = BackgroundScheduler(store, settings)
    scheduler.start()

    handler = build_handler(store, settings)
    server = ThreadingHTTPServer((host, port), handler)
    store.log("info", f"Dashboard listening at http://{host}:{port}")
    print(f"Technology Blog Agent running at http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Finance Blog Agent")
    finally:
        server.shutdown()
        scheduler.stop()
    return 0


def build_handler(store: StateStore, settings: Settings):
    class AppHandler(BaseHTTPRequestHandler):
        server_version = "FinanceBlogAgent/0.1"

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == "/":
                self.respond_html(render_dashboard(store, settings))
                return
            if parsed.path == "/api/state":
                self.respond_json(
                    {
                        "campaigns": store.list_campaigns(),
                        "posts": store.list_posts(),
                        "keywords": store.list_keyword_research(),
                        "growth": store.list_growth_opportunities(),
                        "subscribers": {"count": store.subscriber_count()},
                        "clicks": store.click_summary(),
                        "revenue": store.revenue_summary(),
                        "performance": store.content_performance(),
                        "logs": store.list_logs(),
                    }
                )
                return
            if parsed.path.startswith("/site/"):
                self.serve_public_file(parsed.path.removeprefix("/site/"))
                return
            self.respond_not_found()

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            try:
                if parsed.path == "/campaigns":
                    form = self.read_form()
                    campaign = campaign_from_form(form)
                    store.create_campaign(campaign)
                    self.redirect("/")
                    return
                if parsed.path == "/automation/run":
                    fresh_settings = load_settings()
                    created_ids = run_daily_pipeline(store, fresh_settings, force=True)
                    store.log("info", f"Manual automation run created campaigns: {created_ids}")
                    self.redirect("/")
                    return
                if parsed.path == "/subscribers":
                    form = self.read_form()
                    email = form.get("email", "")
                    if not is_valid_email(email):
                        raise ValueError("Enter a valid email address.")
                    created = store.add_subscriber(
                        email=email,
                        source=form.get("source", "newsletter"),
                        consent_text=form.get(
                            "consent",
                            "Requested weekly technology updates from the website newsletter form.",
                        ),
                    )
                    status = "added" if created else "already subscribed"
                    store.log("info", f"Newsletter subscriber {status}: {email.strip().lower()}")
                    self.redirect("/site/thanks.html")
                    return
                if parsed.path == "/track/click":
                    event = self.read_json()
                    event["user_agent"] = self.headers.get("User-Agent", "")
                    event["ip_hash"] = hash_ip(str(self.client_address[0] if self.client_address else ""))
                    store.record_click(event)
                    self.respond_json({"ok": True})
                    return
                if parsed.path == "/revenue":
                    form = self.read_form()
                    store.record_revenue(
                        post_slug=clean_required(form.get("post_slug", ""), "Post slug"),
                        source=form.get("source", "manual"),
                        amount=float(form.get("amount", "0") or "0"),
                        currency=form.get("currency", "USD"),
                        note=form.get("note", ""),
                    )
                    self.redirect("/")
                    return
                if parsed.path.startswith("/campaigns/"):
                    parts = [item for item in parsed.path.split("/") if item]
                    if len(parts) == 3:
                        campaign_id = int(parts[1])
                        action = parts[2]
                        status_map = {
                            "pause": "paused",
                            "resume": "active",
                            "cancel": "cancelled",
                        }
                        if action in status_map:
                            store.update_campaign_status(campaign_id, status_map[action])
                            self.redirect("/")
                            return
                self.respond_not_found()
            except Exception as exc:
                store.log("error", f"Request failed: {exc}")
                self.respond_html(render_dashboard(store, settings, error=str(exc)), status=400)

        def read_form(self) -> dict[str, str]:
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length).decode("utf-8")
            parsed = parse_qs(body, keep_blank_values=True)
            return {key: values[-1] for key, values in parsed.items()}

        def read_json(self) -> dict[str, object]:
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length).decode("utf-8") if length else "{}"
            payload = json.loads(body or "{}")
            if not isinstance(payload, dict):
                raise ValueError("Expected JSON object.")
            return payload

        def serve_public_file(self, relative_path: str) -> None:
            public_root = settings.public_dir.resolve()
            decoded = unquote(relative_path).strip("/") or "index.html"
            target = (public_root / decoded).resolve()
            if target.is_dir():
                target = target / "index.html"
            if not str(target).startswith(str(public_root)) or not target.exists():
                self.respond_not_found()
                return

            content_type = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
            data = target.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def respond_html(self, body: str, status: int = 200) -> None:
            encoded = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def respond_json(self, payload: dict[str, object]) -> None:
            encoded = json.dumps(payload, indent=2).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def respond_not_found(self) -> None:
            self.respond_html("<h1>Not found</h1>", status=404)

        def redirect(self, location: str) -> None:
            self.send_response(303)
            self.send_header("Location", location)
            self.end_headers()

        def log_message(self, format: str, *args: object) -> None:
            return

    return AppHandler


def campaign_from_form(form: dict[str, str]) -> CampaignInput:
    topic = clean_required(form.get("topic", ""), "Topic")
    instruction = form.get("instruction", "").strip() or topic
    total_posts = int(form.get("total_posts", "1") or "1")
    if total_posts < 1 or total_posts > 100:
        raise ValueError("Total posts must be between 1 and 100.")

    start_date_raw = form.get("start_date", "").strip() or date.today().isoformat()
    start_date = date.fromisoformat(start_date_raw)
    post_times = parse_times(form.get("post_times", "09:00"))
    publish_target = allowed_value(form.get("publish_target", "local"), {"local", "wordpress", "none"})
    wp_status = allowed_value(form.get("wp_status", "draft"), {"draft", "publish", "private"})
    keywords = [item.strip() for item in form.get("keywords", "").split(",") if item.strip()]
    monetization_goal = allowed_value(
        form.get("monetization_goal", "email_list"),
        {"email_list", "affiliate", "digital_product", "consultation", "course"},
    )
    funnel_stage = allowed_value(
        form.get("funnel_stage", "awareness"),
        {"awareness", "consideration", "conversion", "retention"},
    )

    return CampaignInput(
        name=form.get("name", "").strip() or topic,
        instruction=instruction,
        topic=topic,
        audience=form.get("audience", "").strip()
        or "students, creators, entrepreneurs, and tech enthusiasts",
        angle=form.get("angle", "").strip()
        or "practical, modern, and action-oriented with clear examples",
        keywords=keywords,
        total_posts=total_posts,
        start_date=start_date,
        post_times=post_times,
        publish_target=publish_target,
        wp_status=wp_status,
        demo_mode=form.get("demo_mode") == "on",
        monetization_goal=monetization_goal,
        funnel_stage=funnel_stage,
        offer_name=form.get("offer_name", "").strip(),
        offer_url=form.get("offer_url", "").strip(),
        cta_label=form.get("cta_label", "").strip(),
        cta_description=form.get("cta_description", "").strip(),
        affiliate_disclosure=form.get("affiliate_disclosure", "").strip(),
        conversion_event=form.get("conversion_event", "").strip() or "lead",
    )


def clean_required(value: str, label: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{label} is required.")
    return cleaned


def allowed_value(value: str, allowed: set[str]) -> str:
    if value not in allowed:
        raise ValueError(f"Invalid value: {value}")
    return value


def is_valid_email(value: str) -> bool:
    return re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", value.strip()) is not None


def hash_ip(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:24] if value else ""


def render_dashboard(store: StateStore, settings: Settings, error: str | None = None) -> str:
    campaigns = store.list_campaigns()
    posts = store.list_posts()
    keywords = store.list_keyword_research(40)
    growth = store.list_growth_opportunities(20)
    subscriber_count = store.subscriber_count()
    clicks = store.click_summary(20)
    revenue = store.revenue_summary(20)
    performance = store.content_performance(20)
    logs = store.list_logs(30)
    today = date.today().isoformat()
    error_html = f'<div class="alert">{html.escape(error)}</div>' if error else ""
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta http-equiv="refresh" content="20">
  <title>Technology Blog Agent</title>
  <style>{APP_STYLES}</style>
</head>
<body>
  <header class="topbar">
    <div>
      <p class="eyebrow">Background Publisher</p>
      <h1>Technology Blog Agent</h1>
    </div>
    <a class="site-link" href="/site/index.html">Open Blog</a>
  </header>

  <main class="layout">
    <section class="panel form-panel">
      <h2>New Campaign</h2>
      {error_html}
      <form method="post" action="/campaigns">
        <label>
          Campaign name
          <input name="name" placeholder="Example: AI tool stack for creators">
        </label>

        <label>
          What should the agent do?
          <textarea name="instruction" rows="7" placeholder="Create a modern technology blog focused on AI tools, coding projects, software reviews, automation, productivity apps, and emerging technology. Help students, creators, entrepreneurs, and tech enthusiasts save time, learn skills, and make money online without hype."></textarea>
        </label>

        <div class="two-col">
          <label>
            Topic
            <input name="topic" required placeholder="Best AI tools for creators and entrepreneurs">
          </label>
          <label>
            Audience
            <input name="audience" value="students, creators, entrepreneurs, and tech enthusiasts">
          </label>
        </div>

        <label>
          Editorial angle
          <input name="angle" value="practical, modern, and action-oriented with clear examples">
        </label>

        <label>
          SEO keywords
          <input name="keywords" placeholder="AI tools, coding projects, automation, productivity apps">
        </label>

        <div class="money-box">
          <h3>Revenue Settings</h3>
          <div class="two-col">
            <label>
              Money goal
              <select name="monetization_goal">
                <option value="email_list">Build email list</option>
                <option value="affiliate">Affiliate revenue</option>
                <option value="digital_product">Digital product</option>
                <option value="consultation">Consultation leads</option>
                <option value="course">Course sales</option>
              </select>
            </label>
            <label>
              Funnel stage
              <select name="funnel_stage">
                <option value="awareness">Awareness</option>
                <option value="consideration">Consideration</option>
                <option value="conversion">Conversion</option>
                <option value="retention">Retention</option>
              </select>
            </label>
          </div>
          <div class="two-col">
            <label>
              Offer name
              <input name="offer_name" placeholder="Example: AI Workflow Checklist">
            </label>
            <label>
              Offer URL
              <input name="offer_url" placeholder="https://your-site.com/offer">
            </label>
          </div>
          <div class="two-col">
            <label>
              CTA button text
              <input name="cta_label" placeholder="Get the free checklist">
            </label>
            <label>
              Conversion event
              <input name="conversion_event" value="lead">
            </label>
          </div>
          <label>
            CTA description
            <input name="cta_description" placeholder="Turn this article into a step-by-step checklist you can use today.">
          </label>
          <label>
            Affiliate or partner disclosure
            <textarea name="affiliate_disclosure" rows="3" placeholder="Disclosure: This page may contain affiliate links. If you use one, this site may receive compensation at no extra cost to you."></textarea>
          </label>
        </div>

        <div class="four-col">
          <label>
            How many
            <input name="total_posts" type="number" min="1" max="100" value="3">
          </label>
          <label>
            Start date
            <input name="start_date" type="date" value="{today}">
          </label>
          <label>
            Times
            <input name="post_times" value="09:00, 13:00, 17:00">
          </label>
          <label>
            Publish
            <select name="publish_target">
              <option value="local">Local blog</option>
              <option value="wordpress">WordPress</option>
              <option value="none">Generate only</option>
            </select>
          </label>
        </div>

        <div class="two-col compact">
          <label>
            WordPress status
            <select name="wp_status">
              <option value="draft">Draft</option>
              <option value="publish">Publish</option>
              <option value="private">Private</option>
            </select>
          </label>
          <label class="check-row">
            <input name="demo_mode" type="checkbox">
            Demo mode
          </label>
        </div>

        <button type="submit">Schedule Campaign</button>
      </form>
    </section>

    <section class="stack">
      <section class="panel automation-panel">
        <div class="panel-heading">
          <div>
            <h2>Daily Automation</h2>
            <p>Discovers 10-30 keywords, scores them, keeps 7+ topics, and schedules the top {settings.auto_topics_per_day}.</p>
          </div>
          <form method="post" action="/automation/run">
            <button type="submit">Run Now</button>
          </form>
        </div>
        <div class="stat-grid">
          <span><strong>{'On' if settings.auto_pipeline_enabled else 'Off'}</strong> Auto pipeline</span>
          <span><strong>{settings.auto_min_score:g}+</strong> Min score</span>
          <span><strong>{settings.auto_post_times}</strong> Times</span>
          <span><strong>{settings.auto_publish_target}</strong> Publish target</span>
          <span><strong>{subscriber_count}</strong> Subscribers</span>
        </div>
      </section>
      <section class="panel">
        <h2>Revenue Tracking</h2>
        {render_revenue_form()}
        {render_revenue(revenue)}
      </section>
      <section class="panel">
        <h2>Click Tracking</h2>
        {render_clicks(clicks)}
      </section>
      <section class="panel">
        <h2>Content Performance</h2>
        {render_performance(performance)}
      </section>
      <section class="panel">
        <h2>Campaigns</h2>
        {render_campaigns(campaigns)}
      </section>
      <section class="panel">
        <h2>Queue</h2>
        {render_posts(posts)}
      </section>
      <section class="panel">
        <h2>Keyword Research</h2>
        {render_keywords(keywords)}
      </section>
      <section class="panel">
        <h2>Growth Opportunities</h2>
        {render_growth(growth)}
      </section>
      <section class="panel">
        <h2>Logs</h2>
        {render_logs(logs)}
      </section>
    </section>
  </main>
</body>
</html>
"""


def render_campaigns(campaigns: list[dict[str, object]]) -> str:
    if not campaigns:
        return '<p class="empty">No campaigns yet.</p>'
    rows = []
    for campaign in campaigns:
        campaign_id = int(campaign["id"])
        status = str(campaign["status"])
        controls = campaign_controls(campaign_id, status)
        rows.append(
            f"""<tr>
  <td><strong>{html.escape(str(campaign["name"]))}</strong><span>{html.escape(str(campaign["topic"]))}</span></td>
  <td>{status_pill(status)}</td>
  <td>{html.escape(str(campaign.get("monetization_goal") or "-"))}<span>{html.escape(str(campaign.get("funnel_stage") or ""))}</span></td>
  <td>{int(campaign.get("completed_posts") or 0)} / {int(campaign["total_posts"])}</td>
  <td>{html.escape(str(campaign.get("next_run_at") or "-"))}</td>
  <td>{controls}</td>
</tr>"""
        )
    return f"""<div class="table-wrap"><table>
<thead><tr><th>Name</th><th>Status</th><th>Goal</th><th>Done</th><th>Next</th><th></th></tr></thead>
<tbody>{''.join(rows)}</tbody>
</table></div>"""


def campaign_controls(campaign_id: int, status: str) -> str:
    if status == "active":
        return action_button(campaign_id, "pause", "Pause") + action_button(campaign_id, "cancel", "Cancel")
    if status == "paused":
        return action_button(campaign_id, "resume", "Resume") + action_button(campaign_id, "cancel", "Cancel")
    return ""


def action_button(campaign_id: int, action: str, label: str) -> str:
    return (
        f'<form class="inline-form" method="post" action="/campaigns/{campaign_id}/{action}">'
        f'<button type="submit">{html.escape(label)}</button></form>'
    )


def render_posts(posts: list[dict[str, object]]) -> str:
    if not posts:
        return '<p class="empty">No scheduled posts yet.</p>'
    rows = []
    for post in posts:
        title = str(post.get("title") or post.get("topic") or "Untitled")
        article_html = str(post.get("article_html") or "")
        wordpress_url = str(post.get("wordpress_url") or "")
        link = result_link(article_html, wordpress_url)
        rows.append(
            f"""<tr>
  <td>{int(post["sequence"])}</td>
  <td><strong>{html.escape(title)}</strong><span>{html.escape(str(post["campaign_name"]))}</span></td>
  <td>{html.escape(str(post["scheduled_for"]))}</td>
  <td>{status_pill(str(post["status"]))}</td>
  <td>{int(post.get("revenue_score") or 0)}/100</td>
  <td>{link}</td>
</tr>"""
        )
    return f"""<div class="table-wrap"><table>
<thead><tr><th>#</th><th>Post</th><th>Scheduled</th><th>Status</th><th>Score</th><th>Result</th></tr></thead>
<tbody>{''.join(rows)}</tbody>
</table></div>"""


def render_keywords(keywords: list[dict[str, object]]) -> str:
    if not keywords:
        return '<p class="empty">No keyword research yet. Use Run Now or wait for the daily automation.</p>'
    rows = []
    for keyword in keywords:
        score = float(keyword.get("overall_score") or 0)
        rows.append(
            f"""<tr>
  <td><strong>{html.escape(str(keyword["keyword"]))}</strong><span>{html.escape(str(keyword["rationale"]))}</span></td>
  <td>{html.escape(str(keyword["cluster"]))}</td>
  <td>{html.escape(str(keyword["intent"]))}</td>
  <td>{score:g}/10</td>
  <td>{html.escape(str(keyword["status"]))}</td>
</tr>"""
        )
    return f"""<div class="table-wrap"><table>
<thead><tr><th>Keyword</th><th>Cluster</th><th>Intent</th><th>Score</th><th>Status</th></tr></thead>
<tbody>{''.join(rows)}</tbody>
</table></div>"""


def render_growth(growth: list[dict[str, object]]) -> str:
    if not growth:
        return '<p class="empty">No growth opportunities yet. Completed high-scoring posts will create follow-up ideas here.</p>'
    rows = []
    for item in growth:
        rows.append(
            f"""<tr>
  <td><strong>{html.escape(str(item["title"]))}</strong><span>Source post #{int(item["source_post_id"])}</span></td>
  <td>{html.escape(str(item["cluster"]))}</td>
  <td>{html.escape(str(item["status"]))}</td>
</tr>"""
        )
    return f"""<div class="table-wrap"><table>
<thead><tr><th>Follow-up</th><th>Cluster</th><th>Status</th></tr></thead>
<tbody>{''.join(rows)}</tbody>
</table></div>"""


def render_revenue_form() -> str:
    return """<form class="revenue-form" method="post" action="/revenue">
  <div class="four-col">
    <label>
      Post slug
      <input name="post_slug" placeholder="best-ai-tools-for-creators" required>
    </label>
    <label>
      Source
      <input name="source" placeholder="affiliate / ads / product" value="affiliate">
    </label>
    <label>
      Amount
      <input name="amount" type="number" step="0.01" min="0" value="0.00">
    </label>
    <label>
      Currency
      <input name="currency" value="USD">
    </label>
  </div>
  <label>
    Note
    <input name="note" placeholder="Optional network, transaction, or payout note">
  </label>
  <button type="submit">Add Revenue</button>
</form>"""


def render_revenue(rows: list[dict[str, object]]) -> str:
    if not rows:
        return '<p class="empty">No revenue events yet. Add confirmed affiliate, ad, or product revenue when it appears in your network dashboard.</p>'
    items = []
    for row in rows:
        amount = float(row.get("revenue") or 0)
        items.append(
            f"""<tr>
  <td><strong>{html.escape(str(row["post_slug"]))}</strong><span>{html.escape(str(row["source"]))}</span></td>
  <td>{int(row.get("events") or 0)}</td>
  <td>{html.escape(str(row.get("currency") or "USD"))} {amount:,.2f}</td>
  <td>{html.escape(str(row.get("last_revenue_at") or "-"))}</td>
</tr>"""
        )
    return f"""<div class="table-wrap"><table>
<thead><tr><th>Post</th><th>Events</th><th>Revenue</th><th>Last</th></tr></thead>
<tbody>{''.join(items)}</tbody>
</table></div>"""


def render_clicks(rows: list[dict[str, object]]) -> str:
    if not rows:
        return '<p class="empty">No tracked clicks yet. CTA and affiliate clicks from the served site will appear here.</p>'
    items = []
    for row in rows:
        items.append(
            f"""<tr>
  <td><strong>{html.escape(str(row["post_slug"]))}</strong><span>{html.escape(str(row["offer_name"] or "-"))}</span></td>
  <td>{html.escape(str(row["conversion_event"]))}</td>
  <td>{int(row.get("clicks") or 0)}</td>
  <td>{float(row.get("avg_revenue_score") or 0):.0f}/100</td>
  <td>{html.escape(str(row.get("last_click_at") or "-"))}</td>
</tr>"""
        )
    return f"""<div class="table-wrap"><table>
<thead><tr><th>Post / Offer</th><th>Event</th><th>Clicks</th><th>Avg Score</th><th>Last</th></tr></thead>
<tbody>{''.join(items)}</tbody>
</table></div>"""


def render_performance(rows: list[dict[str, object]]) -> str:
    if not rows:
        return '<p class="empty">No completed article performance yet.</p>'
    items = []
    for row in rows:
        revenue = float(row.get("revenue") or 0)
        items.append(
            f"""<tr>
  <td><strong>{html.escape(str(row["title"]))}</strong><span>{html.escape(str(row.get("post_slug") or "-"))}</span></td>
  <td>{int(row.get("revenue_score") or 0)}/100</td>
  <td>{int(row.get("clicks") or 0)}</td>
  <td>${revenue:,.2f}</td>
  <td>{html.escape(str(row.get("finished_at") or "-"))}</td>
</tr>"""
        )
    return f"""<div class="table-wrap"><table>
<thead><tr><th>Article</th><th>Revenue Score</th><th>Clicks</th><th>Revenue</th><th>Published</th></tr></thead>
<tbody>{''.join(items)}</tbody>
</table></div>"""


def result_link(article_html: str, wordpress_url: str) -> str:
    if wordpress_url:
        return f'<a href="{html.escape(wordpress_url, quote=True)}">WordPress</a>'
    if article_html:
        marker = "/public/"
        if marker in article_html:
            relative = article_html.split(marker, 1)[1]
            return f'<a href="/site/{html.escape(relative, quote=True)}">View</a>'
    return "-"


def render_logs(logs: list[dict[str, object]]) -> str:
    if not logs:
        return '<p class="empty">No logs yet.</p>'
    items = []
    for log in logs:
        items.append(
            f"""<li>
  <span>{html.escape(str(log["created_at"]))}</span>
  <strong>{html.escape(str(log["level"]).upper())}</strong>
  {html.escape(str(log["message"]))}
</li>"""
        )
    return f'<ol class="logs">{"".join(items)}</ol>'


def status_pill(status: str) -> str:
    return f'<span class="status status-{html.escape(status)}">{html.escape(status)}</span>'


APP_STYLES = """
:root {
  --bg: #f6f8fa;
  --ink: #17201d;
  --muted: #5d6864;
  --surface: #ffffff;
  --line: #d9e2de;
  --teal: #0f766e;
  --teal-dark: #0b4f4a;
  --gold: #ad681a;
  --red: #b42318;
  --blue: #2563eb;
}

* {
  box-sizing: border-box;
}

body {
  margin: 0;
  background: var(--bg);
  color: var(--ink);
  font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
}

a {
  color: var(--teal-dark);
  font-weight: 700;
}

.topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 24px;
  padding: 22px clamp(18px, 4vw, 44px);
  border-bottom: 1px solid var(--line);
  background: var(--surface);
}

.eyebrow {
  margin: 0 0 4px;
  color: var(--gold);
  font-size: 0.78rem;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0;
}

h1,
h2 {
  margin: 0;
  letter-spacing: 0;
}

h1 {
  font-size: clamp(1.7rem, 3vw, 2.4rem);
}

h2 {
  font-size: 1rem;
  margin-bottom: 18px;
}

h3 {
  margin: 0 0 14px;
  color: var(--teal-dark);
  font-size: 0.9rem;
  letter-spacing: 0;
}

.site-link {
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 9px 12px;
  text-decoration: none;
}

.layout {
  display: grid;
  grid-template-columns: minmax(360px, 520px) minmax(0, 1fr);
  gap: 20px;
  padding: 20px clamp(18px, 4vw, 44px) 48px;
}

.stack {
  display: grid;
  gap: 20px;
}

.panel {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 20px;
}

.panel-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 16px;
}

.panel-heading p {
  margin: 6px 0 0;
  color: var(--muted);
  font-size: 0.9rem;
}

.stat-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
  gap: 10px;
}

.stat-grid span {
  border: 1px solid var(--line);
  border-radius: 8px;
  background: #fbfcfd;
  color: var(--muted);
  padding: 10px;
}

.stat-grid strong {
  display: block;
  color: var(--ink);
}

.money-box {
  margin: 18px 0;
  padding: 16px;
  border: 1px solid rgba(15, 118, 110, 0.24);
  border-radius: 8px;
  background: #f4faf8;
}

label {
  display: grid;
  gap: 7px;
  color: var(--muted);
  font-size: 0.82rem;
  font-weight: 800;
  margin-bottom: 14px;
}

input,
textarea,
select {
  width: 100%;
  border: 1px solid var(--line);
  border-radius: 7px;
  color: var(--ink);
  font: inherit;
  font-weight: 500;
  padding: 10px 11px;
  background: #fff;
}

textarea {
  resize: vertical;
}

button {
  border: 0;
  border-radius: 7px;
  background: var(--teal);
  color: #fff;
  cursor: pointer;
  font: inherit;
  font-weight: 800;
  padding: 10px 13px;
}

.two-col,
.four-col {
  display: grid;
  gap: 12px;
}

.two-col {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.four-col {
  grid-template-columns: 0.7fr 1fr 1.2fr 1fr;
}

.compact {
  align-items: end;
}

.check-row {
  display: flex;
  align-items: center;
  gap: 9px;
  min-height: 43px;
}

.check-row input {
  width: auto;
}

.alert {
  margin-bottom: 16px;
  border: 1px solid rgba(180, 35, 24, 0.25);
  border-radius: 8px;
  color: var(--red);
  background: #fff4f2;
  padding: 10px 12px;
  font-weight: 700;
}

.table-wrap {
  overflow-x: auto;
}

table {
  width: 100%;
  border-collapse: collapse;
}

th,
td {
  border-bottom: 1px solid var(--line);
  padding: 12px 10px;
  text-align: left;
  vertical-align: top;
}

th {
  color: var(--muted);
  font-size: 0.76rem;
  text-transform: uppercase;
}

td span {
  display: block;
  color: var(--muted);
  font-size: 0.8rem;
  margin-top: 2px;
}

.status {
  display: inline-block;
  border-radius: 999px;
  padding: 4px 8px;
  font-size: 0.75rem;
  font-weight: 800;
  text-transform: uppercase;
}

.status-active,
.status-completed,
.status-complete {
  background: #e7f6f2;
  color: var(--teal-dark);
}

.status-queued,
.status-running {
  background: #eef4ff;
  color: var(--blue);
}

.status-paused {
  background: #fff6df;
  color: var(--gold);
}

.status-failed,
.status-cancelled {
  background: #fff0ee;
  color: var(--red);
}

.inline-form {
  display: inline-block;
  margin-right: 7px;
}

.inline-form button {
  background: #edf3f1;
  color: var(--teal-dark);
  padding: 6px 9px;
}

.logs {
  display: grid;
  gap: 8px;
  margin: 0;
  padding-left: 20px;
}

.logs li {
  color: var(--muted);
}

.logs span {
  color: var(--ink);
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 0.78rem;
}

.logs strong {
  color: var(--teal-dark);
  margin: 0 6px;
}

.empty {
  color: var(--muted);
  margin: 0;
}

@media (max-width: 980px) {
  .layout {
    grid-template-columns: 1fr;
  }

  .four-col,
  .two-col {
    grid-template-columns: 1fr;
  }
}
"""


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
