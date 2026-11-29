"""Cached analytics, filtering metadata, and recommendation services for the web app."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import threading
from typing import Any

from django.conf import settings
import pandas as pd

from analytics_engine import (
    AUDIENCE_TIER_ORDER,
    RATING_ORDER,
    NetflixRecommender,
    compute_eda_summary,
    explode_multi_value,
    load_and_clean_netflix_data,
)


_LOCK = threading.Lock()
_CACHE: dict[str, Any] = {
    "mtime": None,
    "df": None,
    "audit": None,
    "recommender": None,
    "default_eda": None,
    "filter_options": None,
}


def _dataset_path() -> Path:
    return Path(getattr(settings, "NETFLIX_DATASET_PATH", Path(settings.BASE_DIR) / "netflix_titles.csv"))


def _ensure_loaded() -> None:
    path = _dataset_path()
    mtime = path.stat().st_mtime
    with _LOCK:
        if _CACHE["mtime"] == mtime and _CACHE["df"] is not None:
            return
        df, audit = load_and_clean_netflix_data(path)
        recommender = NetflixRecommender(df)
        default_eda = compute_eda_summary(df, audit=audit)

        genres = sorted(explode_multi_value(df["listed_in"], exclude_unknown=True).unique().tolist())
        countries = sorted(explode_multi_value(df["country"], exclude_unknown=True).unique().tolist())
        present_ratings = set(df["rating"].unique())
        ratings = [r for r in RATING_ORDER if r in present_ratings]

        _CACHE["mtime"] = mtime
        _CACHE["df"] = df
        _CACHE["audit"] = audit
        _CACHE["recommender"] = recommender
        _CACHE["default_eda"] = default_eda
        _CACHE["filter_options"] = {
            "genres": genres,
            "countries": countries,
            "ratings": ratings,
            "audience_tiers": AUDIENCE_TIER_ORDER,
            "min_year": int(df["release_year"].min()),
            "max_year": int(df["release_year"].max()),
        }


def get_dataset() -> tuple[pd.DataFrame, dict[str, Any]]:
    _ensure_loaded()
    return _CACHE["df"], _CACHE["audit"]


def get_recommender() -> NetflixRecommender:
    _ensure_loaded()
    return _CACHE["recommender"]


def get_filter_options() -> dict[str, Any]:
    _ensure_loaded()
    return _CACHE["filter_options"]


def get_eda_payload(
    content_type: str | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
) -> dict[str, Any]:
    _ensure_loaded()
    if content_type not in ("Movie", "TV Show") and year_from is None and year_to is None:
        return _CACHE["default_eda"]
    return compute_eda_summary(
        _CACHE["df"],
        audit=_CACHE["audit"],
        content_type=content_type,
        year_from=year_from,
        year_to=year_to,
    )
