# RivalWatch 🕵️

**AI-powered competitive intelligence for Creslia's D2C mobile accessories business.**

Monitors competitor brands (Casetify, Spigen, Ringke, ESR, Torras), tracks
their prices over time, detects price drops and new product launches, and
generates Gemini AI intelligence briefs — all in a persistent dashboard.

---

## Quick Start

```bash
# 1. Install
pip install -r requirements.txt

# 2. Configure
cp .env.example .env
# Edit .env → add DJANGO_SECRET_KEY and GEMINI_API_KEY

# 3. Database
python manage.py migrate

# 4. Seed sample data (5 competitors, 23 products, 5 reports)
python manage.py seed_data

# 5. Run the dashboard
python manage.py runserver
```

Open **http://127.0.0.1:8000/**

---

## Run Tests

```bash
pytest tests/ -v
# Expected: 72 passed. No API key needed.
```

---

## How It Works

### 1. Scraping (`run_watch` command)
```bash
python manage.py run_watch                    # All active competitors
python manage.py run_watch --competitor "Spigen India"  # One only
python manage.py run_watch --dry-run          # No DB writes, no AI
```

Schedule weekly with cron:
```
0 9 * * 1 /path/to/venv/bin/python manage.py run_watch
```

### 2. Detection
Automatically detects:
- Price changes >= 10% → PRICE_DROP alert
- Price increases >= 15% → PRICE_RISE alert
- New products detected → NEW_PRODUCT alert

### 3. AI Analysis
Gemini generates a 3-4 paragraph intelligence brief with:
- Strategic pricing pattern analysis
- Specific product-level observations
- Actionable recommendations for Creslia

### 4. Dashboard
The web dashboard shows:
- 7 KPI cards (competitors, products, reports, alerts, price drops, new products)
- Competitor cards with latest alert status
- Recent alerts feed
- Full products table with price delta bars
- Click-through to full intelligence briefs, key insights, price history charts

---

## Architecture

```
run_watch (management command)
    ├── scraper.py      → fetch product data (Shopify JSON + HTML fallback)
    ├── detector.py     → compare to DB, find price changes + new products
    └── analyzer.py     → Gemini AI generates intelligence brief
                              ↓
                         Saved to DB
                              ↓
                     dashboard.html reads via API
```

## Project Structure

```
RivalWatch/
├── AGENTS.md          ← AI agent instructions (read before coding)
├── intelligence/
│   ├── scraper.py     ← Web scraping (Shopify + HTML)
│   ├── analyzer.py    ← Gemini AI analysis
│   ├── detector.py    ← Price change detection
│   ├── models.py      ← 4 models: Competitor, Product, Snapshot, Report
│   ├── views.py       ← REST API endpoints
│   └── templates/intelligence/dashboard.html
└── tests/
    └── test_rivalwatch.py  ← 72 tests
```
