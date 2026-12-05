import queue
import threading
import tkinter as tk
from tkinter import messagebox, ttk

import customtkinter as ctk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

import imagini
import tema
from analytics import genereaza_rezumat_comparativ, obtine_clasament
from config import CALE_LINKURI
from database import initializeaza_db, obtine_jucatori_cu_poza, sterge_jucator
from scraper import ruleaza_import

TOATE_SEZOANELE = "Toate sezoanele"
TOATE_COMPETITIILE = "Toate competițiile"
CULOARE_J1 = tema.ACCENT
CULOARE_J2 = tema.WARN


def an_start(sezon):
    try:
        yy = int(str(sezon)[:2])
    except ValueError:
        return 0
    return 2000 + yy if yy < 50 else 1900 + yy


def formateaza(cheie, valoare):
    if cheie == "Min/GA" and not valoare:
        return "-"
    if isinstance(valoare, float):
        return f"{valoare:.2f}"
    return "" if valoare is None else str(valoare)


def meniu(master, valori, comanda=None, latime=170):
    return ctk.CTkOptionMenu(
        master, values=valori, command=comanda, width=latime, height=32,
        fg_color=tema.CARD_ALT, button_color=tema.ACCENT, button_hover_color=tema.ACCENT_HOVER,
        dropdown_fg_color=tema.CARD, dropdown_hover_color=tema.CARD_ALT,
        dropdown_text_color=tema.TEXT, text_color=tema.TEXT,
        font=tema.font(12), dropdown_font=tema.font(12),
    )


def buton(master, text, comanda, culoare=tema.ACCENT, hover=tema.ACCENT_HOVER,
          text_color="#FFFFFF", latime=150, **kw):
    return ctk.CTkButton(
        master, text=text, command=comanda, width=latime, height=34, corner_radius=8,
        fg_color=culoare, hover_color=hover, text_color=text_color,
        font=tema.font(12, True), **kw,
    )


def antet(master, titlu, subtitlu):
    cadru = ctk.CTkFrame(master, fg_color="transparent")
    ctk.CTkLabel(cadru, text=titlu, font=tema.font(24, True), text_color=tema.TEXT, anchor="w").pack(fill="x")
    ctk.CTkLabel(cadru, text=subtitlu, font=tema.font(12), text_color=tema.MUTED, anchor="w").pack(fill="x")
    return cadru


class Date:
    def __init__(self):
        self._jucatori = None
        self._sezoane = {}

    def jucatori(self):
        if self._jucatori is None:
            self._jucatori = obtine_jucatori_cu_poza()
        return self._jucatori

    def sezoane(self, jucator_id=None):
        if jucator_id not in self._sezoane:
            self._sezoane[jucator_id] = obtine_clasament(jucator_id)
        return self._sezoane[jucator_id]

    def invalideaza(self):
        self._jucatori = None
        self._sezoane = {}


class AvatarJucator(ctk.CTkLabel):
    def __init__(self, master, dim=84):
        super().__init__(master, text="", width=dim, height=dim, fg_color="transparent")
        self.dim = dim
        self._token = 0
        self._imagine = None

    def seteaza(self, url, nume):
        self._token += 1
        token = self._token
        self._pune(imagini.placeholder(nume, self.dim))
        if url:
            imagini.incarca_async(url, self.dim, lambda img: self._la_gata(token, img))

    def _la_gata(self, token, img):
        if token == self._token and self.winfo_exists():
            self._pune(img)

    def _pune(self, pil):
        self._imagine = ctk.CTkImage(light_image=pil, dark_image=pil, size=(self.dim, self.dim))
        self.configure(image=self._imagine)


class KpiCard(ctk.CTkFrame):
    def __init__(self, master, titlu, culoare):
        super().__init__(master, fg_color=tema.CARD, corner_radius=14, border_width=1, border_color=tema.BORDER)
        ctk.CTkFrame(self, width=4, height=10, fg_color=culoare, corner_radius=2).pack(
            side="left", fill="y", padx=(12, 0), pady=14
        )
        corp = ctk.CTkFrame(self, fg_color="transparent")
        corp.pack(side="left", fill="both", expand=True, padx=12, pady=10)
        ctk.CTkLabel(corp, text=titlu.upper(), font=tema.font(10, True),
                     text_color=tema.MUTED, anchor="w").pack(fill="x")
        self.valoare = ctk.CTkLabel(corp, text="-", font=tema.font(26, True),
                                    text_color=tema.TEXT, anchor="w")
        self.valoare.pack(fill="x")
        self.detaliu = ctk.CTkLabel(corp, text="", font=tema.font(10),
                                    text_color=tema.MUTED, anchor="w")
        self.detaliu.pack(fill="x")

    def seteaza(self, valoare, detaliu=""):
        self.valoare.configure(text=str(valoare))
        self.detaliu.configure(text=detaliu)


