import datetime
import inspect
import json
import os
import re
import time
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright
from playwright_stealth import Stealth
from database import salveaza_jucator_si_sezoane

try:
    from config import DATA_DIR, FISIER_LINKURI
except ImportError:
    DATA_DIR = os.path.dirname(os.path.abspath(__file__))
    FISIER_LINKURI = os.path.join(DATA_DIR, "linkuri.txt")


def _formateaza_sezon(season_str, an_final=False):
    s = str(season_str).strip()
    if re.match(r"^\d{2}/\d{2}$", s):
        return s
    m_lung = re.match(r"^(?:19|20)(\d{2})/(?:19|20)?(\d{2})$", s)
    if m_lung:
        return f"{m_lung.group(1)}/{m_lung.group(2)}"
    if s.isdigit() and len(s) == 4:
        an = int(s) % 100
        if an_final:
            an1 = (an - 1) % 100
            return f"{an1:02d}/{an:02d}"
        an2 = (an + 1) % 100
        return f"{an:02d}/{an2:02d}"
    return s


def _sezon_din_data(data_str):
    if not data_str:
        return None
    s = str(data_str).strip()

    m_eu_lung = re.search(r"\b(\d{1,2})[./](\d{1,2})[./]((?:19|20)\d{2})\b", s)
    if m_eu_lung:
        p1, p2, an = int(m_eu_lung.group(1)), int(m_eu_lung.group(2)), int(m_eu_lung.group(3))
        luna = p2 if p2 <= 12 else p1
        an_start = an if luna >= 7 else an - 1
        return f"{an_start % 100:02d}/{(an_start + 1) % 100:02d}"

    m_eu_scurt = re.search(r"\b(\d{1,2})[./](\d{1,2})[./](\d{2})\b", s)
    if m_eu_scurt:
        p1, p2, yy = int(m_eu_scurt.group(1)), int(m_eu_scurt.group(2)), int(m_eu_scurt.group(3))
        luna = p2 if p2 <= 12 else p1
        an = 2000 + yy if yy < 50 else 1900 + yy
        an_start = an if luna >= 7 else an - 1
        return f"{an_start % 100:02d}/{(an_start + 1) % 100:02d}"

    m_iso = re.search(r"\b((?:19|20)\d{2})-(\d{1,2})-(\d{1,2})\b", s)
    if m_iso:
        an, luna = int(m_iso.group(1)), int(m_iso.group(2))
        an_start = an if luna >= 7 else an - 1
        return f"{an_start % 100:02d}/{(an_start + 1) % 100:02d}"

    m_us = re.search(r"\b([A-Za-z]{3,9})\s+(\d{1,2}),\s*((?:19|20)\d{2})\b", s)
    if m_us:
        for fmt in ("%b %d, %Y", "%B %d, %Y"):
            try:
                dt = datetime.datetime.strptime(m_us.group(0), fmt)
                an_start = dt.year if dt.month >= 7 else dt.year - 1
                return f"{an_start % 100:02d}/{(an_start + 1) % 100:02d}"
            except ValueError:
                continue

    return None


def _normalizeaza_competitie_nationala(nume_comp):
    if not nume_comp:
        return None
    c = " ".join(nume_comp.split()).strip()
    c_low = c.lower()

    if re.search(r"\b(u15|u16|u17|u18|u19|u20|u21|u23|olympic|youth)\b", c_low):
        return None

    este_calificare = any(
        k in c_low for k in ["qualification", "qualifikation", "qualifiers", "preliminary", "play-off", "playoff"]
    )

    if "friendly" in c_low or "friendlies" in c_low or "freundschaftsspiele" in c_low:
        return "International Friendlies"

    if "world cup" in c_low or "weltmeisterschaft" in c_low:
        return "World Cup Qualification" if este_calificare else "World Cup"

    if "copa américa" in c_low or "copa america" in c_low:
        return "Copa América Qualification" if este_calificare else "Copa América"

    if re.search(r"\beuro\b|\beuropameisterschaft\b", c_low):
        return "EURO Qualification" if este_calificare else "EURO"

    if "nations league" in c_low:
        return "UEFA Nations League"

    if "africa cup" in c_low or "afcon" in c_low:
        return "AFCON Qualification" if este_calificare else "Africa Cup of Nations"

    if "asian cup" in c_low:
        return "AFC Asian Cup Qualification" if este_calificare else "AFC Asian Cup"

    if "gold cup" in c_low:
        return "CONCACAF Gold Cup Qualification" if este_calificare else "CONCACAF Gold Cup"

    if "confederations cup" in c_low:
        return "Confederations Cup"

    if "conmebol-uefa" in c_low or "finalissima" in c_low:
        return "Finalissima"

    return c


def _parseaza_int(val):
    if not val:
        return 0
    curat = re.sub(r"[^\d]", "", str(val))
    return int(curat) if curat else 0


def _extrage_id_si_slug(url):
    url_curat = url.strip().split("?")[0].split("#")[0]
    m_tm = re.search(r"transfermarkt\.[a-z.]+/(?:([^/]+)/)?[^/]+/spieler/(\d+)", url_curat)
    if m_tm:
        slug = m_tm.group(1) or "player"
        return slug, m_tm.group(2)

    m_api = re.search(r"/players/(\d+)", url_curat)
    if m_api:
        return "player", m_api.group(1)

    return None, None


