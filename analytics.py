import unicodedata
from config import COEFICIENTI_CAMPIONAT, COEFICIENT_IMPLICIT
from database import obtine_sezoane_brute


def _normalizeaza_text(text):
    norm = unicodedata.normalize("NFKD", str(text or ""))
    fara_diacritice = "".join(ch for ch in norm if not unicodedata.combining(ch))
    return " ".join(fara_diacritice.lower().split())


_HARTA_COEFICIENTI_NORM = {
    _normalizeaza_text(campionat): coef
    for campionat, coef in COEFICIENTI_CAMPIONAT.items()
}


def obtine_coeficient_campionat(campionat):
    if not campionat:
        return COEFICIENT_IMPLICIT
    if campionat in COEFICIENTI_CAMPIONAT:
        return COEFICIENTI_CAMPIONAT[campionat]
    return _HARTA_COEFICIENTI_NORM.get(_normalizeaza_text(campionat), COEFICIENT_IMPLICIT)


def calculeaza_scor(row):
    total_ga = row["Goluri"] + row["Assisturi"]
    row["Min/GA"] = round(row["Minute"] / total_ga, 1) if total_ga > 0 else 0

    puncte_baza = (
        row["Rating"] * 15
        + row["Goluri"] * 2.5
        + row["Assisturi"] * 1.8
        + row["Trofee_ind"] * 12
        + row["Trofee_ech"] * 6
        + (row["Pase_cheie"] * 0.3)
        + (row["Pase_reusite"] * 0.02)
    )
    mult = obtine_coeficient_campionat(row.get("Campionat"))
    row["Coeficient"] = mult
    row["Scor_Baza"] = round(puncte_baza, 2)
    row["Scor"] = round(puncte_baza * mult, 2)
    return row


def obtine_clasament(jucator_id=None):
    sezoane = obtine_sezoane_brute(jucator_id)
    calculate = [calculeaza_scor(s) for s in sezoane]
    return sorted(calculate, key=lambda x: x["Scor"], reverse=True)


def genereaza_rezumat_comparativ(sezoane_jucator):
    n_sezoane = len({x["Sezon"] for x in sezoane_jucator})
    nume = sezoane_jucator[0]["Jucator"]
    tot_goluri = sum(x["Goluri"] for x in sezoane_jucator)
    tot_assist = sum(x["Assisturi"] for x in sezoane_jucator)
    tot_min = sum(x["Minute"] for x in sezoane_jucator)

    return {
        "Jucator": nume,
        "Sezoane": n_sezoane,
        "Total Goluri": tot_goluri,
        "Total Assisturi": tot_assist,
        "Trofee Ind": sum(x["Trofee_ind"] for x in sezoane_jucator),
        "Trofee Ech": sum(x["Trofee_ech"] for x in sezoane_jucator),
        "Medie Rating": round(sum(x["Rating"] for x in sezoane_jucator) / len(sezoane_jucator), 2),
        "Eficienta (Min/GA)": round(tot_min / (tot_goluri + tot_assist), 1) if (tot_goluri + tot_assist) else 0,
        "Coef Mediu Campionat": round(sum(x["Coeficient"] for x in sezoane_jucator) / len(sezoane_jucator), 2),
        "Scor Brut Mediu/Sezon": round(sum(x["Scor_Baza"] for x in sezoane_jucator) / n_sezoane, 2),
        "Scor Mediu/Sezon": round(sum(x["Scor"] for x in sezoane_jucator) / n_sezoane, 2),
    }