class TabelStilizat(ctk.CTkFrame):
    def __init__(self, master, coloane, sortabil=True):
        super().__init__(master, fg_color=tema.CARD, corner_radius=14, border_width=1, border_color=tema.BORDER)
        self.coloane = coloane
        self.titluri = {c[0]: c[1] for c in coloane}
        self.sortabil = sortabil
        self.randuri = []
        self.col_sortare = None
        self.descrescator = True
        self._stilizeaza()

        self.tree = ttk.Treeview(
            self, columns=[c[0] for c in coloane], show="headings", style="Primexi.Treeview"
        )
        for cheie, titlu, latime, aliniere in coloane:
            comanda = (lambda c=cheie: self._sorteaza(c)) if sortabil else ""
            self.tree.heading(cheie, text=titlu, command=comanda)
            self.tree.column(cheie, width=latime, minwidth=50, anchor=aliniere, stretch=True)

        bara = ctk.CTkScrollbar(self, command=self.tree.yview, fg_color="transparent",
                                button_color=tema.BORDER, button_hover_color=tema.ACCENT)
        self.tree.configure(yscrollcommand=bara.set)
        self.tree.tag_configure("par", background=tema.CARD)
        self.tree.tag_configure("impar", background=tema.CARD_ALT)
        self.tree.pack(side="left", fill="both", expand=True, padx=(10, 0), pady=10)
        bara.pack(side="right", fill="y", padx=(0, 6), pady=10)

    @staticmethod
    def _stilizeaza():
        stil = ttk.Style()
        stil.theme_use("clam")
        stil.layout("Primexi.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        stil.configure("Primexi.Treeview", background=tema.CARD, fieldbackground=tema.CARD,
                       foreground=tema.TEXT, rowheight=30, borderwidth=0,
                       font=(tema.FAMILIE, 10))
        stil.configure("Primexi.Treeview.Heading", background=tema.SIDEBAR, foreground="#FFFFFF",
                       relief="flat", borderwidth=0, font=(tema.FAMILIE, 10, "bold"), padding=(8, 8))
        stil.map("Primexi.Treeview", background=[("selected", tema.ACCENT)],
                 foreground=[("selected", "#FFFFFF")])
        stil.map("Primexi.Treeview.Heading", background=[("active", tema.ACCENT_HOVER)])

    def seteaza_titluri(self, **titluri):
        self.titluri.update(titluri)
        self._afiseaza()

    def incarca(self, randuri):
        self.randuri = list(randuri)
        self._afiseaza()

    def _sorteaza(self, cheie):
        if self.col_sortare == cheie:
            self.descrescator = not self.descrescator
        else:
            self.col_sortare = cheie
            self.descrescator = bool(self.randuri) and isinstance(
                self.randuri[0].get(cheie), (int, float)
            )
        self._afiseaza()

    def _cheie_sortare(self, rand):
        valoare = rand.get(self.col_sortare)
        if self.col_sortare == "Sezon":
            return an_start(valoare)
        if isinstance(valoare, (int, float)):
            return valoare
        return str(valoare or "").lower()

    def _afiseaza(self):
        randuri = self.randuri
        if self.col_sortare:
            randuri = sorted(randuri, key=self._cheie_sortare, reverse=self.descrescator)

        self.tree.delete(*self.tree.get_children())
        for idx, rand in enumerate(randuri):
            valori = [formateaza(c[0], rand.get(c[0])) for c in self.coloane]
            self.tree.insert("", "end", values=valori, tags=("par" if idx % 2 == 0 else "impar",))

        for cheie, *_ in self.coloane:
            sageata = ""
            if cheie == self.col_sortare:
                sageata = " ▼" if self.descrescator else " ▲"
            self.tree.heading(cheie, text=self.titluri[cheie] + sageata)


class GraficCard(ctk.CTkFrame):
    def __init__(self, master, titlu):
        super().__init__(master, fg_color=tema.CARD, corner_radius=14, border_width=1, border_color=tema.BORDER)
        ctk.CTkLabel(self, text=titlu, font=tema.font(13, True), text_color=tema.TEXT,
                     anchor="w").pack(fill="x", padx=16, pady=(12, 0))
        self.fig = Figure(figsize=(4, 2.6), dpi=100, facecolor=tema.CARD, layout="tight")
        self.canvas = FigureCanvasTkAgg(self.fig, master=self)
        widget = self.canvas.get_tk_widget()
        widget.configure(bg=tema.CARD, highlightthickness=0, width=200, height=160)
        widget.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self.ax = None
        self.reseteaza()

    def reseteaza(self):
        self.fig.clear()
        self.ax = self.fig.add_subplot(111)
        ax = self.ax
        ax.set_facecolor(tema.CARD)
        for latura in ("top", "right"):
            ax.spines[latura].set_visible(False)
        for latura in ("left", "bottom"):
            ax.spines[latura].set_color(tema.BORDER)
        ax.tick_params(colors=tema.MUTED, labelsize=8)
        ax.grid(axis="y", color=tema.BORDER, alpha=0.6, linewidth=0.6)
        ax.set_axisbelow(True)

    def mesaj_gol(self, text="Nu există date"):
        self.reseteaza()
        self.ax.text(0.5, 0.5, text, ha="center", va="center",
                     color=tema.MUTED, fontsize=10, transform=self.ax.transAxes)
        self.ax.set_xticks([])
        self.ax.set_yticks([])
        self.canvas.draw_idle()

    def legenda(self):
        self.ax.legend(frameon=False, labelcolor=tema.TEXT, fontsize=8, ncol=2,
                       loc="lower right", bbox_to_anchor=(1.0, 1.0))

    def deseneaza(self):
        self.canvas.draw_idle()


class Pagina(ctk.CTkFrame):
    def __init__(self, app):
        super().__init__(app.continut, fg_color="transparent")
        self.app = app

    def refresh(self):
        pass