def _este_echipa_juniori_sau_rezerve(nume_echipa, nume_competitie):
    echipa_low = nume_echipa.lower().strip()
    comp_low = nume_competitie.lower().strip()

    comp_interzise = [
        "youth", "u17", "u18", "u19", "u20", "u21", "u23",
        "junior", "primavera", "juvenil", "reserve", "premier league 2",
        "primera federación", "segunda federación", "3. liga", "uefa youth league"
    ]
    if any(c in comp_low for c in comp_interzise):
        return True

    pattern_echipa = r"(\bu17\b|\bu18\b|\bu19\b|\bu20\b|\bu21\b|\bu23\b|\byouth\b|\bjuvenil\b|\bprimavera\b|\bcastilla\b|\batlètic\b|\bii\b|\bb\b|\breserves\b|\bolympic\b)"
    if re.search(pattern_echipa, echipa_low):
        return True

    return False


def _este_echipa_nationala_tineret(nume_echipa):
    if not nume_echipa:
        return True
    return bool(re.search(r"(\bu15\b|\bu16\b|\bu17\b|\bu18\b|\bu19\b|\bu20\b|\bu21\b|\bu23\b|\bolympic\b|\byouth\b|\bb\b|\bii\b)", nume_echipa.lower()))


def _este_trofeu_individual(titlu):
    t = titlu.lower()
    cuvinte_individuale = [
        "ballon d'or", "best fifa", "fifa world player", "golden boot",
        "golden shoe", "golden boy", "golden ball", "silver ball", "bronze ball",
        "uefa best player", "player of the tournament", "player of the competition",
        "young player", "best young player", "best player", "most valuable player",
        "mvp", "playmaker of the season", "puskás", "puskas",
        "gerd müller", "gerd muller", "torjägerkanone", "torjagerkanone",
        "laureus", "pichichi", "top goal scorer", "top scorer",
        "player of the season", "footballer of the year",
        "player of the year", "onze d'or", "kopa trophy", "trophée kopa"
    ]
    return any(c in t for c in cuvinte_individuale)


def _este_trofeu_ignorat(titlu):
    t = titlu.lower()
    if _este_trofeu_individual(t):
        return any(m in t for m in ["player of the month", "of the month", "man of the match"])

    termeni_ignorati = [
        "player of the month", "of the month", "man of the match",
        "team of the season", "squad of the season", "team of the year",
        "participant", "runner-up", "runner up", "second place",
        "2nd place", "third place", "3rd place", "u15", "u16", "u17", "u18",
        "u19", "u20", "u21", "u23", "youth", "reserve"
    ]
    return any(term in t for term in termeni_ignorati)


def _salveaza_debug_html(html_content, nume_fisier="debug_page.html", log=print):
    cale_debug = os.path.join(DATA_DIR, nume_fisier)
    try:
        with open(cale_debug, "w", encoding="utf-8") as f:
            f.write(html_content or "")
        log(f"  [DEBUG HTML] HTML salvat in '{cale_debug}'.")
    except OSError as exc:
        log(f"  [DEBUG HTML] Eroare la salvare: {exc}")


def _accepta_cookies(page):
    pattern_buton = re.compile(
        r"accept|agree|consent|continue|akzeptieren|einverstanden|acceptă|alles",
        re.IGNORECASE
    )
    selectori_iframe = [
        'iframe[id^="sp_message_iframe"]',
        'iframe[id^="sp_message_"]',
        'iframe[src*="privacy"]',
        'iframe[title*="consent" i]',
        'iframe[title*="cookie" i]',
    ]
    for sel in selectori_iframe:
        try:
            iframe_loc = page.locator(sel)
            if iframe_loc.count() > 0:
                frame = page.frame_locator(sel).first
                btn = frame.get_by_role("button", name=pattern_buton).first
                if btn.is_visible(timeout=2000):
                    btn.click(timeout=2000)
                    page.wait_for_timeout(800)
                    return True
        except Exception:
            continue

    selectori_pagina = [
        "#onetrust-accept-btn-handler",
        "button[id*='accept' i]",
        "button[class*='accept' i]",
    ]
    for sel in selectori_pagina:
        try:
            btn = page.locator(sel).first
            if btn.is_visible(timeout=1000):
                btn.click(timeout=1500)
                page.wait_for_timeout(800)
                return True
        except Exception:
            continue

    return False


def _extrage_html_complet(page):
    try:
        return page.evaluate("""() => {
            const cloneWithShadow = (node) => {
                const clone = node.cloneNode(false);
                if (node.shadowRoot) {
                    const wrapper = document.createElement('div');
                    wrapper.setAttribute('data-shadow-root', 'true');
                    for (const child of node.shadowRoot.childNodes) {
                        wrapper.appendChild(cloneWithShadow(child));
                    }
                    clone.appendChild(wrapper);
                }
                for (const child of node.childNodes) {
                    clone.appendChild(cloneWithShadow(child));
                }
                return clone;
            };
            const hasShadow = Array.from(document.querySelectorAll('*')).some(el => el.shadowRoot);
            if (!hasShadow) {
                return document.documentElement.outerHTML;
            }
            return cloneWithShadow(document.documentElement).outerHTML;
        }""")
    except Exception:
        return page.content()


