from django.urls import path

from . import views

app_name = "catalog"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("explore/", views.explore, name="explore"),
    path("title/<str:show_id>/", views.title_detail, name="title_detail"),
    path("recommender/", views.recommender_view, name="recommender"),
    path("insights/", views.insights, name="insights"),
    path("api/analytics/", views.api_analytics, name="api_analytics"),
    path("api/recommend/", views.api_recommend, name="api_recommend"),
    path("api/titles/suggest/", views.api_title_suggest, name="api_title_suggest"),
    path("api/export/", views.api_export_csv, name="api_export"),
]
