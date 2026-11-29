"""Shared data cleaning, exploratory analytics, and content recommendation engine
for the Netflix Titles dataset.

Used by both ``Netflix_analysis.ipynb`` and the Django web application so that
data cleaning rules, EDA metrics, and recommendation scores stay consistent.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
from typing import Any

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import CountVectorizer, TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel


PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_CSV_PATH = PROJECT_ROOT / "netflix_titles.csv"

RATING_TIER_MAP: dict[str, str] = {
    "TV-Y": "Kids",
    "TV-Y7": "Kids",
    "TV-Y7-FV": "Kids",
    "G": "Kids",
    "TV-G": "Kids",
    "PG": "Teens",
    "TV-PG": "Teens",
    "PG-13": "Teens",
    "TV-14": "Teens",
    "R": "Adults",
    "NC-17": "Adults",
    "TV-MA": "Adults",
    "NR": "Unrated / Unknown",
    "UR": "Unrated / Unknown",
    "Unknown": "Unrated / Unknown",
}

RATING_ORDER: list[str] = [
    "TV-Y",
    "TV-Y7",
    "TV-Y7-FV",
    "G",
    "TV-G",
    "PG",
    "TV-PG",
    "PG-13",
    "TV-14",
    "R",
    "TV-MA",
    "NC-17",
    "NR",
    "UR",
    "Unknown",
]

AUDIENCE_TIER_ORDER: list[str] = ["Adults", "Teens", "Kids", "Unrated / Unknown"]

MONTH_NAMES: list[str] = [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
]

TEXT_COLUMNS: tuple[str, ...] = (
    "show_id",
    "type",
    "title",
    "director",
    "cast",
    "country",
    "date_added",
    "rating",
    "duration",
    "listed_in",
    "description",
)

IMPUTE_UNKNOWN_COLUMNS: tuple[str, ...] = ("director", "cast", "country", "rating")


def _clean_text_value(value: Any) -> Any:
    """Normalize whitespace (including non-breaking spaces) on non-null strings."""
    if pd.isna(value):
        return value
    cleaned = str(value).replace("\xa0", " ").strip()
    return re.sub(r"\s+", " ", cleaned)


def explode_multi_value(series: pd.Series, exclude_unknown: bool = True) -> pd.Series:
    """Split comma-delimited metadata into individual stripped entries."""
    exploded = (
        series.dropna()
        .astype(str)
        .str.split(",")
        .explode()
        .str.strip()
    )
    exploded = exploded[exploded != ""]
    if exclude_unknown:
        exploded = exploded[exploded.str.lower() != "unknown"]
    return exploded


def load_and_clean_netflix_data(
    csv_path: str | Path = DEFAULT_CSV_PATH,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Load and clean ``netflix_titles.csv`` and return the cleaned DataFrame plus audit report.

    Fixes:
    - Normalizes whitespace and non-breaking spaces (e.g. ``\\xa0``) across text columns.
    - Repairs rows where duration values (e.g. ``74 min``) were shifted into ``rating``.
    - Parses ``date_added`` into proper datetime and derived year/month/lag features.
    - Parses ``duration`` into numeric ``duration_value``, ``movie_minutes``, and ``tv_seasons``.
    - Maps ``rating`` values into ``audience_tier`` buckets.
    - Imputes missing categorical fields (``director``, ``cast``, ``country``, ``rating``) to ``Unknown``.
    """
    path = Path(csv_path)
    raw_df = pd.read_csv(path)

    raw_missing = {col: int(raw_df[col].isna().sum()) for col in raw_df.columns}
    raw_total_missing = int(raw_df.isna().sum().sum())
    exact_row_duplicates = int(raw_df.duplicated().sum())

    df = raw_df.copy()

    whitespace_trimmed_count = 0
    for col in TEXT_COLUMNS:
        if col in df.columns:
            before = df[col].dropna().astype(str)
            cleaned = before.map(_clean_text_value)
            whitespace_trimmed_count += int((before != cleaned).sum())
            df[col] = df[col].map(_clean_text_value)

    # Fix rows where duration (e.g. '74 min') spilled into the rating column and duration is NaN.
    shifted_mask = df["duration"].isna() & df["rating"].astype(str).str.match(
        r"^\d+\s+min$", na=False
    )
    shifted_rows_fixed = int(shifted_mask.sum())
    shifted_show_ids = df.loc[shifted_mask, "show_id"].tolist()
    if shifted_rows_fixed:
        df.loc[shifted_mask, "duration"] = df.loc[shifted_mask, "rating"]
        df.loc[shifted_mask, "rating"] = "Unknown"

    for col in IMPUTE_UNKNOWN_COLUMNS:
        df[col] = df[col].fillna("Unknown")
        df.loc[df[col] == "", col] = "Unknown"

    # Parse date_added cleanly and derive calendar & release lag features.
    df["date_added_dt"] = pd.to_datetime(
        df["date_added"], format="%B %d, %Y", errors="coerce"
    )
    df["date_added"] = df["date_added"].fillna("Unknown")
    df["date_added_iso"] = df["date_added_dt"].dt.strftime("%Y-%m-%d").fillna("")
    df["year_added"] = df["date_added_dt"].dt.year.astype("Int64")
    df["month_added"] = df["date_added_dt"].dt.month.astype("Int64")
    df["month_name_added"] = df["date_added_dt"].dt.strftime("%b").fillna("Unknown")

    df["release_year"] = df["release_year"].astype(int)
    df["release_lag_years"] = (df["year_added"] - df["release_year"]).astype("Int64")

    # Parse numeric duration (minutes for Movies, seasons for TV Shows).
    duration_num = df["duration"].astype(str).str.extract(r"(\d+)")[0]
    df["duration_value"] = pd.to_numeric(duration_num, errors="coerce").fillna(0).astype(int)
    df["duration_unit"] = np.where(df["type"] == "Movie", "min", "Seasons")
    df["movie_minutes"] = np.where(df["type"] == "Movie", df["duration_value"], np.nan)
    df["tv_seasons"] = np.where(df["type"] == "TV Show", df["duration_value"], np.nan)

    # Audience tier mapping.
    df["audience_tier"] = df["rating"].map(RATING_TIER_MAP).fillna("Unrated / Unknown")

    # Detect normalized title+type+release_year duplicates (keep unique show_id rows intact).
    norm_key = (
        df["title"].str.lower().str.strip()
        + "||"
        + df["type"].str.lower()
        + "||"
        + df["release_year"].astype(str)
    )
    dup_mask = norm_key.duplicated(keep=False)
    near_duplicate_groups = int(norm_key[dup_mask].nunique())
    near_duplicate_rows = int(dup_mask.sum())
    near_duplicate_titles = sorted(df.loc[dup_mask, "title"].unique().tolist())

    # Cleaned missing counts across user-facing columns (excluding derived NaN metrics).
    core_cols = list(raw_df.columns)
    cleaned_missing = {
        col: int(df[col].isna().sum() if col != "date_added" else (df[col] == "Unknown").sum())
        for col in core_cols
    }

    audit: dict[str, Any] = {
        "row_count": int(len(df)),
        "column_count": int(len(raw_df.columns)),
        "raw_missing_by_col": {k: v for k, v in raw_missing.items() if v > 0},
        "raw_total_missing": raw_total_missing,
        "cleaned_missing_by_col": {k: v for k, v in cleaned_missing.items() if v > 0},
        "shifted_rating_duration_fixed": shifted_rows_fixed,
        "shifted_show_ids": shifted_show_ids,
        "whitespace_trimmed_count": whitespace_trimmed_count,
        "exact_row_duplicates": exact_row_duplicates,
        "near_duplicate_groups": near_duplicate_groups,
        "near_duplicate_rows": near_duplicate_rows,
        "near_duplicate_titles": near_duplicate_titles,
        "unparsed_dates_missing": int(df["date_added_dt"].isna().sum()),
        "negative_lag_titles": int((df["release_lag_years"] < 0).sum()),
    }

    return df, audit