def _incarca_pagina(page, url, stop_event=None):
    selectori_tabel = (
        "div[role='table'], tm-player-performance-table-new, table.items, "
        "div.responsive-table table, div.grid-view table, table.auflistung, "
        "tm-table, div.box table, table"
    )
    for incercare in range(3):
        if stop_event and stop_event.is_set():
            return None
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=35000)
            page.wait_for_timeout(1500)

            if "just a moment" in page.title().lower():
                page.wait_for_timeout(5000)

            _accepta_cookies(page)

            try:
                page.wait_for_load_state("networkidle", timeout=8000)
            except Exception:
                pass

            try:
                page.evaluate("""async () => {
                    window.scrollTo(0, document.body.scrollHeight / 2);
                    await new Promise(r => setTimeout(r, 400));
                    window.scrollTo(0, document.body.scrollHeight);
                    await new Promise(r => setTimeout(r, 400));
                    window.scrollTo(0, 0);
                }""")
            except Exception:
                pass

            try:
                page.wait_for_selector(selectori_tabel, state="attached", timeout=10000)
            except Exception:
                pass

            page.wait_for_timeout(800)
            return _extrage_html_complet(page)
        except Exception:
            time.sleep(2 * (incercare + 1))
    return None


def _extrage_nume_jucator(soup, slug="player"):
    candidati = []

    h1_header = soup.select_one("h1.data-header__headline-wrapper")
    if h1_header:
        clona = BeautifulSoup(str(h1_header), "html.parser")
        for span in clona.select("span.data-header__shirt-number"):
            span.decompose()
        candidati.append(" ".join(clona.get_text().split()))

    og_title = soup.select_one("meta[property='og:title']")
    if og_title and og_title.get("content"):
        candidati.append(og_title["content"].split(" - ")[0].split("|")[0].strip())

    img_profil = soup.select_one("img.data-header__profile-image")
    if img_profil:
        candidati.append((img_profil.get("alt") or img_profil.get("title") or "").strip())

    if soup.title and soup.title.string:
        candidati.append(soup.title.string.split(" - ")[0].split("|")[0].strip())

    for h1 in soup.select("h1"):
        candidati.append(" ".join(h1.get_text().split()))

    if slug and slug != "player":
        candidati.append(slug.replace("-", " ").title())

    termeni_blocati = ["just a moment", "cookie", "privacy", "transfermarkt", "attention required", "access denied"]
    for nume in candidati:
        nume_curat = re.sub(r"^#\d+\s*", "", nume or "").strip()
        if len(nume_curat) >= 2 and not any(b in nume_curat.lower() for b in termeni_blocati):
            return nume_curat

    return None


def _extrage_poza_jucator(soup):
    img = soup.select_one("img.data-header__profile-image")
    if img:
        for attr in ("src", "data-src"):
            val = (img.get(attr) or "").strip()
            if val.startswith("http") and "default.jpg" not in val:
                return val
        srcset = (img.get("srcset") or "").strip()
        if srcset:
            primul = srcset.split(",")[0].strip().split(" ")[0]
            if primul.startswith("http"):
                return primul

    og_img = soup.select_one("meta[property='og:image']")
    if og_img and og_img.get("content"):
        url_og = og_img["content"].strip()
        if url_og.startswith("http") and "tm_logo" not in url_og.lower():
            return url_og

    return None


def _extrage_containere_unic(radacina, selectori, exclude_class=None):
    rezultate = []
    vazute = set()
    for sel in selectori:
        for elem in radacina.select(sel):
            if exclude_class and exclude_class in (elem.get("class") or []):
                continue
            if id(elem) not in vazute:
                vazute.add(id(elem))
                rezultate.append(elem)
    return rezultate


def _extrage_randuri_si_celule(container):
    if container.name == "table":
        randuri_raw = []
        tbodies = container.find_all("tbody", recursive=False)
        if tbodies:
            for tb in tbodies:
                randuri_raw.extend(tb.find_all("tr", recursive=False))
        else:
            for tr in container.find_all("tr", recursive=False):
                if not tr.find_parent(["thead", "tfoot"]):
                    randuri_raw.append(tr)

        if not randuri_raw:
            for tr in container.find_all("tr"):
                if not tr.find_parent(["thead", "tfoot"]):
                    randuri_raw.append(tr)

        return [(tr, tr.find_all("td", recursive=False) or tr.find_all("td")) for tr in randuri_raw]

    randuri_grid = container.select("div[role='rowgroup'] div[role='row'], div[role='row']")
    if not randuri_grid:
        randuri_grid = [
            r for r in container.select("div.grid-row")
            if "grid-row--dark" not in (r.get("class") or [])
        ]

    rezultat = []
    vazute = set()
    for r in randuri_grid:
        if id(r) in vazute:
            continue
        vazute.add(id(r))
        celule = r.find_all(recursive=False)
        rezultat.append((r, celule))
    return rezultat


