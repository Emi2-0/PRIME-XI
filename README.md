if (Test-Path requierments.txt) { git mv requierments.txt requirements.txt }

@'
# PRIME-XI

A desktop football analytics and career-comparison application built in Python. **PRIME-XI** scrapes player statistics (club competitions, senior national team matches, individual and team trophies, and profile portraits) from Transfermarkt, stores them in a local SQLite database, computes a weighted performance score normalized by competition difficulty, and visualizes career trajectories through an interactive CustomTkinter and Matplotlib desktop interface.

---

## Key Features

- **Automated Multi-Page Scraping (`scraper.py`)**: Uses headless Chromium via **Playwright** with **playwright-stealth** and **BeautifulSoup4** to extract:
  - Club performance breakdowns per season and competition (excluding youth/reserve squads).
  - Senior international career statistics (World Cup, EURO, Copa América, Nations League, qualifiers, and friendlies, filtering out U15–U23/Olympic squads and unused bench appearances).
  - Career honors split into individual awards (`Trofee_ind`) and team trophies (`Trofee_ech`).
  - Player profile portrait URLs (`poza_url`) with asynchronous disk caching and circular avatar rendering (`imagini.py`).
- **Weighted Performance Analytics (`analytics.py` & `config.py`)**:
  - Calculates minutes per goal contribution (`Min/GA`), G+A per 90 minutes, estimated match rating, and a composite **Performance Score (`Scor`)** weighted by competition tier coefficients (e.g., World Cup `1.35`, EURO `1.30`, Champions League `1.25`, Premier League `1.20`).
  - Computes career totals, per-season averages, peak season identification, and G+A per 90 metrics.
- **Interactive Desktop GUI (`app.py` / `gui.py`)**:
  - **Dashboard / Player Profile**: KPI summary cards, season-by-season Goals & Assists bar chart, rating progression line chart, and sortable statistics table with season and competition filters.
  - **1v1 Comparison**: Side-by-side player comparison featuring age-curve or career-season progression charts, peak vs. career-average bar comparisons, and a full statistical breakdown table.
  - **General Leaderboard**: Cross-player season rankings searchable by player name and filterable by competition or season, paired with a Top 10 Seasons horizontal bar chart.
  - **Import & Administration**: Built-in `linkuri.txt` editor, non-blocking multi-threaded scraper runner with live console logs and progress bar, plus database cleanup tools.

---

## Preview

| Player Profile & Analytics | 1v1 Career Comparison |
| :---: | :---: |
| ![Player Profile Dashboard](screenshots/dashboard.png) | ![1v1 Player Comparison](screenshots/comparison.png) |

---

## Project Structure

```text
PRIME-XI/
├── main.py             # Application entry point (launches the CustomTkinter GUI)
├── app.py / gui.py     # Main GUI window, navigation sidebar, views, charts, and import runner
├── scraper.py          # Playwright (stealth) + BeautifulSoup scraper for stats, national team, trophies, and avatars
├── database.py         # SQLite schema creation, automatic migrations, CRUD queries, and player deletion
├── analytics.py        # Performance score formula, Min/GA calculation, and 1v1 comparative summaries
├── config.py           # Database paths, Playwright browser path handling, and competition difficulty coefficients
├── imagini.py          # Asynchronous image downloader, local disk cache, circular cropper, and fallback initials
├── tema.py             # Color palette and typography definitions for the UI
├── linkuri.txt         # Input list of Transfermarkt player profile URLs (one per line)
├── fotbal_stats.db     # SQLite database storing players and season-by-competition records
├── requirements.txt    # Python dependencies
└── screenshots/        # Application screenshots for documentation