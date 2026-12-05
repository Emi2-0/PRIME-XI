import os
import sys
from pathlib import Path


def _director_date():
    if getattr(sys, "frozen", False):
        baza = Path(sys.executable).resolve().parent
        try:
            proba = baza / ".scriere_test"
            proba.touch()
            proba.unlink()
            return baza
        except OSError:
            alt = Path.home() / "PRIMEXI"
            alt.mkdir(parents=True, exist_ok=True)
            return alt
    return Path(__file__).resolve().parent


DATA_DIR = _director_date()
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))

DB_NAME = "fotbal_stats.db"
DB_PATH = DATA_DIR / DB_NAME

FISIER_LINKURI = "linkuri.txt"
CALE_LINKURI = DATA_DIR / FISIER_LINKURI

CACHE_POZE = DATA_DIR / "cache_poze"
CALE_DEBUG_HTML = DATA_DIR / "debug_page.html"

if getattr(sys, "frozen", False):
    _browsere = RESOURCE_DIR / "ms-playwright"
    if _browsere.exists():
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(_browsere)

COEFICIENT_IMPLICIT = 1.00

COEFICIENTI_CAMPIONAT = {
    "World Cup": 1.35,
    "EURO": 1.30,
    "Copa América": 1.25,
    "Finalissima": 1.22,
    "UEFA Champions League": 1.25,
    "UEFA Europa League": 1.12,
    "UEFA Conference League": 1.05,
    "Africa Cup of Nations": 1.12,
    "AFC Asian Cup": 1.08,
    "CONCACAF Gold Cup": 1.05,
    "UEFA Nations League": 1.12,
    "Confederations Cup": 1.15,
    "World Cup Qualification": 1.08,
    "EURO Qualification": 1.08,
    "Copa América Qualification": 1.05,
    "AFCON Qualification": 1.02,
    "AFC Asian Cup Qualification": 1.00,
    "CONCACAF Gold Cup Qualification": 1.00,
    "International Friendlies": 0.92,
    "Premier League": 1.20,
    "LaLiga": 1.18,
    "La Liga": 1.18,
    "Serie A": 1.16,
    "Bundesliga": 1.16,
    "Ligue 1": 1.15,
    "Liga Portugal": 1.00,
    "Liga NOS": 1.00,
    "Primeira Liga": 1.00,
    "SuperLiga Galp Energia": 1.00,
    "Eredivisie": 1.00,
    "Süper Lig": 1.00,
    "Super Lig": 1.00,
    "Jupiler Pro League": 1.00,
    "Championship": 1.00,
    "Scottish Premiership": 1.00,
    "Raiffeisen Super League": 1.00,
    "Ekstraklasa": 1.00,
    "Eliteserien": 1.00,
    "SuperSport HNL": 1.00,
    "Campeonato Brasileiro Série A": 0.90,
    "Major League Soccer": 0.88,
    "MLS": 0.88,
    "Liga AUF Clausura": 0.88,
    "Liga AUF Apertura": 0.88,
    "Liga Profesional": 0.88,
    "Liga MX": 0.88,
    "Saudi Pro League": 0.85,
    "Egyptian Premier League": 0.85,
    "J1 League": 0.85,
}

DIFICULTATE_CAMPIONAT = COEFICIENTI_CAMPIONAT

HEADERS_HTTP = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}