def _split_type_counts(df: pd.DataFrame, column: str, ordered_labels: list[str]) -> dict[str, Any]:
    """Build aligned Movie and TV Show count series for a categorical column."""
    movies = df[df["type"] == "Movie"][column].value_counts()
    tv_shows = df[df["type"] == "TV Show"][column].value_counts()
    return {
        "labels": ordered_labels,
        "movies": [int(movies.get(label, 0)) for label in ordered_labels],
        "tv_shows": [int(tv_shows.get(label, 0)) for label in ordered_labels],
        "totals": [
            int(movies.get(label, 0)) + int(tv_shows.get(label, 0))
            for label in ordered_labels
        ],
    }


def compute_eda_summary(
    df: pd.DataFrame,
    audit: dict[str, Any] | None = None,
    content_type: str | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
) -> dict[str, Any]:
    """Compute structured EDA metrics and chart datasets from a cleaned DataFrame."""
    filtered = df.copy()
    if content_type in ("Movie", "TV Show"):
        filtered = filtered[filtered["type"] == content_type]
    if year_from is not None:
        filtered = filtered[filtered["release_year"] >= int(year_from)]
    if year_to is not None:
        filtered = filtered[filtered["release_year"] <= int(year_to)]

    total_titles = int(len(filtered))
    movies_df = filtered[filtered["type"] == "Movie"]
    tv_df = filtered[filtered["type"] == "TV Show"]
    movies_count = int(len(movies_df))
    tv_count = int(len(tv_df))

    genres_exploded = explode_multi_value(filtered["listed_in"], exclude_unknown=True)
    countries_exploded = explode_multi_value(filtered["country"], exclude_unknown=True)
    directors_exploded = explode_multi_value(filtered["director"], exclude_unknown=True)
    cast_exploded = explode_multi_value(filtered["cast"], exclude_unknown=True)

    # Top genres with Movie/TV split
    top_genre_counts = genres_exploded.value_counts().head(12)
    movie_genres = explode_multi_value(movies_df["listed_in"]).value_counts()
    tv_genres = explode_multi_value(tv_df["listed_in"]).value_counts()
    top_genres = {
        "labels": top_genre_counts.index.tolist(),
        "totals": [int(v) for v in top_genre_counts.values],
        "movies": [int(movie_genres.get(g, 0)) for g in top_genre_counts.index],
        "tv_shows": [int(tv_genres.get(g, 0)) for g in top_genre_counts.index],
    }

    # Top countries with Movie/TV split
    top_country_counts = countries_exploded.value_counts().head(12)
    movie_countries = explode_multi_value(movies_df["country"]).value_counts()
    tv_countries = explode_multi_value(tv_df["country"]).value_counts()
    top_countries = {
        "labels": top_country_counts.index.tolist(),
        "totals": [int(v) for v in top_country_counts.values],
        "movies": [int(movie_countries.get(c, 0)) for c in top_country_counts.index],
        "tv_shows": [int(tv_countries.get(c, 0)) for c in top_country_counts.index],
    }

    # Release year trend (grouped by release_year)
    if total_titles:
        rel_years = sorted(filtered["release_year"].unique().tolist())
        # Focus interactive timeline from 2000 onward when unfiltered, plus full range stats
        rel_years_recent = [y for y in rel_years if y >= 2000] or rel_years
    else:
        rel_years = []
        rel_years_recent = []

    rel_movies = movies_df["release_year"].value_counts()
    rel_tv = tv_df["release_year"].value_counts()
    release_year_trend = {
        "labels": [str(y) for y in rel_years_recent],
        "movies": [int(rel_movies.get(y, 0)) for y in rel_years_recent],
        "tv_shows": [int(rel_tv.get(y, 0)) for y in rel_years_recent],
        "totals": [int(rel_movies.get(y, 0) + rel_tv.get(y, 0)) for y in rel_years_recent],
    }

    # Year added trend (platform expansion)
    added_valid = filtered.dropna(subset=["year_added"])
    added_years = sorted(int(y) for y in added_valid["year_added"].unique())
    add_movies = movies_df.dropna(subset=["year_added"])["year_added"].astype(int).value_counts()
    add_tv = tv_df.dropna(subset=["year_added"])["year_added"].astype(int).value_counts()
    year_added_trend = {
        "labels": [str(y) for y in added_years],
        "movies": [int(add_movies.get(y, 0)) for y in added_years],
        "tv_shows": [int(add_tv.get(y, 0)) for y in added_years],
        "totals": [int(add_movies.get(y, 0) + add_tv.get(y, 0)) for y in added_years],
    }

    # Monthly seasonality (1..12)
    m_movies = movies_df.dropna(subset=["month_added"])["month_added"].astype(int).value_counts()
    m_tv = tv_df.dropna(subset=["month_added"])["month_added"].astype(int).value_counts()
    monthly_seasonality = {
        "labels": MONTH_NAMES,
        "movies": [int(m_movies.get(i, 0)) for i in range(1, 13)],
        "tv_shows": [int(m_tv.get(i, 0)) for i in range(1, 13)],
        "totals": [int(m_movies.get(i, 0) + m_tv.get(i, 0)) for i in range(1, 13)],
    }

    # Ratings in clean maturity order (keep only ratings present in filtered data or top standard ratings)
    present_ratings = set(filtered["rating"].unique())
    ordered_ratings = [r for r in RATING_ORDER if r in present_ratings]
    ratings_breakdown = _split_type_counts(filtered, "rating", ordered_ratings)

    # Audience tiers
    tier_counts = filtered["audience_tier"].value_counts()
    audience_tiers = {
        "labels": AUDIENCE_TIER_ORDER,
        "totals": [int(tier_counts.get(t, 0)) for t in AUDIENCE_TIER_ORDER],
        "percentages": [
            round((int(tier_counts.get(t, 0)) / total_titles) * 100, 1) if total_titles else 0.0
            for t in AUDIENCE_TIER_ORDER
        ],
    }

    # Movie duration buckets & summary stats
    movie_mins = movies_df["movie_minutes"].dropna()
    movie_bucket_labels = ["< 60 min", "60–89 min", "90–119 min", "120–149 min", "150+ min"]
    if len(movie_mins):
        bins = pd.cut(
            movie_mins,
            bins=[0, 59, 89, 119, 149, 10000],
            labels=movie_bucket_labels,
        ).value_counts()
        movie_duration_stats = {
            "mean": round(float(movie_mins.mean()), 1),
            "median": round(float(movie_mins.median()), 1),
            "min": int(movie_mins.min()),
            "max": int(movie_mins.max()),
            "p25": int(np.percentile(movie_mins, 25)),
            "p75": int(np.percentile(movie_mins, 75)),
            "buckets": {
                "labels": movie_bucket_labels,
                "counts": [int(bins.get(lbl, 0)) for lbl in movie_bucket_labels],
            },
        }
    else:
        movie_duration_stats = {
            "mean": 0.0,
            "median": 0.0,
            "min": 0,
            "max": 0,
            "p25": 0,
            "p75": 0,
            "buckets": {"labels": movie_bucket_labels, "counts": [0] * 5},
        }

    # TV Show seasons breakdown
    tv_season_labels = ["1 Season", "2 Seasons", "3 Seasons", "4 Seasons", "5+ Seasons"]
    if len(tv_df):
        seasons = tv_df["tv_seasons"].dropna().astype(int)
        season_counts = [
            int((seasons == 1).sum()),
            int((seasons == 2).sum()),
            int((seasons == 3).sum()),
            int((seasons == 4).sum()),
            int((seasons >= 5).sum()),
        ]
        tv_seasons_stats = {
            "max_seasons": int(seasons.max()),
            "single_season_pct": round((int((seasons == 1).sum()) / len(seasons)) * 100, 1),
            "labels": tv_season_labels,
            "counts": season_counts,
        }
    else:
        tv_seasons_stats = {
            "max_seasons": 0,
            "single_season_pct": 0.0,
            "labels": tv_season_labels,
            "counts": [0] * 5,
        }

    # Release-to-Netflix lag buckets
    valid_lags = filtered["release_lag_years"].dropna().astype(int)
    lag_labels = [
        "Pre-release (<0 yr)",
        "Same Year (0 yr)",
        "1–3 Years",
        "4–10 Years",
        "Classic (11+ Years)",
    ]
    if len(valid_lags):
        lag_counts = [
            int((valid_lags < 0).sum()),
            int((valid_lags == 0).sum()),
            int(((valid_lags >= 1) & (valid_lags <= 3)).sum()),
            int(((valid_lags >= 4) & (valid_lags <= 10)).sum()),
            int((valid_lags >= 11).sum()),
        ]
        median_lag = int(valid_lags.median())
    else:
        lag_counts = [0] * 5
        median_lag = 0

    release_lag = {
        "labels": lag_labels,
        "counts": lag_counts,
        "median_years": median_lag,
    }

    # Top Directors & Actors
    top_directors_vc = directors_exploded.value_counts().head(12)
    top_actors_vc = cast_exploded.value_counts().head(12)
    top_directors = [
        {"name": name, "count": int(cnt)} for name, cnt in top_directors_vc.items()
    ]
    top_actors = [
        {"name": name, "count": int(cnt)} for name, cnt in top_actors_vc.items()
    ]

    # Top Description Themes / Keywords
    top_keywords: list[dict[str, Any]] = []
    if total_titles >= 5:
        vec = CountVectorizer(
            stop_words="english",
            ngram_range=(1, 2),
            min_df=max(2, int(total_titles * 0.004)),
            max_features=200,
        )
        try:
            dtm = vec.fit_transform(filtered["description"].fillna(""))
            freqs = np.asarray(dtm.sum(axis=0)).ravel()
            terms = vec.get_feature_names_out()
            ranked = sorted(zip(terms, freqs), key=lambda x: x[1], reverse=True)[:18]
            top_keywords = [{"term": t, "count": int(c)} for t, c in ranked]
        except ValueError:
            top_keywords = []

    # Peak year added
    peak_added_year = None
    peak_added_count = 0
    if added_years:
        totals_by_added = {
            y: int(add_movies.get(y, 0) + add_tv.get(y, 0)) for y in added_years
        }
        peak_added_year = max(totals_by_added, key=totals_by_added.get)
        peak_added_count = totals_by_added[peak_added_year]

    # Peak release year
    peak_release_year = None
    peak_release_count = 0
    if total_titles:
        rel_vc = filtered["release_year"].value_counts()
        peak_release_year = int(rel_vc.index[0])
        peak_release_count = int(rel_vc.iloc[0])

    top_genre_name = top_genres["labels"][0] if top_genres["labels"] else "N/A"
    top_genre_count = top_genres["totals"][0] if top_genres["totals"] else 0
    top_country_name = top_countries["labels"][0] if top_countries["labels"] else "N/A"
    top_country_count = top_countries["totals"][0] if top_countries["totals"] else 0
    top_rating_vc = filtered["rating"].value_counts()
    top_rating_name = str(top_rating_vc.index[0]) if len(top_rating_vc) else "N/A"
    top_rating_count = int(top_rating_vc.iloc[0]) if len(top_rating_vc) else 0

    insights = [
        f"Catalog composition: {movies_count:,} Movies ({round(movies_count / total_titles * 100, 1) if total_titles else 0}%) vs {tv_count:,} TV Shows ({round(tv_count / total_titles * 100, 1) if total_titles else 0}%).",
        f"Top individual genre is {top_genre_name} ({top_genre_count:,} titles) across {genres_exploded.nunique()} distinct categories.",
        f"{top_country_name} leads production with {top_country_count:,} titles across {countries_exploded.nunique()} represented countries.",
        f"{top_rating_name} is the single most frequent rating ({top_rating_count:,} titles); Adults-tier content forms {audience_tiers['percentages'][0]}% of the selection.",
    ]
    if peak_added_year is not None:
        insights.append(
            f"Platform expansion peaked in {peak_added_year} with {peak_added_count:,} new additions; median lag from release to Netflix is {median_lag} year(s)."
        )
    if movie_duration_stats["median"]:
        insights.append(
            f"Median Movie runtime is {movie_duration_stats['median']} min (IQR {movie_duration_stats['p25']}–{movie_duration_stats['p75']} min), while {tv_seasons_stats['single_season_pct']}% of TV Shows have 1 Season."
        )

    kpis = {
        "total_titles": total_titles,
        "movies_count": movies_count,
        "tv_shows_count": tv_count,
        "movies_pct": round((movies_count / total_titles) * 100, 1) if total_titles else 0.0,
        "tv_shows_pct": round((tv_count / total_titles) * 100, 1) if total_titles else 0.0,
        "unique_countries": int(countries_exploded.nunique()),
        "unique_genres": int(genres_exploded.nunique()),
        "unique_directors": int(directors_exploded.nunique()),
        "min_release_year": int(filtered["release_year"].min()) if total_titles else None,
        "max_release_year": int(filtered["release_year"].max()) if total_titles else None,
        "peak_release_year": peak_release_year,
        "peak_release_count": peak_release_count,
        "peak_added_year": peak_added_year,
        "peak_added_count": peak_added_count,
        "median_movie_minutes": movie_duration_stats["median"],
        "single_season_tv_pct": tv_seasons_stats["single_season_pct"],
        "same_year_pct": (
            round((int((valid_lags == 0).sum()) / len(valid_lags)) * 100, 1)
            if len(valid_lags)
            else 0.0
        ),
    }

    return {
        "kpis": kpis,
        "type_split": {
            "labels": ["Movie", "TV Show"],
            "counts": [movies_count, tv_count],
        },
        "release_year_trend": release_year_trend,
        "year_added_trend": year_added_trend,
        "monthly_seasonality": monthly_seasonality,
        "top_genres": top_genres,
        "top_countries": top_countries,
        "ratings_breakdown": ratings_breakdown,
        "audience_tiers": audience_tiers,
        "movie_duration": movie_duration_stats,
        "tv_seasons": tv_seasons_stats,
        "release_lag": release_lag,
        "top_directors": top_directors,
        "top_actors": top_actors,
        "top_keywords": top_keywords,
        "insights": insights,
        "audit": audit or {},
    }


