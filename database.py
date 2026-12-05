import sqlite3
from config import DB_PATH


def conectare():
    return sqlite3.connect(DB_PATH)


def _migreaza_jucatori(cursor):
    coloane = {rand[1] for rand in cursor.execute("PRAGMA table_info(jucatori)")}
    if "poza_url" not in coloane:
        cursor.execute("ALTER TABLE jucatori ADD COLUMN poza_url TEXT")


def _migreaza_sezoane(cursor):
    row = cursor.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='sezoane'"
    ).fetchone()
    if not row or not row[0]:
        return

    sql_def = row[0].replace(" ", "").lower()
    if "unique(jucator_id,sezon_an,echipa,campionat)" in sql_def:
        return

    cursor.execute("""
        CREATE TABLE sezoane_nou (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            jucator_id INTEGER NOT NULL,
            sezon_an TEXT NOT NULL,
            echipa TEXT NOT NULL,
            campionat TEXT NOT NULL,
            meciuri INTEGER,
            goluri INTEGER,
            assisturi INTEGER,
            pase_reusite INTEGER,
            pase_cheie INTEGER,
            minute INTEGER,
            rating REAL,
            trofee_ind INTEGER DEFAULT 0,
            trofee_ech INTEGER DEFAULT 0,
            varsta INTEGER,
            UNIQUE(jucator_id, sezon_an, echipa, campionat),
            FOREIGN KEY (jucator_id) REFERENCES jucatori (id)
        )
    """)
    cursor.execute("""
        INSERT OR REPLACE INTO sezoane_nou (
            id, jucator_id, sezon_an, echipa, campionat, meciuri, goluri,
            assisturi, pase_reusite, pase_cheie, minute, rating,
            trofee_ind, trofee_ech, varsta
        )
        SELECT
            id, jucator_id, sezon_an, echipa, campionat, meciuri, goluri,
            assisturi, pase_reusite, pase_cheie, minute, rating,
            trofee_ind, trofee_ech, varsta
        FROM sezoane
    """)
    cursor.execute("DROP TABLE sezoane")
    cursor.execute("ALTER TABLE sezoane_nou RENAME TO sezoane")


def initializeaza_db():
    conn = conectare()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS jucatori (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nume TEXT UNIQUE NOT NULL,
            poza_url TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS sezoane (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            jucator_id INTEGER NOT NULL,
            sezon_an TEXT NOT NULL,
            echipa TEXT NOT NULL,
            campionat TEXT NOT NULL,
            meciuri INTEGER,
            goluri INTEGER,
            assisturi INTEGER,
            pase_reusite INTEGER,
            pase_cheie INTEGER,
            minute INTEGER,
            rating REAL,
            trofee_ind INTEGER DEFAULT 0,
            trofee_ech INTEGER DEFAULT 0,
            varsta INTEGER,
            UNIQUE(jucator_id, sezon_an, echipa, campionat),
            FOREIGN KEY (jucator_id) REFERENCES jucatori (id)
        )
    """)

    _migreaza_jucatori(cursor)
    _migreaza_sezoane(cursor)
    conn.commit()
    conn.close()


def salveaza_jucator_si_sezoane(nume_jucator, lista_sezoane, poza_url=None):
    conn = conectare()
    cursor = conn.cursor()

    cursor.execute("INSERT OR IGNORE INTO jucatori (nume) VALUES (?)", (nume_jucator,))
    cursor.execute("SELECT id FROM jucatori WHERE nume = ?", (nume_jucator,))
    jucator_id = cursor.fetchone()[0]

    if poza_url:
        cursor.execute("UPDATE jucatori SET poza_url = ? WHERE id = ?", (poza_url, jucator_id))

    for s in lista_sezoane:
        cursor.execute("""
            INSERT OR REPLACE INTO sezoane (
                jucator_id, sezon_an, echipa, campionat, meciuri, goluri,
                assisturi, pase_reusite, pase_cheie, minute, rating,
                trofee_ind, trofee_ech, varsta
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            jucator_id, s["sezon_an"], s["echipa"], s["campionat"],
            s["meciuri"], s["goluri"], s["assisturi"], s["pase_reusite"],
            s["pase_cheie"], s["minute"], s["rating"],
            s.get("trofee_ind", 0), s.get("trofee_ech", 0), s["varsta"]
        ))

    conn.commit()
    conn.close()


def obtine_jucatori():
    conn = conectare()
    jucatori = conn.execute("SELECT id, nume FROM jucatori ORDER BY nume ASC").fetchall()
    conn.close()
    return jucatori


def obtine_jucatori_cu_poza():
    conn = conectare()
    jucatori = conn.execute("SELECT id, nume, poza_url FROM jucatori ORDER BY nume ASC").fetchall()
    conn.close()
    return jucatori


def obtine_sezoane_brute(jucator_id=None):
    conn = conectare()
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    query = """
        SELECT s.id AS ID_Sezon, j.nume AS Jucator, s.sezon_an AS Sezon,
               s.echipa AS Echipa, s.campionat AS Campionat, s.meciuri AS Meciuri,
               s.goluri AS Goluri, s.assisturi AS Assisturi,
               s.pase_reusite AS Pase_reusite, s.pase_cheie AS Pase_cheie,
               s.minute AS Minute, s.rating AS Rating,
               s.trofee_ind AS Trofee_ind, s.trofee_ech AS Trofee_ech, s.varsta AS Varsta
        FROM sezoane s
        JOIN jucatori j ON s.jucator_id = j.id
    """
    params = []
    if jucator_id:
        query += " WHERE j.id = ?"
        params.append(jucator_id)

    query += " ORDER BY s.sezon_an DESC, s.meciuri DESC"

    cursor.execute(query, params)
    rezultate = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rezultate


def sterge_jucator(jucator_id):
    conn = conectare()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM sezoane WHERE jucator_id = ?", (jucator_id,))
    cursor.execute("DELETE FROM jucatori WHERE id = ?", (jucator_id,))
    sters = cursor.rowcount > 0
    conn.commit()
    conn.close()
    return sters