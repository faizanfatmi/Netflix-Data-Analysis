import csv
import json
from typing import Any

from django.core.paginator import Paginator
from django.db.models import Q, QuerySet
from django.http import HttpRequest, HttpResponse, JsonResponse, StreamingHttpResponse
from django.shortcuts import get_object_or_404, render

from .models import DatasetAudit, NetflixTitle
from .services import (
    get_dataset,
    get_eda_payload,
    get_filter_options,
    get_recommender,
)


def _parse_int(value: str | None) -> int | None:
    if not value:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _filter_comma_field(qs: QuerySet[NetflixTitle], field: str, value: str) -> QuerySet[NetflixTitle]:
    """Match an exact token inside a comma-space separated field without partial substrings."""
    cleaned = value.strip()
    if not cleaned:
        return qs
    return qs.filter(
        Q(**{f"{field}__iexact": cleaned})
        | Q(**{f"{field}__istartswith": f"{cleaned}, "})
        | Q(**{f"{field}__iendswith": f", {cleaned}"})
        | Q(**{f"{field}__icontains": f", {cleaned}, "})
    )


def _apply_catalog_filters(params: Any) -> tuple[QuerySet[NetflixTitle], dict[str, Any]]:
    qs = NetflixTitle.objects.all()
    q = (params.get("q") or "").strip()
    content_type = (params.get("type") or "").strip()
    genre = (params.get("genre") or "").strip()
    country = (params.get("country") or "").strip()
    rating = (params.get("rating") or "").strip()
    tier = (params.get("tier") or "").strip()
    year_from = _parse_int(params.get("year_from"))
    year_to = _parse_int(params.get("year_to"))
    sort = (params.get("sort") or "newest_added").strip()

    if q:
        qs = qs.filter(
            Q(title__icontains=q)
            | Q(director__icontains=q)
            | Q(cast__icontains=q)
            | Q(listed_in__icontains=q)
            | Q(description__icontains=q)
            | Q(show_id__iexact=q)
        )
    if content_type in (NetflixTitle.MOVIE, NetflixTitle.TV_SHOW):
        qs = qs.filter(content_type=content_type)
    if genre:
        qs = _filter_comma_field(qs, "listed_in", genre)
    if country:
        qs = _filter_comma_field(qs, "country", country)
    if rating:
        qs = qs.filter(rating=rating)
    if tier:
        qs = qs.filter(audience_tier=tier)
    if year_from is not None:
        qs = qs.filter(release_year__gte=year_from)
    if year_to is not None:
        qs = qs.filter(release_year__lte=year_to)

    sort_map = {
        "newest_added": ("-date_added", "-release_year", "title"),
        "release_desc": ("-release_year", "title"),
        "release_asc": ("release_year", "title"),
        "title_asc": ("title", "-release_year"),
        "duration_desc": ("-duration_value", "title"),
    }
    order_fields = sort_map.get(sort, sort_map["newest_added"])
    qs = qs.order_by(*order_fields)

    active_filters = {
        "q": q,
        "type": content_type,
        "genre": genre,
        "country": country,
        "rating": rating,
        "tier": tier,
        "year_from": year_from or "",
        "year_to": year_to or "",
        "sort": sort if sort in sort_map else "newest_added",
    }
    return qs, active_filters


def dashboard(request: HttpRequest) -> HttpResponse:
    content_type = request.GET.get("type") or None
    year_from = _parse_int(request.GET.get("year_from"))
    year_to = _parse_int(request.GET.get("year_to"))

    eda = get_eda_payload(content_type=content_type, year_from=year_from, year_to=year_to)
    options = get_filter_options()
    featured_titles = NetflixTitle.objects.filter(
        show_id__in=["s3686", "s341", "s3590", "s34", "s5941", "s1"]
    ).order_by("title")

    return render(
        request,
        "catalog/dashboard.html",
        {
            "nav_active": "dashboard",
            "eda": eda,
            "eda_json": json.dumps(eda),
            "options": options,
            "selected_type": content_type or "All",
            "year_from": year_from or options["min_year"],
            "year_to": year_to or options["max_year"],
            "featured_titles": featured_titles,
        },
    )