def _build_content_soup(row: pd.Series) -> str:
    """Create weighted metadata + description text for TF-IDF similarity."""
    genres = "" if row["listed_in"] == "Unknown" else str(row["listed_in"])
    director = "" if row["director"] == "Unknown" else str(row["director"])
    country = "" if row["country"] == "Unknown" else str(row["country"])
    cast_items = []
    if row["cast"] != "Unknown":
        cast_items = [c.strip() for c in str(row["cast"]).split(",")[:5] if c.strip()]
    cast_str = " ".join(cast_items)
    rating = "" if row["rating"] == "Unknown" else str(row["rating"])
    desc = str(row["description"])
    return " ".join(
        [
            genres, genres, genres,
            director, director,
            cast_str,
            country,
            rating,
            str(row["type"]),
            desc,
        ]
    )


@dataclass
class RecommendationMatch:
    show_id: str
    title: str
    content_type: str
    release_year: int
    rating: str
    audience_tier: str
    duration: str
    listed_in: str
    country: str
    director: str
    cast: str
    description: str
    score: float
    reasons: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "show_id": self.show_id,
            "title": self.title,
            "type": self.content_type,
            "release_year": self.release_year,
            "rating": self.rating,
            "audience_tier": self.audience_tier,
            "duration": self.duration,
            "listed_in": self.listed_in,
            "country": self.country,
            "director": self.director,
            "cast": self.cast,
            "description": self.description,
            "score": self.score,
            "reasons": self.reasons,
        }