class PaginaProfil(Pagina):
    COLOANE = [
        ("Sezon", "Sezon", 65, "center"), ("Echipa", "Echipa", 130, "w"),
        ("Campionat", "Campionat", 125, "w"), ("Meciuri", "Meciuri", 65, "center"),
        ("Goluri", "Goluri", 60, "center"), ("Assisturi", "Assisturi", 75, "center"),
        ("Min/GA", "Min/GA", 65, "center"), ("Rating", "Rating", 60, "center"),
        ("Trofee_ind", "Trofee Ind", 85, "center"), ("Trofee_ech", "Trofee Ech", 85, "center"),
        ("Varsta", "Vârsta", 60, "center"), ("Scor", "Scor", 70, "center"),
    ]

    def __init__(self, app):
        super().__init__(app)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)
        self.nume_curent = None
        self.toate = []

        header = ctk.CTkFrame(self, fg_color=tema.CARD, corner_radius=14, border_width=1, border_color=tema.BORDER)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        header.grid_columnconfigure(1, weight=1)
        self.avatar = AvatarJucator(header, 84)
        self.avatar.grid(row=0, column=0, rowspan=2, padx=18, pady=14)
        self.eticheta_nume = ctk.CTkLabel(header, text="", font=tema.font(24, True),
                                          text_color=tema.TEXT, anchor="w")
        self.eticheta_nume.grid(row=0, column=1, sticky="sw", pady=(18, 0))
        self.eticheta_sub = ctk.CTkLabel(header, text="", font=tema.font(12),
                                         text_color=tema.MUTED, anchor="w")
        self.eticheta_sub.grid(row=1, column=1, sticky="nw")

        filtre = ctk.CTkFrame(header, fg_color="transparent")
        filtre.grid(row=0, column=2, rowspan=2, padx=18)
        self.sel_jucator = meniu(filtre, [" "], self._la_schimbare_jucator, 190)
        self.sel_sezon = meniu(filtre, [TOATE_SEZOANELE], self._aplica, 150)
        self.sel_comp = meniu(filtre, [TOATE_COMPETITIILE], self._aplica, 170)
        for idx, w in enumerate((self.sel_jucator, self.sel_sezon, self.sel_comp)):
            w.grid(row=0, column=idx, padx=4)

        kpi = ctk.CTkFrame(self, fg_color="transparent")
        kpi.grid(row=1, column=0, sticky="ew", pady=(0, 12))
        self.kpi = {}
        definitii = [
            ("goluri", "Total Goluri", tema.ACCENT), ("assisturi", "Total Assisturi", tema.ACCENT2),
            ("rating", "Medie Rating", tema.WARN), ("trofee", "Trofee Totale", "#7C3AED"),
            ("scor", "Scor Performanță", tema.DANGER),
        ]
        for idx, (cheie, titlu, culoare) in enumerate(definitii):
            kpi.grid_columnconfigure(idx, weight=1, uniform="kpi")
            card = KpiCard(kpi, titlu, culoare)
            card.grid(row=0, column=idx, sticky="ew", padx=(0 if idx == 0 else 6, 0 if idx == 4 else 6))
            self.kpi[cheie] = card

        grafice = ctk.CTkFrame(self, fg_color="transparent")
        grafice.grid(row=2, column=0, sticky="ew", pady=(0, 12))
        grafice.grid_columnconfigure((0, 1), weight=1, uniform="gr")
        self.grafic_ga = GraficCard(grafice, "Goluri și assisturi pe sezon")
        self.grafic_ga.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self.grafic_rating = GraficCard(grafice, "Evoluția ratingului")
        self.grafic_rating.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

        self.tabel = TabelStilizat(self, self.COLOANE)
        self.tabel.grid(row=3, column=0, sticky="nsew")

    def refresh(self):
        jucatori = self.app.date.jucatori()
        if not jucatori:
            self._gol()
            return
        nume = [j[1] for j in jucatori]
        self.sel_jucator.configure(values=nume)
        if self.nume_curent not in nume:
            self.nume_curent = nume[0]
        self.sel_jucator.set(self.nume_curent)
        self._incarca_jucator()

    def _gol(self):
        self.toate = []
        self.avatar.seteaza(None, "?")
        self.eticheta_nume.configure(text="Nu există date")
        self.eticheta_sub.configure(text="Mergi la „Import & Administrare” pentru a adăuga jucători.")
        self._afiseaza_randuri([])

    def _la_schimbare_jucator(self, nume):
        self.nume_curent = nume
        self._incarca_jucator()

    def _incarca_jucator(self):
        info = next(j for j in self.app.date.jucatori() if j[1] == self.nume_curent)
        self.toate = self.app.date.sezoane(info[0])
        self.avatar.seteaza(info[2], self.nume_curent)
        self.eticheta_nume.configure(text=self.nume_curent)

        if self.toate:
            ultimul_an = max(an_start(r["Sezon"]) for r in self.toate)
            recente = [r for r in self.toate if an_start(r["Sezon"]) == ultimul_an]
            curent = max(recente, key=lambda r: r["Meciuri"])
            n_sezoane = len({r["Sezon"] for r in self.toate})
            self.eticheta_sub.configure(
                text=f"{curent['Echipa']}  ·  {curent['Campionat']}  ·  {n_sezoane} sezoane în bază"
            )
        else:
            self.eticheta_sub.configure(text="Fără sezoane în baza de date")

        sezoane = sorted({r["Sezon"] for r in self.toate}, key=an_start, reverse=True)
        competitii = sorted({r["Campionat"] for r in self.toate})
        self.sel_sezon.configure(values=[TOATE_SEZOANELE] + sezoane)
        self.sel_comp.configure(values=[TOATE_COMPETITIILE] + competitii)
        self.sel_sezon.set(TOATE_SEZOANELE)
        self.sel_comp.set(TOATE_COMPETITIILE)
        self._aplica()

    def _aplica(self, _=None):
        sezon = self.sel_sezon.get()
        comp = self.sel_comp.get()
        randuri = [
            r for r in self.toate
            if (sezon == TOATE_SEZOANELE or r["Sezon"] == sezon)
            and (comp == TOATE_COMPETITIILE or r["Campionat"] == comp)
        ]
        self._afiseaza_randuri(randuri)

    def _afiseaza_randuri(self, randuri):
        self.tabel.incarca(randuri)
        if not randuri:
            for card in self.kpi.values():
                card.seteaza("-")
            self.grafic_ga.mesaj_gol()
            self.grafic_rating.mesaj_gol()
            return

        goluri = sum(r["Goluri"] for r in randuri)
        assisturi = sum(r["Assisturi"] for r in randuri)
        meciuri = sum(r["Meciuri"] for r in randuri)
        ind = sum(r["Trofee_ind"] for r in randuri)
        ech = sum(r["Trofee_ech"] for r in randuri)
        rating = sum(r["Rating"] for r in randuri) / len(randuri)
        peak = max(randuri, key=lambda r: r["Scor"])

        self.kpi["goluri"].seteaza(goluri, f"{meciuri} meciuri")
        self.kpi["assisturi"].seteaza(assisturi, f"{(goluri + assisturi) / max(meciuri, 1):.2f} G+A / meci")
        self.kpi["rating"].seteaza(f"{rating:.2f}", f"{len({r['Sezon'] for r in randuri})} sezoane")
        self.kpi["trofee"].seteaza(ind + ech, f"{ind} individuale · {ech} echipă")
        self.kpi["scor"].seteaza(f"{peak['Scor']:.1f}", f"Peak {peak['Sezon']} · {peak['Echipa']}")

        sezoane = sorted({r["Sezon"] for r in randuri}, key=an_start)
        g = [sum(r["Goluri"] for r in randuri if r["Sezon"] == s) for s in sezoane]
        a = [sum(r["Assisturi"] for r in randuri if r["Sezon"] == s) for s in sezoane]
        pozitii = list(range(len(sezoane)))
        latime = 0.38

        gr = self.grafic_ga
        gr.reseteaza()
        gr.ax.bar([p - latime / 2 for p in pozitii], g, latime, color=tema.ACCENT, label="Goluri")
        gr.ax.bar([p + latime / 2 for p in pozitii], a, latime, color=tema.ACCENT2, label="Assisturi")
        gr.ax.set_xticks(pozitii)
        gr.ax.set_xticklabels(sezoane, rotation=45, ha="right")
        gr.legenda()
        gr.deseneaza()

        rating_sezon = []
        for s in sezoane:
            de_sezon = [r for r in randuri if r["Sezon"] == s]
            total = sum(r["Meciuri"] for r in de_sezon) or 1
            rating_sezon.append(sum(r["Rating"] * r["Meciuri"] for r in de_sezon) / total)

        gr = self.grafic_rating
        gr.reseteaza()
        gr.ax.plot(pozitii, rating_sezon, color=tema.WARN, marker="o", linewidth=2, markersize=5)
        gr.ax.fill_between(pozitii, rating_sezon, min(rating_sezon) - 0.2, color=tema.WARN, alpha=0.12)
        gr.ax.set_ylim(min(rating_sezon) - 0.2, max(rating_sezon) + 0.2)
        gr.ax.set_xticks(pozitii)
        gr.ax.set_xticklabels(sezoane, rotation=45, ha="right")
        gr.deseneaza()


