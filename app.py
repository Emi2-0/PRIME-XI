"""
PRIMEXI - interfata grafica Streamlit peste modulele existente.
Rulare:  streamlit run app.py
Dependente noi:  pip install streamlit pandas plotly
"""
import os
import subprocess
import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from database import initializeaza_db, obtine_jucatori, sterge_jucator
from analytics import obtine_clasament, genereaza_rezumat_comparativ

FOLDER = Path(__file__).resolve().parent
FISIER_LINKURI = FOLDER / "linkuri.txt"
LOG_IMPORT = FOLDER / "import.log"

st.set_page_config(page_title="PRIMEXI", page_icon="⚽", layout="wide")


# ----------------------------------------------------------------------
# 1. Acces la date (cache + legatura cu database.py / analytics.py)
# ----------------------------------------------------------------------
@st.cache_resource
def _init_db():
    initializeaza_db()
    return True


_init_db()


def _an_start(sezon):
    """'23/24' -> 2023, '99/00' -> 1999 (sortare corecta peste granita de secol)."""
    try:
        yy = int(str(sezon)[:2])
    except ValueError:
        return 0
    return 2000 + yy if yy < 50 else 1900 + yy


@st.cache_data(show_spinner=False)
def incarca_sezoane(jucator_id=None):
    randuri = obtine_clasament(jucator_id) if jucator_id else obtine_clasament()
    df = pd.DataFrame([dict(r) for r in randuri])
    if not df.empty:
        df["An"] = df["Sezon"].map(_an_start)
    return df


@st.cache_data(show_spinner=False)
def incarca_jucatori():
    return obtine_jucatori()


def invalideaza_cache():
    st.cache_data.clear()


def ordine_sezoane(df):
    return df.sort_values("An")["Sezon"].drop_duplicates().tolist()


# ----------------------------------------------------------------------
# 2. Import din Transfermarkt - proces separat, fara blocarea UI-ului
# ----------------------------------------------------------------------
def _import_ruleaza():
    p = st.session_state.get("import_proc")
    return p is not None and p.poll() is None


def porneste_import():
    env = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}
    with open(LOG_IMPORT, "w", encoding="utf-8") as log:
        st.session_state.import_proc = subprocess.Popen(
            [sys.executable, "-u", "-c",
             "from scraper import ruleaza_import; ruleaza_import()"],
            cwd=FOLDER, stdout=log, stderr=subprocess.STDOUT, env=env,
        )
    st.session_state.import_finalizat = False


def _panou_log():
    proc = st.session_state.get("import_proc")
    if proc is None:
        return

    text = LOG_IMPORT.read_text(encoding="utf-8", errors="replace") if LOG_IMPORT.exists() else ""

    if proc.poll() is None:
        st.info("Import în curs... (poți naviga pe alte pagini, rulează în fundal)")
    else:
        if not st.session_state.get("import_finalizat"):
            invalideaza_cache()
            st.session_state.import_finalizat = True
            st.rerun()  # rerun complet: reafiseaza pagina cu datele noi
        if proc.returncode == 0:
            st.success("Import finalizat. Datele au fost reîncărcate.")
        else:
            st.error(f"Importul s-a oprit cu codul {proc.returncode}.")

    ultimele = "\n".join(text.splitlines()[-30:]) or "(fără output încă)"
    st.code(ultimele, language="text")


def pagina_import():
    st.header("Import din Transfermarkt")

    continut = FISIER_LINKURI.read_text(encoding="utf-8") if FISIER_LINKURI.exists() else ""
    nou = st.text_area(
        "linkuri.txt (un link pe linie; liniile cu # sunt ignorate)",
        value=continut, height=180,
    )
    if st.button("Salvează linkurile"):
        FISIER_LINKURI.write_text(nou, encoding="utf-8")
        st.toast("linkuri.txt a fost salvat.")

    ruleaza = _import_ruleaza()
    c1, c2 = st.columns(2)
    if c1.button("Pornește importul", type="primary", disabled=ruleaza):
        FISIER_LINKURI.write_text(nou, encoding="utf-8")
        porneste_import()
        st.rerun()
    if c2.button("Oprește importul", disabled=not ruleaza):
        st.session_state.import_proc.terminate()
        st.rerun()

    # fragment care se reimprospateaza singur la 2s DOAR cat timp ruleaza importul
    st.fragment(run_every=2 if ruleaza else None)(_panou_log)()