def explore(request: HttpRequest) -> HttpResponse:
    qs, active_filters = _apply_catalog_filters(request.GET)
    paginator = Paginator(qs, 24)
    page_obj = paginator.get_page(request.GET.get("page"))
    options = get_filter_options()

    query_params = request.GET.copy()
    query_params.pop("page", None)
    base_querystring = query_params.urlencode()

    return render(
        request,
        "catalog/explore.html",
        {
            "nav_active": "explore",
            "page_obj": page_obj,
            "total_results": paginator.count,
            "options": options,
            "filters": active_filters,
            "base_querystring": base_querystring,
        },
    )


def title_detail(request: HttpRequest, show_id: str) -> HttpResponse:
    item = get_object_or_404(NetflixTitle, show_id=show_id)
    recommender = get_recommender()
    similar_titles = recommender.recommend_similar(item.show_id, top_n=8)
    return render(
        request,
        "catalog/title_detail.html",
        {
            "nav_active": "explore",
            "item": item,
            "similar_titles": similar_titles,
        },
    )


def recommender_view(request: HttpRequest) -> HttpResponse:
    mode = (request.GET.get("mode") or "title").strip()
    show_id = (request.GET.get("show_id") or "").strip()
    seed_q = (request.GET.get("seed_q") or "").strip()
    query_text = (request.GET.get("query") or "").strip()
    content_type = (request.GET.get("type") or "").strip()
    tier = (request.GET.get("tier") or "All").strip()
    limit = max(3, min(24, _parse_int(request.GET.get("limit")) or 9))

    if mode not in ("title", "query"):
        mode = "title"

    if mode == "title" and not show_id and seed_q:
        clean_seed = seed_q.rsplit(" (", 1)[0].strip()
        match = (
            NetflixTitle.objects.filter(title__iexact=clean_seed).first()
            or NetflixTitle.objects.filter(title__icontains=clean_seed).order_by("-release_year").first()
        )
        if match:
            show_id = match.show_id

    if mode == "title" and not show_id and not seed_q and not query_text:
        show_id = "s3686"  # Default showcase: Stranger Things

    recommender = get_recommender()
    source_title = None
    recommendations: list[dict[str, Any]] = []

    if mode == "title" and show_id:
        source_title = NetflixTitle.objects.filter(show_id=show_id).first()
        if source_title:
            recommendations = recommender.recommend_similar(
                source_title.show_id,
                top_n=limit,
                content_type=content_type if content_type in ("Movie", "TV Show") else None,
            )
    elif mode == "query" and query_text:
        recommendations = recommender.recommend_by_query(
            query_text,
            top_n=limit,
            content_type=content_type if content_type in ("Movie", "TV Show") else None,
            audience_tier=tier if tier != "All" else None,
        )

    preset_titles = NetflixTitle.objects.filter(
        show_id__in=["s3686", "s341", "s3590", "s34", "s5941", "s3118", "s1"]
    ).order_by("title")
    options = get_filter_options()

    return render(
        request,
        "catalog/recommender.html",
        {
            "nav_active": "recommender",
            "mode": mode,
            "show_id": show_id,
            "source_title": source_title,
            "query_text": query_text,
            "selected_type": content_type,
            "selected_tier": tier,
            "limit": limit,
            "recommendations": recommendations,
            "preset_titles": preset_titles,
            "options": options,
            "prompt_presets": [
                "time travel mystery sci-fi",
                "heist crime thriller mastermind",
                "feel-good family animation adventure",
                "true crime investigative documentary",
                "romantic comedy wedding destination",
                "martial arts samurai action",
            ],
        },
    )


