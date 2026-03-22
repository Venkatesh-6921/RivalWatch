"""URL patterns for the intelligence app."""

from django.urls import path

from intelligence import views

urlpatterns = [
    # Dashboard
    path('', views.dashboard, name='dashboard'),

    # Competitors API
    path('api/competitors/', views.competitors_api, name='competitors_api'),
    path('api/competitors/<int:competitor_id>/products/',
         views.competitor_products_api, name='competitor_products_api'),
    path('api/competitors/<int:competitor_id>/reports/',
         views.competitor_reports_api, name='competitor_reports_api'),

    # Price history
    path('api/snapshots/<int:product_id>/',
         views.price_snapshots_api, name='price_snapshots_api'),

    # Reports
    path('api/reports/', views.reports_api, name='reports_api'),

    # Stats
    path('api/stats/', views.stats_api, name='stats_api'),
]
