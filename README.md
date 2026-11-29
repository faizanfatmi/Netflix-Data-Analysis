# 🎬 Netflix Data Analysis & Django Web Platform

A complete Exploratory Data Analysis (EDA), Content-Based Recommendation Engine, and full-stack **Django** web application built on the Netflix Movies & TV Shows dataset (`netflix_titles.csv`, **8,807** titles).

---

## 📌 What's Included

### 1. Completed Data Analysis & ML Pipeline (`analytics_engine.py` + `Netflix_analysis.ipynb`)
- **Rigorous Data Auditing & Cleaning**:
  - Repairs the **3 shifted duration-in-rating anomalies** (`s5542`, `s5795`, `s5814` where `74 min`, `84 min`, `66 min` spilled into `rating`).
  - Normalizes **120** whitespace and non-breaking space (`\xa0`) text entries (including `Consequences\xa0`).
  - Flags **4 near-duplicate title groups** across casing/whitespace variants while preserving unique `show_id` records.
  - Parses `date_added` (`2008–2021`) into calendar & release-to-Netflix lag features, extracts numeric Movie runtimes & TV Show season counts, and classifies ratings into audience tiers (`Kids`, `Teens`, `Adults`, `Unrated / Unknown`).
- **Properly Exploded Multi-Value EDA**:
  - Splits comma-delimited `listed_in` (**42** unique genres) and `country` (**122** unique countries, excluding `'Unknown'` from country rankings).
  - Covers Movies vs. TV Shows mix, cleaned maturity ratings, release-year vs. `year_added` growth, monthly seasonality, Movie runtime & TV season distributions, top directors/actors, release lag, and NLP synopsis keyword extraction.
- **Content-Based Recommender (`NetflixRecommender`)**:
  - Weighted TF-IDF + cosine similarity over genres, directors, cast, countries, rating, type, and synopsis supporting both **seed-title similarity** and **free-text mood/plot queries**.

### 2. Interactive Django Website (`netflix_site/` + `catalog/`)
- **Overview Dashboard (`/`)**: Live filterable KPIs and 7 interactive **Chart.js** visualizations backed by `/api/analytics/`.
- **Catalog Explorer (`/explore/`)**: Searchable, multi-filter, paginated browser over all 8,807 SQLite-backed titles with filtered CSV export (`/api/export/`).
- **Title Detail Pages (`/title/<show_id>/`)**: Full credits, clickable metadata chips, release lag metrics, and live "More Like This" matches.
- **AI Recommender Studio (`/recommender/`)**: Autocomplete seed-title matcher + natural-language prompt recommender (`/api/recommend/`, `/api/titles/suggest/`).
- **Data Insights & Cleaning Audit (`/insights/`)**: Before-vs-after cleaning scorecard, prolific directors/cast charts, release lag, and synopsis themes.

---

## 📊 Key Visualizations (Notebook Output)

| Movies vs. TV Shows | Content Ratings (Cleaned) |
|---|---|
| ![Movies vs TV Shows](Movies%20vs%20Tv.png) | ![Most Common Ratings](Most%20common%20rating.png) |

| Top 12 Individual Genres | Top 12 Producing Countries |
|---|---|
| ![Common Genres](Common%20genres.png) | ![Top Countries](Top%20country.png) |

| Release Year Trend | Platform Additions & Seasonality |
|---|---|
| ![Year Wise Trend](Year%20wise%20trend.png) | ![Year Added and Seasonality](charts/year_added_and_seasonality.png) |

| Duration & Longevity | Top Creators |
|---|---|
| ![Duration Analysis](charts/duration_analysis.png) | ![Top Creators](charts/top_creators.png) |

---

## 📈 Key Insights

- **Catalog Mix**: **6,131 Movies (69.6%)** vs. **2,676 TV Shows (30.4%)** spanning original release years **1925–2021**.
- **Top Genres**: **International Movies (2,752)**, **Dramas (2,427)**, **Comedies (1,674)**, and **International TV Shows (1,351)** lead across 42 categories.
- **Top Countries**: **United States (3,690)**, **India (1,046)**, and **United Kingdom (806)** lead across 122 countries.
- **Maturity Ratings**: **TV-MA (3,207)** and **TV-14 (2,160)** dominate; **Adults-tier** content represents **45.5%** of the catalog.
- **Growth & Longevity**: Platform additions peaked in **2019 (2,016 titles added)** with **July** and **December** seasonal highs. Median Movie runtime is **98 min** (IQR **87–114 min**), and **67.0%** of TV Shows run for **1 Season**.

---

## 🚀 Quick Start

```bash
# 1. Create & activate virtual environment
python3 -m venv .venv
source .venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Initialize database & load cleaned dataset (8,807 titles)
python manage.py migrate
python manage.py load_netflix_data

# 4. Run test suite
python manage.py test

# 5. Start the Django website
python manage.py runserver
```

Then open **http://127.0.0.1:8000/** in your browser.

---

## 🛠️ Tech Stack

- **Data Science & ML**: Python, Pandas, NumPy, Matplotlib, Seaborn, scikit-learn (TF-IDF + Cosine Similarity), Jupyter
- **Web Framework & Frontend**: Django 6, SQLite, Chart.js (self-hosted), HTML/CSS/Vanilla JS