def _detecteaza_indici_coloane(container):
    celule_header = []
    if container.name == "table":
        thead = container.find("thead")
        if thead:
            rand_header = thead.find("tr")
            if rand_header:
                celule_header = rand_header.find_all(["th", "td"], recursive=False)
    else:
        header_row = container.select_one("div.grid-row--dark, div[role='rowgroup'] div[role='row']")
        if header_row and header_row.find_all("button"):
            celule_header = header_row.find_all(recursive=False)

    if not celule_header:
        return {}

    indici = {}
    col_idx = 0
    for cel in celule_header:
        span = int(cel.get("colspan", 1)) if str(cel.get("colspan", "1")).isdigit() else 1
        fragmente = [cel.get_text(" ", strip=True), cel.get("title", "")]
        for elem in cel.find_all(True):
            fragmente.append(elem.get("title", ""))
            fragmente.append(elem.get("alt", ""))
            fragmente.extend(elem.get("class", []))
        desc = " ".join(fragmente).lower()

        if "sezon" not in indici and any(k in desc for k in ["season", "saison", "sezon"]):
            indici["sezon"] = col_idx
        elif "data" not in indici and any(k in desc for k in ["date", "datum", "data"]):
            indici["data"] = col_idx
        elif "competitie" not in indici and any(k in desc for k in ["competition", "wettbewerb", "competitie"]):
            indici["competitie"] = col_idx
        elif "club" not in indici and any(k in desc for k in ["club", "verein", "echipa"]):
            indici["club"] = col_idx
        elif "meciuri" not in indici and any(k in desc for k in ["appearances", "matches", "einsätze", "aufstellung", "apps"]):
            indici["meciuri"] = col_idx
        elif "goluri" not in indici and any(k in desc for k in ["goals", "tore", "icon-tor"]) and "per goal" not in desc and "own" not in desc and "penalty" not in desc:
            indici["goluri"] = col_idx
        elif "assisturi" not in indici and any(k in desc for k in ["assists", "vorlagen", "icon-vorlage"]):
            indici["assisturi"] = col_idx
        elif "minute" not in indici and (
            any(k in desc for k in ["minutes played", "spielminuten", "einsatzminuten"])
            or ("minutes" in desc and "per" not in desc and "pro" not in desc)
        ):
            indici["minute"] = col_idx

        col_idx += span

    return indici


def _colecteaza_harta_cluburi(html_content):
    harta = {}
    if not html_content:
        return harta

    soup = BeautifulSoup(html_content, "html.parser")
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if "/leistungsdatendetails/" in href:
            continue
        m = re.search(r"/verein/(\d+)", href)
        if not m:
            continue
        vid = m.group(1)
        img = a.find("img")
        nume_img = (img.get("title") or img.get("alt") or "").strip() if img else ""
        nume = (a.get("title") or "").strip() or nume_img
        if not nume:
            txt = " ".join(a.get_text().split())
            if txt and not txt.isdigit():
                nume = txt
        if nume and vid not in harta:
            harta[vid] = nume
    return harta


def _extrage_competitie_si_echipa(celule, club_map=None):
    campionat = "Necunoscut"
    echipa = "Necunoscut"
    club_id_gasit = None

    for cel in celule[1:5]:
        linkuri = ([cel] if cel.name == "a" else []) + cel.find_all("a")
        img = cel.find("img")
        titlu_img = (img.get("title") or img.get("alt") or "").strip() if img else ""

        for link in linkuri:
            href = link.get("href", "")
            img_link = link.find("img")
            titlu_img_link = (img_link.get("title") or img_link.get("alt") or "").strip() if img_link else ""
            titlu_gasit = (link.get("title") or "").strip() or titlu_img_link or titlu_img
            txt_link = " ".join(link.get_text().split())

            if "/leistungsdatendetails/" not in href and ("/wettbewerb/" in href or "/pokalwettbewerb/" in href):
                campionat = titlu_gasit or txt_link or campionat
            if "/verein/" in href:
                m_vid = re.search(r"/verein/(\d+)", href)
                if m_vid:
                    club_id_gasit = m_vid.group(1)
                if "/leistungsdatendetails/" not in href:
                    nume_candidat = titlu_gasit or (txt_link if not txt_link.isdigit() else "")
                    if nume_candidat:
                        echipa = nume_candidat

        if not linkuri and titlu_img and campionat == "Necunoscut":
            campionat = titlu_img

    if echipa == "Necunoscut" and club_id_gasit:
        if club_map and club_id_gasit in club_map:
            echipa = club_map[club_id_gasit]
        else:
            echipa = f"Club #{club_id_gasit}"

    return campionat, echipa


def _extrage_sezon_din_text(txt):
    if not txt or re.search(r"\b\d{2}\.\d{2}\.(?:19|20)\d{2}\b", txt):
        return ""
    m = re.search(r"\b((?:19|20)\d{2}/(?:19|20)?\d{2}|\d{2}/\d{2}|(?:19|20)\d{2})\b", txt)
    return m.group(1) if m else ""


