# Future Stack Journal Agent

An AI-powered background application for a modern technology blog about AI tools, coding projects, software reviews, automation, productivity apps, and emerging technology. It lets you enter instructions, topic, schedule, post count, posting times, monetization settings, and publishing target from a local dashboard.

## What It Creates

- SEO title, meta description, excerpt, category, and tags
- Full Markdown article with professional section structure
- Key takeaways for the rendered article page
- Static HTML blog pages in `public/`
- Optional WordPress posts through the WordPress REST API
- Built-in guardrails for originality, practical technology content, product verification, earnings-claim avoidance, affiliate disclosure, and basic plagiarism/self-similarity checks

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Add your OpenAI API key to `.env`.

## Run The Full App

Start the background app:

```bash
./scripts/start_app.sh
```

Open the dashboard:

```text
http://127.0.0.1:8787
```

The dashboard includes:

- A large instruction box for what the agent should do
- Topic, audience, editorial angle, and SEO keywords
- Revenue settings for email list growth, affiliate revenue, digital products, consultations, or courses
- Funnel stage controls for awareness, consideration, conversion, and retention content
- Offer URL, CTA button text, conversion event, and partner/affiliate disclosure
- Number of posts
- Start date
- Posting times such as `09:00, 13:00, 17:00`
- Local blog or WordPress publishing
- Pause, resume, and cancel controls
- Queue and log views

## Monetization Automation

The app adds a revenue layer after the article is generated:

- Inserts affiliate or partner disclosure near the top of the article when configured
- Adds one polished CTA block after the article
- Adds UTM parameters to offer links
- Stores a revenue-readiness score for each post
- Adds Article JSON-LD structured data to local article pages
- Supports Google Analytics through `ANALYTICS_ID` in `.env`
- Supports Google Search Console ownership meta tags through `GOOGLE_SITE_VERIFICATION`
- Supports AdSense readiness through `ADSENSE_CLIENT_ID` and `ADSENSE_PUBLISHER_ID`
- Captures newsletter emails locally in SQLite through the public site signup form
- Generates Privacy Policy, Terms, Affiliate Disclosure, and Cookie Policy pages in `public/`

This does not guarantee earnings. It is designed to improve the parts you can control: useful content, offer fit, disclosure, tracking, consistency, and publishing cadence.

Stop the background app:

```bash
./scripts/stop_app.sh
```

Run in the foreground for debugging:

```bash
python -m finance_blog_agent app --host 127.0.0.1 --port 8787
```

## Create A Local Blog Post From The CLI

```bash
python -m finance_blog_agent draft \
  --topic "best AI tools for creators and entrepreneurs" \
  --keywords "AI tools, automation, productivity apps" \
  --publish local
```

Open `public/index.html` in your browser to view the generated blog, or use the dashboard's `Open Blog` link while the app is running.

## Try It Without An API Key

```bash
python -m finance_blog_agent draft \
  --topic "building an AI-powered creator workflow" \
  --demo \
  --publish local
```

## Publish To WordPress

Set these values in `.env`:

```bash
WORDPRESS_SITE_URL=https://your-site.com
WORDPRESS_USERNAME=your_username
WORDPRESS_APP_PASSWORD=your_wordpress_application_password
WORDPRESS_CATEGORY_ID=
```

Then run:

```bash
python -m finance_blog_agent draft \
  --topic "AI coding assistants for small business automation" \
  --publish wordpress \
  --status draft
```

Use `--status draft` first so you can review the post inside WordPress before publishing it live.

## Affiliate Catalog

Copy the example catalog and add only programs you are approved to use:

```bash
cp config/affiliate_programs.example.json config/affiliate_programs.json
```

Each catalog item includes match terms, a destination URL, CTA text, and disclosure text. When an article mentions matching terms and no offer URL was entered manually, the scheduler can attach that affiliate opportunity automatically.

## Compliance And Legal Pages

The local static site creates:

- `public/privacy.html`
- `public/terms.html`
- `public/affiliate-disclosure.html`
- `public/cookie-policy.html`
- `public/ads.txt` when `ADSENSE_PUBLISHER_ID` is configured

These pages are starter templates, not legal advice. Review them before publishing, especially if you add ads, affiliate networks, analytics, email providers, or serve readers outside your local jurisdiction.

## Content Guardrails

The agent is designed for practical technology content. It blocks language such as guaranteed income, risk-free claims, urgent buy-now wording, and missing disclosure language. Generated posts should still be reviewed before publishing, especially product reviews with pricing, affiliate links, or current feature claims.

Affiliate or partner campaigns should use a clear disclosure. The app includes disclosure fields because FTC guidance expects material relationships to be clear and conspicuous, and Google Search guidance emphasizes helpful, reliable, people-first content.

## Owner Setup Checklist

- Add `OPENAI_API_KEY` to `.env`.
- Add WordPress credentials or deploy the `public/` folder to a static host.
- Verify the domain in Google Search Console and add the token to `GOOGLE_SITE_VERIFICATION`.
- Add Google Analytics with `ANALYTICS_ID`.
- Apply for AdSense, then set `ADSENSE_CLIENT_ID` and `ADSENSE_PUBLISHER_ID`.
- Add approved affiliate programs to `config/affiliate_programs.json`.
- Connect a real email marketing provider before sending newsletters; local SQLite capture is only the first storage layer.
- Review and customize the legal pages for your business, location, ad stack, affiliate networks, and email practices.
- Add a paid plagiarism/originality API if you need web-wide plagiarism checks before auto-publishing.
- Add a real keyword/SEO data provider for search volume and competition metrics; the built-in discovery is heuristic.