# ----------------------------------------------------------------------
# 3. Clasament general
# ----------------------------------------------------------------------
def pagina_clasament():
    st.header("Clasament general (toate sezoanele)")
    df = incarca_sezoane()
    if df.empty:
        st.info("Baza de date este goală. Rulează mai întâi importul.")
        return

    c1, c2, c3 = st.columns(3)
    jucatori_sel = c1.multiselect("Jucători", sorted(df["Jucator"].unique()))
    campionate_sel = c2.multiselect("Campionate", sorted(df["Campionat"].unique()))
    sezoane_sel = c3.multiselect(
        "Sezoane", sorted(df["Sezon"].unique(), key=_an_start, reverse=True)
    )
    min_meciuri = st.slider("Meciuri minime", 0, int(df["Meciuri"].max()), 0)

    mask = df["Meciuri"] >= min_meciuri
    if jucatori_sel:
        mask &= df["Jucator"].isin(jucatori_sel)
    if campionate_sel:
        mask &= df["Campionat"].isin(campionate_sel)
    if sezoane_sel:
        mask &= df["Sezon"].isin(sezoane_sel)
    f = df[mask]

    if f.empty:
        st.warning("Niciun rezultat pentru filtrele alese.")
        return

    st.caption(f"{len(f)} sezoane afișate")
    st.dataframe(
        f.drop(columns="An"),
        hide_index=True,
        column_config={
            "Scor": st.column_config.ProgressColumn(
                "Scor", min_value=0.0, max_value=float(df["Scor"].max()), format="%.2f"
            ),
        },
    )

    top = f.nlargest(15, "Scor").copy()
    top["Eticheta"] = top["Jucator"] + " " + top["Sezon"]
    fig = px.bar(
        top.sort_values("Scor"), x="Scor", y="Eticheta",
        color="Jucator", orientation="h", title="Top 15 sezoane după scor",
    )
    st.plotly_chart(fig)


# ----------------------------------------------------------------------
# 4. Analiza pe un jucator
# ----------------------------------------------------------------------
def pagina_jucator():
    st.header("Analiză detaliată pe jucător")
    jucatori = incarca_jucatori()
    if not jucatori:
        st.info("Baza de date este goală. Rulează mai întâi importul.")
        return

    nume_map = {nume: jid for jid, nume in jucatori}
    nume = st.selectbox("Jucător", list(nume_map))
    jid = nume_map[nume]
    df = incarca_sezoane(jid)
    if df.empty:
        st.warning("Jucătorul nu are sezoane în baza de date.")
        return

    campionate = st.multiselect("Filtrează campionate", sorted(df["Campionat"].unique()))
    if campionate:
        df = df[df["Campionat"].isin(campionate)]
        if df.empty:
            st.warning("Niciun rezultat.")
            return

    peak = df.loc[df["Scor"].idxmax()]
    m = st.columns(4)
    m[0].metric("Peak scor", f"{peak['Scor']:.2f}", f"{peak['Sezon']} · {peak['Echipa']}", delta_color="off")
    m[1].metric("Meciuri", int(df["Meciuri"].sum()))
    m[2].metric("Goluri / Assisturi", f"{int(df['Goluri'].sum())} / {int(df['Assisturi'].sum())}")
    m[3].metric("Trofee (ind / ech)", f"{int(df['Trofee_ind'].sum())} / {int(df['Trofee_ech'].sum())}")

    ordine = ordine_sezoane(df)
    d = df.sort_values("An")

    g1, g2 = st.columns(2)
    fig1 = px.line(
        d, x="Sezon", y="Scor", markers=True,
        hover_data=["Echipa", "Campionat", "Meciuri", "Goluri", "Assisturi"],
        category_orders={"Sezon": ordine}, title="Evoluția scorului pe sezon",
    )
    g1.plotly_chart(fig1)

    lung = d.melt(id_vars=["Sezon"], value_vars=["Goluri", "Assisturi"],
                  var_name="Tip", value_name="Nr")
    fig2 = px.bar(
        lung, x="Sezon", y="Nr", color="Tip", barmode="group",
        category_orders={"Sezon": ordine}, title="Goluri și assisturi pe sezon",
    )
    g2.plotly_chart(fig2)

    st.dataframe(df.drop(columns="An"), hide_index=True)

    with st.expander("Zonă periculoasă"):
        confirm = st.checkbox(f"Confirm ștergerea lui {nume} din baza de date")
        if st.button("Șterge jucătorul", disabled=not confirm):
            sterge_jucator(jid)
            invalideaza_cache()
            st.rerun()