def _parseaza_trofee(html_erfolge):
    trofee_map = {}
    if not html_erfolge:
        return trofee_map

    soup = BeautifulSoup(html_erfolge, "html.parser")
    tabele_candidate = [
        tbl for tbl in soup.select("table.auflistung")
        if not tbl.find_parent("table")
    ]
    if not tabele_candidate:
        tabele_candidate = soup.select("div[role='table']")

    tabele_vazute = set()
    trofee_vazute = set()

    for tabel in tabele_candidate:
        if id(tabel) in tabele_vazute:
            continue
        tabele_vazute.add(id(tabel))

        cutie = tabel.find_parent("div", class_="box")
        if not cutie:
            continue

        header = cutie.select_one("h2, h3, .content-box-headline")
        if not header:
            continue

        titlu = re.sub(r"^\d+x\s*", "", header.get_text(" ", strip=True), flags=re.IGNORECASE).strip()
        titlu_normalizat = " ".join(titlu.lower().split())

        if not titlu_normalizat or _este_trofeu_ignorat(titlu_normalizat):
            continue

        este_ind_header = _este_trofeu_individual(titlu_normalizat)

        for tr, celule in _extrage_randuri_si_celule(tabel):
            if tabel.name == "table" and tr.find_parent("table") != tabel:
                continue
            if not celule:
                continue

            sezon_raw = ""
            text_rand = " ".join(c.get_text(" ", strip=True) for c in celule)
            for cel in celule:
                sezon_raw = _extrage_sezon_din_text(cel.get_text(" ", strip=True))
                if sezon_raw:
                    break

            if not sezon_raw:
                continue

            sezon_fmt = _formateaza_sezon(sezon_raw, an_final=True)
            cheie_trofeu = (titlu_normalizat, sezon_fmt, text_rand.lower())
            if cheie_trofeu in trofee_vazute:
                continue
            trofee_vazute.add(cheie_trofeu)

            este_ind = este_ind_header or _este_trofeu_individual(text_rand)

            if sezon_fmt not in trofee_map:
                trofee_map[sezon_fmt] = {"ind": 0, "ech": 0}

            if este_ind:
                trofee_map[sezon_fmt]["ind"] += 1
            else:
                trofee_map[sezon_fmt]["ech"] += 1

    return trofee_map


def _detecteaza_nationala_senior(html_nat):
    if not html_nat:
        return None, None

    m = re.search(r"window\.nationalTeamsListData\s*=\s*JSON\.parse\('([^']+)'\)", html_nat)
    if m:
        try:
            raw_json = bytes(m.group(1), "utf-8").decode("unicode_escape")
            echipe = json.loads(raw_json)
            for vid, nume in echipe.items():
                if not _este_echipa_nationala_tineret(nume):
                    return str(vid), nume.strip()
        except Exception:
            pass

    soup = BeautifulSoup(html_nat, "html.parser")
    input_verein = soup.select_one("input#js-nationalteam-verein-value, input[name='verein']")
    select_btn = soup.select_one("tm-select-box[name='verein'] button span")
    if input_verein and select_btn:
        vid = (input_verein.get("value") or "").strip()
        nume = " ".join(select_btn.get_text().split())
        if vid and nume and not _este_echipa_nationala_tineret(nume):
            return vid, nume

    for a in soup.select("header.data-header a[href*='/verein/']"):
        m_vid = re.search(r"/verein/(\d+)", a.get("href", ""))
        nume = (a.get("title") or a.get_text(" ", strip=True)).strip()
        if m_vid and nume and not _este_echipa_nationala_tineret(nume):
            return m_vid.group(1), nume

    return None, None


def _nationala_selectata_curent(soup):
    inp = soup.select_one("input#js-nationalteam-verein-value, input[name='verein']")
    if inp and inp.get("value"):
        return str(inp["value"]).strip()
    return None


