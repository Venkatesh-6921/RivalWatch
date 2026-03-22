"""
views.py — RivalWatch Views and API Endpoints
===============================================
Responsibility: Handle HTTP requests, read/write DB, return JSON responses.

Rules (see AGENTS.md §3):
  - All terminal output via logging only — no print().
  - No prompt engineering. No scraping. No Gemini calls.
  - CSRF enforced via Django middleware on all POST endpoints.
  - One failed operation must never crash the whole response — use try/except.

URL map (see intelligence/urls.py):
  GET  /                                → dashboard HTML
  GET  /api/competitors/                → list all competitors
  POST /api/competitors/                → create new competitor
  GET  /api/competitors/<id>/products/  → products for one competitor
  GET  /api/competitors/<id>/reports/   → reports for one competitor
  GET  /api/snapshots/<product_id>/     → price history for one product
  GET  /api/reports/                    → list all reports (latest first)
  GET  /api/stats/                      → dashboard KPI stats
"""

import json
import logging

from django.db.models import Avg, Count, Max
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_http_methods

from intelligence.models import (
    Competitor, IntelligenceReport, PriceSnapshot, ProductListing,
)

logger = logging.getLogger(__name__)

_REQUIRED_COMPETITOR_FIELDS = ['name', 'website_url']


# ─── Dashboard ────────────────────────────────────────────────────────────────

def dashboard(request):
    """Render the main RivalWatch dashboard HTML page."""
    return render(request, 'intelligence/dashboard.html')


# ─── Competitors API ──────────────────────────────────────────────────────────

@require_http_methods(['GET', 'POST'])
def competitors_api(request):
    if request.method == 'GET':
        return _list_competitors(request)
    return _create_competitor(request)


def _list_competitors(request) -> JsonResponse:
    """List all competitors with product count and latest report summary."""
    rows = []
    for c in Competitor.objects.annotate(
        product_count=Count('products'),
        report_count=Count('reports'),
    ).order_by('name'):
        latest_report = (
            c.reports.order_by('-generated_at').values(
                'id', 'alert_type', 'price_changes',
                'new_products', 'generated_at',
            ).first()
        )
        rows.append({
            'id':             c.id,
            'name':           c.name,
            'website_url':    c.website_url,
            'products_url':   c.products_url,
            'category':       c.category,
            'category_display': c.get_category_display(),
            'is_active':      c.is_active,
            'product_count':  c.product_count,
            'report_count':   c.report_count,
            'last_scraped_at': c.last_scraped_at.isoformat() if c.last_scraped_at else None,
            'latest_report':  {
                'id':            latest_report['id'],
                'alert_type':    latest_report['alert_type'],
                'price_changes': latest_report['price_changes'],
                'new_products':  latest_report['new_products'],
                'generated_at':  latest_report['generated_at'].isoformat(),
            } if latest_report else None,
        })
    return JsonResponse({'competitors': rows, 'count': len(rows)})


def _create_competitor(request) -> JsonResponse:
    """Create a new competitor to watch."""
    try:
        body: dict = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Request body must be valid JSON.'}, status=400)

    missing = [f for f in _REQUIRED_COMPETITOR_FIELDS if not str(body.get(f, '')).strip()]
    if missing:
        return JsonResponse(
            {'error': f'Missing required fields: {", ".join(missing)}'},
            status=400,
        )

    if Competitor.objects.filter(name=str(body['name']).strip()).exists():
        return JsonResponse(
            {'error': f"Competitor '{body['name']}' already exists."},
            status=400,
        )

    competitor = Competitor.objects.create(
        name=str(body['name']).strip(),
        website_url=str(body['website_url']).strip(),
        products_url=str(body.get('products_url', '')).strip(),
        category=str(body.get('category', Competitor.CATEGORY_MIXED)).strip(),
        notes=str(body.get('notes', '')).strip(),
    )
    return JsonResponse({'id': competitor.id, 'name': competitor.name}, status=201)


# ─── Products API ─────────────────────────────────────────────────────────────

@require_http_methods(['GET'])
def competitor_products_api(request, competitor_id: int) -> JsonResponse:
    """List all products for a competitor with current prices and delta."""
    competitor = get_object_or_404(Competitor, id=competitor_id)
    products = ProductListing.objects.filter(competitor=competitor)

    rows = []
    for p in products:
        rows.append({
            'id':               p.id,
            'name':             p.name,
            'product_url':      p.product_url,
            'product_category': p.product_category,
            'current_price':    float(p.current_price),
            'previous_price':   float(p.previous_price),
            'price_delta':      p.price_delta(),
            'price_direction':  p.price_direction(),
            'is_in_stock':      p.is_in_stock,
            'last_scraped_at':  p.last_scraped_at.isoformat(),
        })

    return JsonResponse({
        'competitor': competitor.name,
        'products':   rows,
        'count':      len(rows),
    })