class PaginaComparatie(Pagina):
    def __init__(self, app):
        super().__init__(app)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)
        self.nume1 = None
        self.nume2 = None

        antet(self, "Comparație 1v1", "Peak, evoluție pe vârstă și medii de carieră").grid(
            row=0, column=0, sticky="ew", pady=(0, 12))

        selectie = ctk.CTkFrame(self, fg_color="transparent")
        selectie.grid(row=1, column=0, sticky="ew", pady=(0, 12))
        selectie.grid_columnconfigure((0, 2), weight=1, uniform="sel")
        self.avatar1, self.eticheta1, self.sel1 = self._card_jucator(selectie, 0, CULOARE_J1, self._la_j1)
        ctk.CTkLabel(selectie, text="VS", font=tema.font(20, True), text_color=tema.MUTED).grid(
            row=0, column=1, padx=16)
        self.avatar2, self.eticheta2, self.sel2 = self._card_jucator(selectie, 2, CULOARE_J2, self._la_j2)

        grafice = ctk.CTkFrame(self, fg_color="transparent")
        grafice.grid(row=2, column=0, sticky="ew", pady=(0, 12))
        grafice.grid_columnconfigure((0, 1), weight=1, uniform="gr")
        self.grafic_varsta = GraficCard(grafice, "Scor în funcție de vârstă")
        self.grafic_varsta.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self.grafic_peak = GraficCard(grafice, "Peak vs scor mediu pe sezon")
        self.grafic_peak.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

        self.tabel = TabelStilizat(
            self,
            [("metrica", "Metrică", 220, "w"), ("j1", "Jucător 1", 260, "center"),
             ("j2", "Jucător 2", 260, "center")],
            sortabil=False,
        )
        self.tabel.grid(row=3, column=0, sticky="nsew")

    def _card_jucator(self, master, coloana, culoare, comanda):
        card = ctk.CTkFrame(master, fg_color=tema.CARD, corner_radius=14, border_width=1, border_color=tema.BORDER)
        card.grid(row=0, column=coloana, sticky="ew")
        card.grid_columnconfigure(1, weight=1)
        ctk.CTkFrame(card, width=4, height=10, fg_color=culoare, corner_radius=2).grid(
            row=0, column=0, rowspan=2, sticky="ns", padx=(12, 0), pady=14)
        avatar = AvatarJucator(card, 64)
        avatar.grid(row=0, column=1, rowspan=2, padx=14, pady=12, sticky="w")
        eticheta = ctk.CTkLabel(card, text="", font=tema.font(16, True), text_color=tema.TEXT, anchor="w")
        eticheta.grid(row=0, column=2, sticky="sw", padx=(0, 16), pady=(14, 0))
        selector = meniu(card, [" "], comanda, 200)
        selector.grid(row=1, column=2, sticky="nw", padx=(0, 16), pady=(4, 14))
        card.grid_columnconfigure(2, weight=1)
        return avatar, eticheta, selector

    def refresh(self):
        jucatori = self.app.date.jucatori()
        nume = [j[1] for j in jucatori]
        for sel in (self.sel1, self.sel2):
            sel.configure(values=nume or [" "])
        if len(nume) < 2:
            self.grafic_varsta.mesaj_gol("Ai nevoie de cel puțin 2 jucători")
            self.grafic_peak.mesaj_gol("Ai nevoie de cel puțin 2 jucători")
            self.tabel.incarca([])
            return
        if self.nume1 not in nume:
            self.nume1 = nume[0]
        if self.nume2 not in nume or self.nume2 == self.nume1:
            self.nume2 = next(n for n in nume if n != self.nume1)
        self.sel1.set(self.nume1)
        self.sel2.set(self.nume2)
        self._compara()

    def _la_j1(self, nume):
        self.nume1 = nume
        self._compara()

    def _la_j2(self, nume):
        self.nume2 = nume
        self._compara()

    @staticmethod
    def _serie(randuri, dupa_varsta):
        puncte = {}
        for idx, sezon in enumerate(sorted({r["Sezon"] for r in randuri}, key=an_start), start=1):
            de_sezon = [r for r in randuri if r["Sezon"] == sezon]
            cheie = de_sezon[0]["Varsta"] if dupa_varsta else idx
            puncte[cheie] = max(puncte.get(cheie, 0), max(r["Scor"] for r in de_sezon))
        x = sorted(puncte)
        return x, [puncte[k] for k in x]

    def _compara(self):
        jucatori = {j[1]: j for j in self.app.date.jucatori()}
        j1, j2 = jucatori[self.nume1], jucatori[self.nume2]
        self.avatar1.seteaza(j1[2], j1[1])
        self.avatar2.seteaza(j2[2], j2[1])
        self.eticheta1.configure(text=j1[1])
        self.eticheta2.configure(text=j2[1])

        r1 = self.app.date.sezoane(j1[0])
        r2 = self.app.date.sezoane(j2[0])
        if not r1 or not r2:
            self.grafic_varsta.mesaj_gol("Unul dintre jucători nu are sezoane")
            self.grafic_peak.mesaj_gol("Unul dintre jucători nu are sezoane")
            self.tabel.incarca([])
            return

        rez1 = genereaza_rezumat_comparativ(r1)
        rez2 = genereaza_rezumat_comparativ(r2)
        peak1, peak2 = r1[0], r2[0]

        randuri = [
            {"metrica": "Peak sezon", "j1": f"{peak1['Sezon']} · {peak1['Echipa']}",
             "j2": f"{peak2['Sezon']} · {peak2['Echipa']}"},
            {"metrica": "Peak scor", "j1": peak1["Scor"], "j2": peak2["Scor"]},
        ]
        randuri += [
            {"metrica": cheie, "j1": rez1[cheie], "j2": rez2[cheie]}
            for cheie in rez1 if cheie != "Jucator"
        ]
        self.tabel.seteaza_titluri(j1=self.nume1, j2=self.nume2)
        self.tabel.incarca(randuri)

        dupa_varsta = all(r["Varsta"] > 0 for r in r1 + r2)
        gr = self.grafic_varsta
        gr.reseteaza()
        for randuri_j, nume, culoare in ((r1, self.nume1, CULOARE_J1), (r2, self.nume2, CULOARE_J2)):
            x, y = self._serie(randuri_j, dupa_varsta)
            gr.ax.plot(x, y, color=culoare, marker="o", linewidth=2, markersize=5, label=nume)
        gr.ax.set_xlabel("Vârsta" if dupa_varsta else "Sezonul din carieră", color=tema.MUTED, fontsize=8)
        gr.legenda()
        gr.deseneaza()

        gr = self.grafic_peak
        gr.reseteaza()
        latime = 0.36
        valori = {
            self.nume1: (peak1["Scor"], rez1["Scor Mediu/Sezon"]),
            self.nume2: (peak2["Scor"], rez2["Scor Mediu/Sezon"]),
        }
        for deplasare, (nume, culoare) in zip((-latime / 2, latime / 2),
                                              ((self.nume1, CULOARE_J1), (self.nume2, CULOARE_J2))):
            bare = gr.ax.bar([0 + deplasare, 1 + deplasare], valori[nume], latime, color=culoare, label=nume)
            gr.ax.bar_label(bare, fmt="%.1f", color=tema.TEXT, fontsize=8, padding=2)
        gr.ax.set_xticks([0, 1])
        gr.ax.set_xticklabels(["Peak scor", "Scor mediu / sezon"])
        gr.ax.margins(y=0.15)
        gr.legenda()
        gr.deseneaza()