def _parseaza_nationala(html_nat, nume_nationala_fortat=None, log=print):
    if not html_nat:
        return {}

    soup = BeautifulSoup(html_nat, "html.parser")
    sezoane_nat = {}

    _, nume_detectat = _detecteaza_nationala_senior(html_nat)
    nume_nationala = nume_nationala_fortat or nume_detectat or "Echipa Națională"

    if _este_echipa_nationala_tineret(nume_nationala):
        return {}

    comp_widget = soup.select_one(
        "tm-player-performance-table-new[data-type='matchPerformanceByNationalteamCompetition']"
    )
    radacina = comp_widget if comp_widget else soup

    for rowgroup in radacina.select("div[role='rowgroup']"):
        competitie_curenta = None
        for child in rowgroup.find_all(recursive=False):
            role = child.get("role")

            if role != "row":
                link_comp = child.select_one("a[href*='/pokalwettbewerb/'], a[href*='/wettbewerb/']")
                if link_comp:
                    comp_raw = " ".join(link_comp.get_text(" ", strip=True).split())
                    competitie_curenta = _normalizeaza_competitie_nationala(comp_raw)
                continue

            if not competitie_curenta:
                continue

            row_cls = child.get("class") or []
            if "grid-row--absent" in row_cls or "grid-row--injured" in row_cls:
                continue

            celule = child.find_all(recursive=False)
            if len(celule) < 13:
                continue

            text_celule = [c.get_text(" ", strip=True) for c in celule]

            sezon_an = _sezon_din_data(text_celule[1])
            if not sezon_an:
                for txt in text_celule[:4]:
                    sezon_an = _sezon_din_data(txt)
                    if sezon_an:
                        break
            if not sezon_an:
                continue

            echipa_rand = nume_nationala
            link_echipa = celule[3].select_one("a[title]")
            if link_echipa and link_echipa.get("title"):
                echipa_rand = link_echipa["title"].strip()
            if _este_echipa_nationala_tineret(echipa_rand):
                continue

            minute = 0
            for txt in reversed(text_celule[6:]):
                m_min = re.search(r"\b(\d{1,3})\s*'", txt)
                if m_min:
                    minute = int(m_min.group(1))
                    break
            if minute == 0:
                continue

            goluri = _parseaza_int(text_celule[7])
            assisturi = _parseaza_int(text_celule[8])

            cheie = (sezon_an, echipa_rand, competitie_curenta)
            if cheie not in sezoane_nat:
                sezoane_nat[cheie] = {
                    "sezon_an": sezon_an,
                    "echipa": echipa_rand,
                    "campionat": competitie_curenta,
                    "meciuri_liga": 0,
                    "meciuri": 0,
                    "goluri": 0,
                    "assisturi": 0,
                    "minute": 0,
                }

            sezoane_nat[cheie]["meciuri"] += 1
            sezoane_nat[cheie]["goluri"] += goluri
            sezoane_nat[cheie]["assisturi"] += assisturi
            sezoane_nat[cheie]["minute"] += minute

    if not sezoane_nat:
        for tabel in soup.select("table"):
            cls = tabel.get("class") or []
            if "items" in cls or "auflistung" in cls:
                continue

            competitie_curenta = None
            for tr in tabel.select("tr"):
                if tr.find_parent(["thead", "tfoot"]):
                    continue
                tr_cls = tr.get("class") or []
                celule = tr.find_all("td", recursive=False)
                if "bg_blau_20" in tr_cls or (len(celule) == 1 and celule[0].get("colspan")):
                    comp_raw = " ".join(tr.get_text(" ", strip=True).split())
                    competitie_curenta = _normalizeaza_competitie_nationala(comp_raw)
                    continue

                if not competitie_curenta or len(celule) < 7:
                    continue

                text_celule = [c.get_text(" ", strip=True) for c in celule]
                sezon_an = None
                idx_data = None
                for idx, txt in enumerate(text_celule):
                    s_gasit = _sezon_din_data(txt)
                    if s_gasit:
                        sezon_an = s_gasit
                        idx_data = idx
                        break
                if not sezon_an:
                    continue

                minute = 0
                for txt in reversed(text_celule[idx_data + 1:]):
                    m_min = re.search(r"(\d{1,3})\s*'", txt)
                    if m_min:
                        minute = int(m_min.group(1))
                        break
                if minute == 0:
                    continue

                idx_scor = next(
                    (i for i in range(idx_data + 1, len(text_celule)) if re.search(r"\b\d+:\d+\b", text_celule[i])),
                    None,
                )
                goluri = 0
                assisturi = 0
                if idx_scor is not None:
                    dupa_scor = text_celule[idx_scor + 1:]
                    start = 1 if (dupa_scor and re.match(r"^[A-Za-z]{1,4}$", dupa_scor[0].strip())) else 0
                    if start < len(dupa_scor):
                        goluri = _parseaza_int(dupa_scor[start])
                    if start + 1 < len(dupa_scor):
                        assisturi = _parseaza_int(dupa_scor[start + 1])

                cheie = (sezon_an, nume_nationala, competitie_curenta)
                if cheie not in sezoane_nat:
                    sezoane_nat[cheie] = {
                        "sezon_an": sezon_an,
                        "echipa": nume_nationala,
                        "campionat": competitie_curenta,
                        "meciuri_liga": 0,
                        "meciuri": 0,
                        "goluri": 0,
                        "assisturi": 0,
                        "minute": 0,
                    }
                sezoane_nat[cheie]["meciuri"] += 1
                sezoane_nat[cheie]["goluri"] += goluri
                sezoane_nat[cheie]["assisturi"] += assisturi
                sezoane_nat[cheie]["minute"] += minute

    return sezoane_nat