# ─── Price History API ────────────────────────────────────────────────────────

@require_http_methods(['GET'])
def price_snapshots_api(request, product_id: int) -> JsonResponse:
    """Return price history for one product (for trend charts)."""
    product = get_object_or_404(ProductListing, id=product_id)
    snapshots = PriceSnapshot.objects.filter(product=product).order_by('scraped_at')

    rows = [
        {
            'price':      float(s.price),
            'is_in_stock': s.is_in_stock,
            'scraped_at': s.scraped_at.isoformat(),
        }
        for s in snapshots
    ]
    return JsonResponse({
        'product_name': product.name,
        'competitor':   product.competitor.name,
        'history':      rows,
        'count':        len(rows),
    })


# ─── Reports API ──────────────────────────────────────────────────────────────

@require_http_methods(['GET'])
def reports_api(request) -> JsonResponse:
    """
    List all intelligence reports, newest first.
    Supports ?competitor_id= and ?alert_type= filters.
    """
    qs = IntelligenceReport.objects.select_related('competitor').all()

    comp_filter  = request.GET.get('competitor_id', '').strip()
    alert_filter = request.GET.get('alert_type', '').strip().upper()

    if comp_filter:
        qs = qs.filter(competitor_id=comp_filter)
    if alert_filter:
        qs = qs.filter(alert_type=alert_filter)

    rows = []
    for r in qs:
        rows.append({
            'id':               r.id,
            'competitor_id':    r.competitor_id,
            'competitor_name':  r.competitor.name,
            'report_text':      r.report_text,
            'key_insights':     r.key_insights,
            'alert_type':       r.alert_type,
            'alert_detail':     r.alert_detail,
            'products_tracked': r.products_tracked,
            'price_changes':    r.price_changes,
            'new_products':     r.new_products,
            'has_alert':        r.has_alert(),
            'generated_at':     r.generated_at.isoformat(),
        })

    return JsonResponse({'reports': rows, 'count': len(rows)})


@require_http_methods(['GET'])
def competitor_reports_api(request, competitor_id: int) -> JsonResponse:
    """List all reports for one specific competitor."""
    competitor = get_object_or_404(Competitor, id=competitor_id)
    qs = IntelligenceReport.objects.filter(competitor=competitor).order_by('-generated_at')

    rows = [
        {
            'id':               r.id,
            'report_text':      r.report_text,
            'key_insights':     r.key_insights,
            'alert_type':       r.alert_type,
            'alert_detail':     r.alert_detail,
            'products_tracked': r.products_tracked,
            'price_changes':    r.price_changes,
            'new_products':     r.new_products,
            'has_alert':        r.has_alert(),
            'generated_at':     r.generated_at.isoformat(),
        }
        for r in qs
    ]
    return JsonResponse({
        'competitor': competitor.name,
        'reports':    rows,
        'count':      len(rows),
    })


# ─── Stats API ────────────────────────────────────────────────────────────────

@require_http_methods(['GET'])
def stats_api(request) -> JsonResponse:
    """
    Return dashboard KPI stats.

    Response shape:
      total_competitors  : int
      active_competitors : int
      total_products     : int
      total_reports      : int
      total_alerts       : int  — reports with alert_type != NONE
      price_drops        : int  — reports with alert_type PRICE_DROP
      new_products       : int  — reports with alert_type NEW_PRODUCT
      recent_reports     : list — last 5 reports with alert info
    """
    total_competitors  = Competitor.objects.count()
    active_competitors = Competitor.objects.filter(is_active=True).count()
    total_products     = ProductListing.objects.count()
    total_reports      = IntelligenceReport.objects.count()
    total_alerts       = IntelligenceReport.objects.exclude(
        alert_type=IntelligenceReport.ALERT_NONE
    ).count()
    price_drops = IntelligenceReport.objects.filter(
        alert_type=IntelligenceReport.ALERT_PRICE_DROP
    ).count()
    new_products_alerts = IntelligenceReport.objects.filter(
        alert_type=IntelligenceReport.ALERT_NEW_PRODUCT
    ).count()

    recent = list(
        IntelligenceReport.objects
        .select_related('competitor')
        .order_by('-generated_at')
        .values(
            'id', 'competitor__name', 'alert_type',
            'alert_detail', 'products_tracked', 'generated_at',
        )[:5]
    )
    for r in recent:
        r['generated_at'] = r['generated_at'].isoformat()

    return JsonResponse({
        'total_competitors':  total_competitors,
        'active_competitors': active_competitors,
        'total_products':     total_products,
        'total_reports':      total_reports,
        'total_alerts':       total_alerts,
        'price_drops':        price_drops,
        'new_products_alerts': new_products_alerts,
        'recent_reports':     recent,
    })