class PaginaClasament(Pagina):
    COLOANE = [
        ("Jucator", "Jucător", 115, "w"), ("Sezon", "Sezon", 55, "center"),
        ("Echipa", "Echipa", 105, "w"), ("Campionat", "Campionat", 105, "w"),
        ("Meciuri", "Meci", 48, "center"), ("Goluri", "G", 40, "center"),
        ("Assisturi", "A", 40, "center"), ("Rating", "Rating", 55, "center"),
        ("Trofee_ind", "TI", 40, "center"), ("Trofee_ech", "TE", 40, "center"),
        ("Scor", "Scor", 60, "center"),
    ]

    def __init__(self, app):
        super().__init__(app)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        self.toate = []

        antet(self, "Clasament General", "Toate sezoanele, ordonate după scorul de performanță").grid(
            row=0, column=0, sticky="ew", pady=(0, 12))

        filtre = ctk.CTkFrame(self, fg_color=tema.CARD, corner_radius=14, border_width=1, border_color=tema.BORDER)
        filtre.grid(row=1, column=0, sticky="ew", pady=(0, 12))
        self.cautare = ctk.CTkEntry(
            filtre, placeholder_text="Caută jucător...", width=220, height=32,
            fg_color=tema.CARD_ALT, border_color=tema.BORDER, text_color=tema.TEXT,
            font=tema.font(12))
        self.cautare.grid(row=0, column=0, padx=(16, 6), pady=12)
        self.cautare.bind("<KeyRelease>", self._filtreaza)
        self.sel_comp = meniu(filtre, [TOATE_COMPETITIILE], self._filtreaza, 190)
        self.sel_comp.grid(row=0, column=1, padx=6)
        self.sel_sezon = meniu(filtre, [TOATE_SEZOANELE], self._filtreaza, 150)
        self.sel_sezon.grid(row=0, column=2, padx=6)
        self.contor = ctk.CTkLabel(filtre, text="", font=tema.font(11), text_color=tema.MUTED)
        self.contor.grid(row=0, column=3, padx=16)

        corp = ctk.CTkFrame(self, fg_color="transparent")
        corp.grid(row=2, column=0, sticky="nsew")
        corp.grid_rowconfigure(0, weight=1)
        corp.grid_columnconfigure(0, weight=5, uniform="corp")
        corp.grid_columnconfigure(1, weight=2, uniform="corp")
        self.tabel = TabelStilizat(corp, self.COLOANE)
        self.tabel.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self.grafic = GraficCard(corp, "Top 10 sezoane după scor")
        self.grafic.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

    def refresh(self):
        self.toate = self.app.date.sezoane()
        comp = sorted({r["Campionat"] for r in self.toate})
        sezoane = sorted({r["Sezon"] for r in self.toate}, key=an_start, reverse=True)
        self.sel_comp.configure(values=[TOATE_COMPETITIILE] + comp)
        self.sel_sezon.configure(values=[TOATE_SEZOANELE] + sezoane)
        self.sel_comp.set(TOATE_COMPETITIILE)
        self.sel_sezon.set(TOATE_SEZOANELE)
        self._filtreaza()

    def _filtreaza(self, _=None):
        text = self.cautare.get().strip().lower()
        comp = self.sel_comp.get()
        sezon = self.sel_sezon.get()
        randuri = [
            r for r in self.toate
            if (not text or text in r["Jucator"].lower())
            and (comp == TOATE_COMPETITIILE or r["Campionat"] == comp)
            and (sezon == TOATE_SEZOANELE or r["Sezon"] == sezon)
        ]
        self.contor.configure(text=f"{len(randuri)} sezoane")
        self.tabel.incarca(randuri)

        if not randuri:
            self.grafic.mesaj_gol()
            return
        top = sorted(randuri, key=lambda r: r["Scor"], reverse=True)[:10][::-1]
        etichete = [f"{r['Jucator'].split()[-1]} {r['Sezon']}" for r in top]
        gr = self.grafic
        gr.reseteaza()
        gr.ax.grid(axis="y", visible=False)
        gr.ax.grid(axis="x", color=tema.BORDER, alpha=0.6, linewidth=0.6)
        bare = gr.ax.barh(etichete, [r["Scor"] for r in top], color=tema.ACCENT)
        gr.ax.bar_label(bare, fmt="%.0f", color=tema.TEXT, fontsize=8, padding=3)
        gr.ax.margins(x=0.12)
        gr.deseneaza()