def _parseaza_statistici(html_stats, club_map=None, slug="player", log=print):
    soup = BeautifulSoup(html_stats, "html.parser")

    nume_jucator = _extrage_nume_jucator(soup, slug=slug)
    poza_url = _extrage_poza_jucator(soup)

    an_nastere = None
    span_nastere = soup.select_one("span[itemprop='birthDate']")
    if span_nastere:
        m_an = re.search(r"((?:19|20)\d{2})", span_nastere.get_text())
        if m_an:
            an_nastere = int(m_an.group(1))
    if an_nastere is None:
        info_header = soup.select_one("div.data-header__info-box")
        if info_header:
            m_an = re.search(r"\b((?:19|20)\d{2})\b", info_header.get_text(" ", strip=True))
            if m_an:
                an_nastere = int(m_an.group(1))

    containere = _extrage_containere_unic(
        soup,
        [
            "tm-player-performance-table-new div[role='table']",
            "div[role='table']",
            "div.responsive-table table",
            "div.grid-view table",
            "tm-table table",
            "table.items",
            "div.box table",
            "table",
        ],
        exclude_class="auflistung",
    )

    sezoane_grupate = {}
    randuri_cu_sezon = 0

    for cont in containere:
        indici = _detecteaza_indici_coloane(cont)
        idx_sezon = indici.get("sezon", 0)

        for _, celule in _extrage_randuri_si_celule(cont):
            if len(celule) < 6:
                continue

            text_celule = [c.get_text(" ", strip=True) for c in celule]
            sezon_cell = text_celule[idx_sezon] if idx_sezon < len(text_celule) else text_celule[0]
            if not sezon_cell or any(k in sezon_cell.lower() for k in ["total", "gesamt", "season"]):
                continue

            sezon_raw = _extrage_sezon_din_text(sezon_cell)
            if not sezon_raw:
                continue

            randuri_cu_sezon += 1
            sezon_an = _formateaza_sezon(sezon_raw)
            campionat, echipa = _extrage_competitie_si_echipa(celule, club_map=club_map)

            if _este_echipa_juniori_sau_rezerve(echipa, campionat):
                continue

            if "meciuri" in indici and indici["meciuri"] < len(celule):
                meciuri = _parseaza_int(text_celule[indici["meciuri"]])
                if meciuri == 0:
                    continue
                goluri = _parseaza_int(text_celule[indici["goluri"]]) if "goluri" in indici and indici["goluri"] < len(celule) else 0
                assisturi = _parseaza_int(text_celule[indici["assisturi"]]) if "assisturi" in indici and indici["assisturi"] < len(celule) else 0
                if "minute" in indici and indici["minute"] < len(celule):
                    minute = _parseaza_int(text_celule[indici["minute"]]) or (meciuri * 75)
                else:
                    minute = _parseaza_int(text_celule[-1]) or (meciuri * 75)
            else:
                valori_numerice = []
                for txt in text_celule[4:]:
                    if txt == "-":
                        valori_numerice.append(0)
                    elif re.match(r"^\d+[.,]\d{2}$", txt):
                        continue
                    elif re.match(r"^[\d.,']+$", txt):
                        valori_numerice.append(_parseaza_int(txt))

                if len(valori_numerice) < 3:
                    continue

                meciuri = valori_numerice[0]
                if meciuri == 0:
                    continue

                goluri = valori_numerice[1]
                assisturi = valori_numerice[2]
                minute = (valori_numerice[-1] if len(valori_numerice) >= 4 else 0) or (meciuri * 75)

            cheie = (sezon_an, echipa, campionat)
            if cheie not in sezoane_grupate:
                sezoane_grupate[cheie] = {
                    "sezon_an": sezon_an,
                    "echipa": echipa,
                    "campionat": campionat,
                    "meciuri_liga": 0,
                    "meciuri": 0,
                    "goluri": 0,
                    "assisturi": 0,
                    "minute": 0,
                }

            sezoane_grupate[cheie]["meciuri"] += meciuri
            sezoane_grupate[cheie]["goluri"] += goluri
            sezoane_grupate[cheie]["assisturi"] += assisturi
            sezoane_grupate[cheie]["minute"] += minute

    if randuri_cu_sezon == 0 or not nume_jucator:
        titlu_pag = soup.title.string.strip() if soup.title and soup.title.string else "Fara titlu"
        log(f"  [DEBUG] Nu am gasit date valide (titlu: {titlu_pag}).")
        _salveaza_debug_html(html_stats, "debug_page.html", log=log)

    return nume_jucator, poza_url, an_nastere, sezoane_grupate


def _salveaza_compatibil(nume, sezoane, poza_url=None):
    sig = inspect.signature(salveaza_jucator_si_sezoane)
    if "poza_url" in sig.parameters or len(sig.parameters) >= 3:
        salveaza_jucator_si_sezoane(nume, sezoane, poza_url=poza_url)
    else:
        salveaza_jucator_si_sezoane(nume, sezoane)