def insights(request: HttpRequest) -> HttpResponse:
    _, audit = get_dataset()
    eda = get_eda_payload()
    db_audit = DatasetAudit.objects.order_by("-loaded_at").first()

    # Build clean comparison rows for before/after cleaning audit table
    raw_missing = audit.get("raw_missing_by_col", {})
    cleaned_missing = audit.get("cleaned_missing_by_col", {})
    audit_rows = [
        {
            "column": col,
            "raw_missing": count,
            "after_cleaning": cleaned_missing.get(col, 0),
            "resolution": (
                "Moved 3 shifted durations out of rating; imputed remaining to 'Unknown'"
                if col in ("rating", "duration")
                else (
                    "Parsed '%B %d, %Y' dates; preserved 10 missing as NULL / 'Unknown'"
                    if col == "date_added"
                    else "Normalized whitespace & imputed missing entries to 'Unknown'"
                )
            ),
        }
        for col, count in raw_missing.items()
    ]

    return render(
        request,
        "catalog/insights.html",
        {
            "nav_active": "insights",
            "eda": eda,
            "eda_json": json.dumps(eda),
            "audit": audit,
            "audit_rows": audit_rows,
            "db_audit": db_audit,
        },
    )


def api_analytics(request: HttpRequest) -> JsonResponse:
    content_type = request.GET.get("type") or None
    year_from = _parse_int(request.GET.get("year_from"))
    year_to = _parse_int(request.GET.get("year_to"))
    payload = get_eda_payload(content_type=content_type, year_from=year_from, year_to=year_to)
    return JsonResponse(payload)


def api_recommend(request: HttpRequest) -> JsonResponse:
    show_id = (request.GET.get("show_id") or "").strip()
    query_text = (request.GET.get("query") or "").strip()
    content_type = (request.GET.get("type") or "").strip()
    tier = (request.GET.get("tier") or "All").strip()
    limit = max(1, min(24, _parse_int(request.GET.get("limit")) or 8))

    recommender = get_recommender()
    type_filter = content_type if content_type in ("Movie", "TV Show") else None

    if show_id:
        if show_id not in recommender.show_id_to_idx:
            return JsonResponse({"error": f"Unknown show_id '{show_id}'."}, status=404)
        matches = recommender.recommend_similar(show_id, top_n=limit, content_type=type_filter)
        return JsonResponse({"mode": "title", "show_id": show_id, "results": matches})

    if query_text:
        matches = recommender.recommend_by_query(
            query_text,
            top_n=limit,
            content_type=type_filter,
            audience_tier=tier if tier != "All" else None,
        )
        return JsonResponse({"mode": "query", "query": query_text, "results": matches})

    return JsonResponse({"error": "Provide either 'show_id' or 'query' parameter."}, status=400)


def api_title_suggest(request: HttpRequest) -> JsonResponse:
    q = (request.GET.get("q") or "").strip()
    if len(q) < 2:
        return JsonResponse({"results": []})
    matches = (
        NetflixTitle.objects.filter(Q(title__icontains=q) | Q(show_id__iexact=q))
        .order_by("-release_year", "title")[:12]
    )
    return JsonResponse(
        {
            "results": [
                {
                    "show_id": m.show_id,
                    "title": m.title,
                    "type": m.content_type,
                    "release_year": m.release_year,
                    "rating": m.rating,
                }
                for m in matches
            ]
        }
    )


class _Echo:
    def write(self, value: str) -> str:
        return value


def api_export_csv(request: HttpRequest) -> StreamingHttpResponse:
    qs, _ = _apply_catalog_filters(request.GET)
    writer = csv.writer(_Echo())

    def row_stream():
        yield writer.writerow(
            [
                "show_id",
                "type",
                "title",
                "director",
                "cast",
                "country",
                "date_added",
                "release_year",
                "rating",
                "audience_tier",
                "duration",
                "listed_in",
                "description",
            ]
        )
        for item in qs.iterator(chunk_size=1000):
            yield writer.writerow(
                [
                    item.show_id,
                    item.content_type,
                    item.title,
                    item.director,
                    item.cast,
                    item.country,
                    item.date_added_display,
                    item.release_year,
                    item.rating,
                    item.audience_tier,
                    item.duration,
                    item.listed_in,
                    item.description,
                ]
            )

    response = StreamingHttpResponse(row_stream(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="netflix_filtered_catalog.csv"'
    return response