class PaginaImport(Pagina):
    def __init__(self, app):
        super().__init__(app)
        self.grid_columnconfigure((0, 1), weight=1, uniform="imp")
        self.grid_rowconfigure(1, weight=1)
        self.thread = None
        self.coada = queue.Queue()
        self.stop = threading.Event()

        antet(self, "Import & Administrare Date",
              "Preia statisticile din Transfermarkt fără să blochezi aplicația").grid(
            row=0, column=0, columnspan=2, sticky="ew", pady=(0, 12))

        stanga = ctk.CTkFrame(self, fg_color=tema.CARD, corner_radius=14, border_width=1, border_color=tema.BORDER)
        stanga.grid(row=1, column=0, sticky="nsew", padx=(0, 6), pady=(0, 12))
        stanga.grid_rowconfigure(1, weight=1)
        stanga.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(stanga, text="linkuri.txt  ·  un link pe linie, # = comentariu",
                     font=tema.font(12, True), text_color=tema.TEXT, anchor="w").grid(
            row=0, column=0, sticky="ew", padx=16, pady=(14, 8))
        self.editor = ctk.CTkTextbox(
            stanga, fg_color=tema.SIDEBAR, text_color="#FFFFFF", font=tema.font(12, mono=True),
            border_width=1, border_color=tema.BORDER, wrap="none")
        self.editor.grid(row=1, column=0, sticky="nsew", padx=16)
        buton(stanga, "Salvează linkurile", self._salveaza_linkuri, tema.ACCENT, tema.ACCENT_HOVER,
              "#FFFFFF", 170).grid(row=2, column=0, sticky="w", padx=16, pady=14)
        self._incarca_linkuri()

        dreapta = ctk.CTkFrame(self, fg_color=tema.CARD, corner_radius=14, border_width=1, border_color=tema.BORDER)
        dreapta.grid(row=1, column=1, sticky="nsew", padx=(6, 0), pady=(0, 12))
        dreapta.grid_rowconfigure(3, weight=1)
        dreapta.grid_columnconfigure(0, weight=1)
        butoane = ctk.CTkFrame(dreapta, fg_color="transparent")
        butoane.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 8))
        self.buton_start = buton(butoane, "▶  Pornește importul", self._porneste, tema.ACCENT, tema.ACCENT_HOVER,
                                 text_color="#FFFFFF", latime=190)
        self.buton_start.pack(side="left")
        self.buton_stop = buton(butoane, "■  Oprește", self._opreste, tema.DANGER, "#B91C1C",
                                text_color="#FFFFFF", latime=120, state="disabled")
        self.buton_stop.pack(side="left", padx=8)
        self.progres = ctk.CTkProgressBar(dreapta, progress_color=tema.ACCENT, fg_color=tema.CARD_ALT, height=10)
        self.progres.set(0)
        self.progres.grid(row=1, column=0, sticky="ew", padx=16)
        self.eticheta_progres = ctk.CTkLabel(dreapta, text="Inactiv", font=tema.font(11),
                                             text_color=tema.MUTED, anchor="w")
        self.eticheta_progres.grid(row=2, column=0, sticky="ew", padx=16, pady=(6, 6))
        self.log = ctk.CTkTextbox(
            dreapta, fg_color=tema.SIDEBAR, text_color="#FFFFFF", font=tema.font(11, mono=True),
            border_width=1, border_color=tema.BORDER, state="disabled")
        self.log.grid(row=3, column=0, sticky="nsew", padx=16, pady=(0, 14))

        admin = ctk.CTkFrame(self, fg_color=tema.CARD, corner_radius=14, border_width=1, border_color=tema.BORDER)
        admin.grid(row=2, column=0, columnspan=2, sticky="ew")
        ctk.CTkLabel(admin, text="Administrare", font=tema.font(12, True), text_color=tema.TEXT).grid(
            row=0, column=0, padx=16, pady=14)
        self.sel_stergere = meniu(admin, [" "], None, 240)
        self.sel_stergere.grid(row=0, column=1, padx=6)
        buton(admin, "Șterge jucătorul", self._sterge, tema.DANGER, "#B91C1C", "#FFFFFF", 150).grid(
            row=0, column=2, padx=6)
        self.statistici = ctk.CTkLabel(admin, text="", font=tema.font(11), text_color=tema.MUTED)
        self.statistici.grid(row=0, column=3, padx=16)

    def refresh(self):
        jucatori = self.app.date.jucatori()
        nume = [j[1] for j in jucatori] or [" "]
        self.sel_stergere.configure(values=nume)
        if self.sel_stergere.get() not in nume:
            self.sel_stergere.set(nume[0])
        self.statistici.configure(
            text=f"{len(jucatori)} jucători  ·  {len(self.app.date.sezoane())} sezoane în baza de date")

    def ruleaza(self):
        return self.thread is not None and self.thread.is_alive()

    def _incarca_linkuri(self):
        if CALE_LINKURI.exists():
            text = CALE_LINKURI.read_text(encoding="utf-8-sig")
        else:
            text = "# Un link Transfermarkt pe linie\n# https://www.transfermarkt.com/<nume-jucator>/profil/spieler/<id>\n"
        self.editor.delete("1.0", "end")
        self.editor.insert("1.0", text)

    def _salveaza_linkuri(self):
        CALE_LINKURI.write_text(self.editor.get("1.0", "end").strip() + "\n", encoding="utf-8")

    def _scrie_log(self, mesaj):
        self.log.configure(state="normal")
        self.log.insert("end", mesaj + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _porneste(self):
        if self.ruleaza():
            return
        self._salveaza_linkuri()
        self.coada = queue.Queue()
        self.stop = threading.Event()
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        self.progres.set(0)
        self.eticheta_progres.configure(text="Pornesc browserul...")
        self.buton_start.configure(state="disabled")
        self.buton_stop.configure(state="normal")

        coada, stop = self.coada, self.stop

        def lucru():
            try:
                ok = ruleaza_import(
                    log=lambda m: coada.put(("log", m)),
                    progres=lambda i, n: coada.put(("progres", i, n)),
                    stop_event=stop,
                )
            except Exception as exc:
                coada.put(("log", f"[EROARE FATALA] {exc}"))
                ok = False
            coada.put(("gata", ok))

        self.thread = threading.Thread(target=lucru, daemon=True)
        self.thread.start()
        self.after(120, self._pompa)

    def _opreste(self):
        self.stop.set()
        self.buton_stop.configure(state="disabled")
        self.eticheta_progres.configure(text="Se oprește după jucătorul curent...")

    def _pompa(self):
        try:
            while True:
                mesaj = self.coada.get_nowait()
                if mesaj[0] == "log":
                    self._scrie_log(mesaj[1])
                elif mesaj[0] == "progres":
                    _, curent, total = mesaj
                    self.progres.set(curent / total if total else 0)
                    self.eticheta_progres.configure(text=f"{curent} / {total} jucători procesați")
                elif mesaj[0] == "gata":
                    self._la_final(mesaj[1])
        except queue.Empty:
            pass
        if self.ruleaza() or not self.coada.empty():
            self.after(120, self._pompa)

    def _la_final(self, ok):
        self.buton_start.configure(state="normal")
        self.buton_stop.configure(state="disabled")
        self.eticheta_progres.configure(text="Import finalizat" if ok else "Import oprit sau eșuat")
        self.app.date.invalideaza()
        self.refresh()

    def _sterge(self):
        nume = self.sel_stergere.get()
        gasit = next((j for j in self.app.date.jucatori() if j[1] == nume), None)
        if not gasit:
            return
        if messagebox.askyesno("Confirmare", f"Ștergi definitiv „{nume}” și toate sezoanele lui?"):
            sterge_jucator(gasit[0])
            self.app.date.invalideaza()
            self.refresh()


class App(ctk.CTk):
    NAVIGARE = [
        ("profil", "◈   Dashboard / Profil Jucător"),
        ("comparatie", "⇄   Comparație 1v1"),
        ("clasament", "★   Clasament General"),
        ("import", "⇩   Import & Administrare"),
    ]

    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("light")
        self.title("PRIME-XI")
        self.geometry("1380x840")
        self.minsize(1320, 740)
        self.configure(fg_color=tema.BG)

        initializeaza_db()
        self.date = Date()
        self.curenta = None

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._construieste_sidebar()

        self.continut = ctk.CTkFrame(self, fg_color="transparent")
        self.continut.grid(row=0, column=1, sticky="nsew", padx=20, pady=18)
        self.continut.grid_columnconfigure(0, weight=1)
        self.continut.grid_rowconfigure(0, weight=1)

        self.pagini = {
            "profil": PaginaProfil(self),
            "comparatie": PaginaComparatie(self),
            "clasament": PaginaClasament(self),
            "import": PaginaImport(self),
        }
        for pagina in self.pagini.values():
            pagina.grid(row=0, column=0, sticky="nsew")

        self.arata("profil")
        self.after(100, self._pompa_poze)
        self.protocol("WM_DELETE_WINDOW", self._inchide)

    def _construieste_sidebar(self):
        sidebar = ctk.CTkFrame(self, width=240, fg_color=tema.SIDEBAR, corner_radius=0)
        sidebar.grid(row=0, column=0, sticky="nsw")
        sidebar.grid_propagate(False)

        ctk.CTkLabel(sidebar, text="PRIME-XI", font=tema.font(26, True), text_color="#FFFFFF",
                     anchor="w").pack(fill="x", padx=24, pady=(28, 28))

        self.butoane_nav = {}
        for cheie, text in self.NAVIGARE:
            buton_nav = ctk.CTkButton(
                sidebar, text=text, anchor="w", height=42, corner_radius=10,
                fg_color="transparent", hover_color=tema.ACCENT_HOVER, text_color="#FFFFFF",
                font=tema.font(13, True), command=lambda c=cheie: self.arata(c))
            buton_nav.pack(fill="x", padx=14, pady=3)
            self.butoane_nav[cheie] = buton_nav

    def arata(self, cheie):
        self.curenta = cheie
        for nume, buton_nav in self.butoane_nav.items():
            activ = nume == cheie
            buton_nav.configure(fg_color=tema.ACCENT if activ else "transparent",
                                text_color="#FFFFFF")
        pagina = self.pagini[cheie]
        pagina.tkraise()
        pagina.refresh()

    def _pompa_poze(self):
        imagini.proceseaza_rezultate()
        self.after(100, self._pompa_poze)

    def _inchide(self):
        pagina_import = self.pagini["import"]
        if pagina_import.ruleaza():
            if not messagebox.askyesno("Import în curs", "Importul rulează încă. Îl oprești și ieși?"):
                return
            pagina_import.stop.set()
        self.destroy()