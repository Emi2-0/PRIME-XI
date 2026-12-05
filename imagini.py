import hashlib
import queue
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from PIL import Image, ImageDraw, ImageFont, ImageOps

import tema
from config import CACHE_POZE, HEADERS_HTTP

_executor = ThreadPoolExecutor(max_workers=3)
_rezultate = queue.Queue()
_memorie = {}


def _cale_cache(url):
    return CACHE_POZE / (hashlib.sha1(url.encode("utf-8")).hexdigest() + ".img")


def _descarca(url):
    cale = _cale_cache(url)
    if cale.exists() and cale.stat().st_size > 0:
        return cale
    try:
        CACHE_POZE.mkdir(parents=True, exist_ok=True)
        antete = {**HEADERS_HTTP, "Referer": "https://www.transfermarkt.com/"}
        cerere = urllib.request.Request(url, headers=antete)
        with urllib.request.urlopen(cerere, timeout=12) as raspuns:
            cale.write_bytes(raspuns.read())
        return cale
    except Exception:
        return None


def _contur(img, grosime):
    marime = img.size[0]
    ImageDraw.Draw(img).ellipse(
        (0, 0, marime - 1, marime - 1), outline=tema.ACCENT, width=grosime
    )


def _rotunjeste(img, dim):
    sup = dim * 3
    img = img.convert("RGBA")

   
    w, h = img.size
    latura = max(w, h)
    fundal = Image.new("RGBA", (latura, latura), tema.CARD)
 
    offset_x = (latura - w) // 2
    offset_y = int((latura - h) * 0.15)
    fundal.paste(img, (offset_x, offset_y), img)

    interior = int(sup * 0.88)
    redim = fundal.resize((interior, interior), Image.LANCZOS)
    canvas = Image.new("RGBA", (sup, sup), tema.CARD)
    pad = (sup - interior) // 2
    canvas.paste(redim, (pad, pad))

    masca = Image.new("L", (sup, sup), 0)
    ImageDraw.Draw(masca).ellipse((0, 0, sup - 1, sup - 1), fill=255)
    canvas.putalpha(masca)
    _contur(canvas, max(3, sup // 28))
    return canvas.resize((dim, dim), Image.LANCZOS)


def placeholder(nume, dim):
    initiale = "".join(w[0] for w in (nume or "?").split()[:2]).upper() or "?"
    sup = dim * 3
    img = Image.new("RGBA", (sup, sup), (0, 0, 0, 0))
    desen = ImageDraw.Draw(img)
    desen.ellipse((0, 0, sup - 1, sup - 1), fill=tema.BORDER)
    try:
        font = ImageFont.load_default(size=sup // 3)
    except TypeError:
        font = ImageFont.load_default()
    try:
        desen.text((sup / 2, sup / 2), initiale, fill=tema.TEXT, font=font, anchor="mm")
    except (ValueError, OSError):
        desen.text((sup / 3, sup / 3), initiale, fill=tema.TEXT, font=font)
    _contur(img, max(3, sup // 28))
    return img.resize((dim, dim), Image.LANCZOS)


def incarca_async(url, dim, la_gata):
    cheie = (url, dim)
    if cheie in _memorie:
        la_gata(_memorie[cheie])
        return

    def lucru():
        cale = _descarca(url)
        if not cale:
            return
        try:
            with Image.open(cale) as sursa:
                rezultat = _rotunjeste(sursa, dim)
        except Exception:
            return
        _memorie[cheie] = rezultat
        _rezultate.put((la_gata, rezultat))

    _executor.submit(lucru)


def proceseaza_rezultate():
    while True:
        try:
            la_gata, img = _rezultate.get_nowait()
        except queue.Empty:
            break
        la_gata(img)