class NetflixRecommender:
    """TF-IDF cosine-similarity content recommender for Netflix titles and free-text prompts."""

    def __init__(self, df: pd.DataFrame) -> None:
        self.df = df.reset_index(drop=True).copy()
        self.show_id_to_idx: dict[str, int] = {
            sid: idx for idx, sid in enumerate(self.df["show_id"])
        }
        soup = self.df.apply(_build_content_soup, axis=1)
        self.vectorizer = TfidfVectorizer(
            stop_words="english",
            ngram_range=(1, 2),
            min_df=2,
            max_features=25000,
        )
        self.tfidf_matrix = self.vectorizer.fit_transform(soup)

    def _row_to_match(
        self,
        row: pd.Series,
        score: float,
        reasons: list[str],
    ) -> dict[str, Any]:
        return RecommendationMatch(
            show_id=str(row["show_id"]),
            title=str(row["title"]),
            content_type=str(row["type"]),
            release_year=int(row["release_year"]),
            rating=str(row["rating"]),
            audience_tier=str(row["audience_tier"]),
            duration=str(row["duration"]),
            listed_in=str(row["listed_in"]),
            country=str(row["country"]),
            director=str(row["director"]),
            cast=str(row["cast"]),
            description=str(row["description"]),
            score=round(float(score) * 100, 1),
            reasons=reasons,
        ).to_dict()

    def _explain_pair(self, src: pd.Series, cand: pd.Series) -> list[str]:
        reasons: list[str] = []
        src_genres = {g.strip() for g in str(src["listed_in"]).split(",") if g.strip()}
        cand_genres = {g.strip() for g in str(cand["listed_in"]).split(",") if g.strip()}
        shared_genres = sorted(src_genres & cand_genres)
        if shared_genres:
            reasons.append("Genres: " + ", ".join(shared_genres[:3]))

        if src["director"] != "Unknown" and cand["director"] != "Unknown":
            src_dirs = {d.strip() for d in str(src["director"]).split(",")}
            cand_dirs = {d.strip() for d in str(cand["director"]).split(",")}
            shared_dirs = sorted(src_dirs & cand_dirs)
            if shared_dirs:
                reasons.append("Director: " + ", ".join(shared_dirs[:2]))

        if src["cast"] != "Unknown" and cand["cast"] != "Unknown":
            src_cast = {c.strip() for c in str(src["cast"]).split(",")}
            cand_cast = {c.strip() for c in str(cand["cast"]).split(",")}
            shared_cast = sorted(src_cast & cand_cast)
            if shared_cast:
                reasons.append("Cast: " + ", ".join(shared_cast[:2]))

        if not reasons:
            reasons.append("Thematic & synopsis match")
        return reasons

    def recommend_similar(
        self,
        show_id: str,
        top_n: int = 8,
        content_type: str | None = None,
    ) -> list[dict[str, Any]]:
        """Return the top-N most similar titles to ``show_id``."""
        if show_id not in self.show_id_to_idx:
            return []

        idx = self.show_id_to_idx[show_id]
        src_row = self.df.iloc[idx]
        src_norm_title = str(src_row["title"]).strip().lower()

        scores = linear_kernel(self.tfidf_matrix[idx], self.tfidf_matrix).ravel()
        ranked_indices = np.argsort(scores)[::-1]

        results: list[dict[str, Any]] = []
        for cand_idx in ranked_indices:
            if cand_idx == idx:
                continue
            cand_row = self.df.iloc[cand_idx]
            if str(cand_row["title"]).strip().lower() == src_norm_title:
                continue
            if content_type in ("Movie", "TV Show") and cand_row["type"] != content_type:
                continue
            reasons = self._explain_pair(src_row, cand_row)
            results.append(self._row_to_match(cand_row, scores[cand_idx], reasons))
            if len(results) >= top_n:
                break
        return results

    def recommend_by_query(
        self,
        query: str,
        top_n: int = 12,
        content_type: str | None = None,
        audience_tier: str | None = None,
    ) -> list[dict[str, Any]]:
        """Find Netflix titles matching a natural-language mood, genre, or keyword query."""
        cleaned_query = _clean_text_value(query)
        if not cleaned_query:
            return []

        q_vec = self.vectorizer.transform([cleaned_query])
        scores = linear_kernel(q_vec, self.tfidf_matrix).ravel()
        ranked_indices = np.argsort(scores)[::-1]

        query_tokens = [
            tok for tok in re.findall(r"[a-zA-Z0-9]+", cleaned_query.lower())
            if len(tok) > 2
        ]

        results: list[dict[str, Any]] = []
        for cand_idx in ranked_indices:
            score = float(scores[cand_idx])
            if score <= 0.0:
                break
            cand_row = self.df.iloc[cand_idx]
            if content_type in ("Movie", "TV Show") and cand_row["type"] != content_type:
                continue
            if audience_tier and audience_tier != "All" and cand_row["audience_tier"] != audience_tier:
                continue

            haystack = " ".join(
                [
                    str(cand_row["title"]),
                    str(cand_row["listed_in"]),
                    str(cand_row["director"]),
                    str(cand_row["cast"]),
                    str(cand_row["description"]),
                ]
            ).lower()
            matched_tokens = [t for t in query_tokens if t in haystack][:4]
            reasons = (
                ["Matched: " + ", ".join(matched_tokens)]
                if matched_tokens
                else ["Semantic TF-IDF match"]
            )
            results.append(self._row_to_match(cand_row, score, reasons))
            if len(results) >= top_n:
                break
        return results