# ----------------------------------------------------------------------
# 5. Comparatie intre doi jucatori
# ----------------------------------------------------------------------
def pagina_comparatie():
    st.header("Comparație între doi jucători")
    jucatori = incarca_jucatori()
    if len(jucatori) < 2:
        st.info("Ai nevoie de cel puțin 2 jucători în baza de date.")
        return

    nume_map = {nume: jid for jid, nume in jucatori}
    nume_lista = list(nume_map)
    c1, c2 = st.columns(2)
    n1 = c1.selectbox("Primul jucător", nume_lista, index=0)
    n2 = c2.selectbox("Al doilea jucător", nume_lista, index=1)
    if n1 == n2:
        st.warning("Alege doi jucători diferiți.")
        return

    df1 = incarca_sezoane(nume_map[n1])
    df2 = incarca_sezoane(nume_map[n2])
    if df1.empty or df2.empty:
        st.error("Unul dintre jucători nu are sezoane în baza de date.")
        return

    st.subheader("Peak seasons")
    # obtine_clasament e sortat descrescator dupa scor => primul rand = peak
    st.dataframe(
        pd.concat([df1.iloc[[0]], df2.iloc[[0]]]).drop(columns="An"),
        hide_index=True,
    )

    st.subheader("Medii și totaluri carieră")
    rez1 = genereaza_rezumat_comparativ(df1.drop(columns="An").to_dict("records"))
    rez2 = genereaza_rezumat_comparativ(df2.drop(columns="An").to_dict("records"))
    st.dataframe(pd.DataFrame([rez1, rez2]), hide_index=True)

    both = pd.concat([df1, df2])

    g1, g2 = st.columns(2)
    cu_varsta = both[both["Varsta"] > 0].sort_values("Varsta")
    if not cu_varsta.empty:
        fig1 = px.line(
            cu_varsta, x="Varsta", y="Scor", color="Jucator", markers=True,
            hover_data=["Sezon", "Echipa"], title="Scor în funcție de vârstă",
        )
        g1.plotly_chart(fig1)
    else:
        g1.info("Vârsta nu e disponibilă în date.")

    tot = (
        both.groupby("Jucator")[["Meciuri", "Goluri", "Assisturi"]].sum().reset_index()
        .melt(id_vars="Jucator", var_name="Statistică", value_name="Total")
    )
    fig2 = px.bar(tot, x="Statistică", y="Total", color="Jucator",
                  barmode="group", title="Totaluri în carieră")
    g2.plotly_chart(fig2)


# ----------------------------------------------------------------------
# 6. Navigatie
# ----------------------------------------------------------------------
PAGINI = {
    "📥 Import": pagina_import,
    "🏆 Clasament": pagina_clasament,
    "👤 Jucător": pagina_jucator,
    "⚔️ Comparație": pagina_comparatie,
}

st.sidebar.title("⚽ PRIMEXI")
alegere = st.sidebar.radio("Navigare", list(PAGINI), label_visibility="collapsed")
PAGINI[alegere]()