def extrage_date_jucator(page, url, log=print, stop_event=None):
    slug, player_id = _extrage_id_si_slug(url)
    if not player_id:
        log(f"[EROARE] Link invalid: {url}")
        return None, [], None

    url_stats = f"https://www.transfermarkt.com/{slug}/leistungsdatendetails/spieler/{player_id}/saison//verein/0/liga/0/wettbewerb//pos/0/trainer_id/0/plus/1"
    url_trofee = f"https://www.transfermarkt.com/{slug}/erfolge/spieler/{player_id}"
    url_nat = f"https://www.transfermarkt.com/{slug}/nationalmannschaft/spieler/{player_id}"

    log(f"[SCRAPING] Preiau datele (club + nationala) pentru ID {player_id}...")
    html_stats = _incarca_pagina(page, url_stats, stop_event=stop_event)
    if stop_event and stop_event.is_set():
        return None, [], None
    if not html_stats:
        log(f"[ESUAT] Nu am putut incarca statisticile pentru ID {player_id}.")
        return None, [], None

    html_trofee = _incarca_pagina(page, url_trofee, stop_event=stop_event)
    if stop_event and stop_event.is_set():
        return None, [], None

    html_nat = _incarca_pagina(page, url_nat, stop_event=stop_event)
    if stop_event and stop_event.is_set():
        return None, [], None

    senior_vid, senior_nume = _detecteaza_nationala_senior(html_nat)
    if html_nat and senior_vid:
        soup_nat_check = BeautifulSoup(html_nat, "html.parser")
        curent_vid = _nationala_selectata_curent(soup_nat_check)
        if curent_vid and curent_vid != senior_vid:
            url_nat_senior = f"https://www.transfermarkt.com/{slug}/nationalmannschaft/spieler/{player_id}/verein/{senior_vid}/plus/0"
            html_nat_senior = _incarca_pagina(page, url_nat_senior, stop_event=stop_event)
            if stop_event and stop_event.is_set():
                return None, [], None
            if html_nat_senior:
                html_nat = html_nat_senior

    club_map = _colecteaza_harta_cluburi(html_stats)
    club_map.update(_colecteaza_harta_cluburi(html_trofee))

    nume_jucator, poza_url, an_nastere, sezoane_grupate = _parseaza_statistici(
        html_stats, club_map=club_map, slug=slug, log=log
    )
    if not nume_jucator:
        log(f"[ESUAT] Nu am putut determina numele jucatorului pentru ID {player_id}.")
        return None, [], None

    sezoane_nat = _parseaza_nationala(html_nat, nume_nationala_fortat=senior_nume, log=log)
    goluri_nat = sum(d["goluri"] for d in sezoane_nat.values())
    meciuri_nat = sum(d["meciuri"] for d in sezoane_nat.values())
    sezoane_grupate.update(sezoane_nat)

    trofee_map = _parseaza_trofee(html_trofee)
    log(f"[GASIT] Jucator: {nume_jucator} (Nationala seniori: {meciuri_nat} meciuri, {goluri_nat} goluri)")

    sezoane_extrase = []
    for (sezon_an, echipa, campionat), date in sezoane_grupate.items():
        if date["meciuri"] < 1:
            continue

        varsta = 0
        if an_nastere and sezon_an:
            m_an = re.search(r"(\d{2})/", sezon_an)
            if m_an:
                an_s = int(m_an.group(1))
                an_complet = (2000 + an_s) if an_s < 50 else (1900 + an_s)
                varsta = max(0, an_complet - an_nastere)

        ga_per_90 = ((date["goluri"] + date["assisturi"]) / (date["minute"] / 90)) if date["minute"] > 0 else 0
        rating_calculat = round(min(9.5, 6.6 + ga_per_90 * 1.25), 2)

        sezoane_extrase.append({
            "sezon_an": sezon_an,
            "echipa": echipa,
            "campionat": date["campionat"],
            "meciuri": date["meciuri"],
            "goluri": date["goluri"],
            "assisturi": date["assisturi"],
            "pase_reusite": date["meciuri"] * 35,
            "pase_cheie": round(date["meciuri"] * 1.5),
            "minute": date["minute"],
            "rating": rating_calculat,
            "trofee_ind": 0,
            "trofee_ech": 0,
            "varsta": varsta,
        })

    sezoane_extrase.sort(key=lambda x: x["meciuri"], reverse=True)
    sezoane_alocate = set()
    for intrare in sezoane_extrase:
        sf = intrare["sezon_an"]
        if sf in trofee_map and sf not in sezoane_alocate:
            intrare["trofee_ind"] = trofee_map[sf]["ind"]
            intrare["trofee_ech"] = trofee_map[sf]["ech"]
            sezoane_alocate.add(sf)

    nr_sezoane_unice = len({s["sezon_an"] for s in sezoane_extrase})
    tot_ind = sum(s["trofee_ind"] for s in sezoane_extrase)
    tot_ech = sum(s["trofee_ech"] for s in sezoane_extrase)
    log(f"[OK] {nume_jucator}: {nr_sezoane_unice} sezoane (Trofee: {tot_ind} Ind, {tot_ech} Ech).")
    return nume_jucator, sezoane_extrase, poza_url


def _lanseaza_browser(p):
    try:
        return p.chromium.launch(headless=True)
    except Exception:
        for canal in ("msedge", "chrome"):
            try:
                return p.chromium.launch(channel=canal, headless=True)
            except Exception:
                continue
        raise


def ruleaza_import(log=None, progres=None, stop_event=None):
    emit = log if callable(log) else print
    set_progres = progres if callable(progres) else (lambda _idx, _tot: None)

    try:
        with open(FISIER_LINKURI, "r", encoding="utf-8") as f:
            linkuri = [linie.strip() for linie in f if linie.strip() and not linie.startswith("#")]
    except FileNotFoundError:
        emit(f"[EROARE] Nu am gasit '{FISIER_LINKURI}'.")
        return False

    total = len(linkuri)
    emit(f"[START] Am gasit {total} link-uri in {os.path.basename(FISIER_LINKURI)}.")
    if total == 0:
        set_progres(1, 1)
        return True

    set_progres(0, total)
    with Stealth().use_sync(sync_playwright()) as p:
        browser = _lanseaza_browser(p)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            locale="en-US"
        )
        page = context.new_page()

        for idx, url in enumerate(linkuri):
            if stop_event and stop_event.is_set():
                emit("[OPRIT] Importul a fost oprit de utilizator.")
                browser.close()
                return False

            nume, sezoane, poza_url = extrage_date_jucator(page, url, log=emit, stop_event=stop_event)
            if nume and sezoane:
                _salveaza_compatibil(nume, sezoane, poza_url=poza_url)

            set_progres(idx + 1, total)

            if idx < total - 1 and not (stop_event and stop_event.is_set()):
                time.sleep(1.5)

        browser.close()

    emit("[FINALIZAT] Importul din Transfermarkt s-a incheiat!")
    return True