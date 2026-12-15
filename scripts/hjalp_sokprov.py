#!/usr/bin/env python3
"""Hittar kundernas frågor rätt hjälpartikel? Provet på två sekunder, mot en lokal Postgres.

    python scripts/hjalp_sokprov.py          # missar och bräckliga träffar
    python scripts/hjalp_sokprov.py --visa   # varje fråga med artikelns plats
    python scripts/hjalp_sokprov.py --vagar  # vägarna i facit och artiklarna mot funktionsgrafen, utan databas

## Varför skriptet finns

Hjälpens artiklar (snajp-support/app/tenants/snajp_hjalp.py och snajp_hjalp_crm.py)
söks med svensk fulltext, och frågorna i snajp-support/tests/sokfragor.py prövas
mot en riktig Postgres i CI-jobbet `databas`. Minnets sökning i den vanliga
sviten räknar bara gemensamma ord och säger ingenting om rangen. En ny artikel
kan därför tränga undan en gammal utan att något lokalt test faller: när
supportens sex artiklar skrevs 2026-12-02 slutade "Vad händer när jag väljer Ej
svar?" hitta ringlistans artikel, och det syntes först här.

## Vad det mäter

Samma fråga som `PostgresStorage._sok_fulltext` (app/storage/postgres.py) och
samma `tsvector` som kolumnen `search_tsv` (db/migrations/002), i en TEMP-tabell
som försvinner med anslutningen. Inget schema behövs och ingenting sparas.
Sedan agentens väg: de åtta bästa, urvalet efter gränssnitt, de tre första.

En träff är BRÄCKLIG när den väntade artikeln delar rang med den första som föll
utanför: ordningen bland lika rang är godtycklig och kan bli en annan i CI.

Skriptet ersätter inte CI-jobbet. Det efterbildar frågan, och `kontrollera_kallan`
vägrar köra om sökningen i postgres.py inte längre ser ut som den gjorde när
efterbildningen skrevs. Embeddings ingår inte: i drift är det fulltexten som körs.

Ansluter bara till en lokal databas (LOKAL_DSN, annars lokal_stack.py:s öppna
förval). Adressen skrivs aldrig ut.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

HAR = Path(__file__).resolve().parent
ROT = HAR.parent
sys.path.insert(0, str(ROT / "snajp-support"))

from app.tenants import snajp_hjalp  # noqa: E402


def _facit():
    """Facit läses som fil: `tests` är ett annat paket när rotens svit importerar skriptet."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("hjalp_sokfragor", ROT / "snajp-support/tests/sokfragor.py")
    modul = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(modul)  # type: ignore[union-attr]
    return modul


def _fragorna() -> list[tuple[str, str, str]]:
    return list(_facit().HJALPFRAGOR)


HJALPFRAGOR = _fragorna()
#: Svar med vägar i, och om de håller mot funktionsgrafen (planen för den autonoma supportagenten, fas 7).
VAGFACIT: list[tuple[str, bool]] = list(_facit().VAGFACIT)


def vagprov() -> list[str]:
    """Vägarna mot funktionsgrafen: varje svar i VAGFACIT ska hålla eller fällas som facit säger,
    och varje väg i en artikel om Snajp CRM ska stå i grafen. Ingen databas behövs."""
    from app.tenants import hjalp_funktionsgraf

    fel = []
    for svar, haller in VAGFACIT:
        okanda = hjalp_funktionsgraf.okanda_vagar(svar)
        if (not okanda) != haller:
            fel.append(f"facit: {svar!r} ska {'hålla' if haller else 'fällas'}, vägar utanför grafen: {okanda}")
    for artikel in snajp_hjalp.KB_ARTICLES:
        if artikel.get("yta") == snajp_hjalp.CRM:
            for vag in hjalp_funktionsgraf.okanda_vagar(f"{artikel['title']}\n{artikel['content']}"):
                fel.append(f"artikeln {artikel['title']!r}: {vag!r} står inte i funktionsgrafen")
    return fel

_LOKALA = {"localhost", "127.0.0.1", "::1"}

#: Bitarna av `_sok_fulltext` som efterbildningen nedan bygger på.
_KALLANS_DELAR = (
    "select lexeme from unnest(to_tsvector('swedish', $2))",
    "), ' | '",
    "ts_rank(k.search_tsv, to_tsquery('swedish', q.expr)) as rank",
    "order by rank desc",
)
_KOLUMNEN = "(to_tsvector('swedish', title || ' ' || content)) stored"

SQL = """
with q as (
  select array_to_string(array(select lexeme from unnest(to_tsvector('swedish', %s))), ' | ') as expr
)
select k.title, ts_rank(k.tsv, to_tsquery('swedish', q.expr)) as rank
from hjalp_sokprov k, q
where q.expr <> '' and k.tsv @@ to_tsquery('swedish', q.expr)
order by rank desc
"""


def _tak() -> tuple[int, int]:
    """(KB_URVALSTAK, KB_SOKTAK) ur support_agent.py, utan att importera backenden."""
    kalla = (ROT / "snajp-support/app/agent/support_agent.py").read_text(encoding="utf-8")
    return tuple(int(re.search(rf"^{namn} = (\d+)$", kalla, re.M).group(1)) for namn in ("KB_URVALSTAK", "KB_SOKTAK"))  # type: ignore[return-value]


def kontrollera_kallan() -> list[str]:
    """Det i källan som inte längre stämmer med efterbildningen. Tom lista: provet gäller."""
    fel = []
    postgres = " ".join((ROT / "snajp-support/app/storage/postgres.py").read_text(encoding="utf-8").split())
    for del_ in _KALLANS_DELAR:
        if del_ not in postgres:
            fel.append(f"app/storage/postgres.py bär inte längre: {del_}")
    schema = " ".join((ROT / "db/migrations/002_snajp_support.sql").read_text(encoding="utf-8").split())
    if _KOLUMNEN not in schema:
        fel.append("kolumnen search_tsv i db/migrations/002 ser inte ut som i provet")
    return fel


def sokfraga(sida: str, fraga: str) -> tuple[str | None, str]:
    """(gränssnitt, sökfrågan som agenten bygger den): frågan, och sidans namn när det pekar ut ett ämne."""
    yta, sidnamn = snajp_hjalp.plats(sida)
    ordet = snajp_hjalp.sokord(sidnamn)
    return yta, (f"{fraga} {ordet}" if ordet and ordet.casefold() not in fraga.casefold() else fraga)


def utfall(rader: list[tuple[str, float]], yta: str | None, vantad: str, *, urvalstak: int, soktak: int) -> tuple[str, str]:
    """("ok" | "miss" | "bracklig", förklaringen) för en fråga. `rader` är alla träffar, bäst först."""
    rang = dict(rader)
    hamtade = [{"title": t} for t, _ in rader[:urvalstak]]
    # Agentens urval: det andra gränssnittets artiklar bort, och plattformsadminens artiklar bort
    # (frågorna är kundernas; snajp_hjalp.urval utan lägesbild).
    synliga = [a["title"] for a in snajp_hjalp.urval(hamtade, yta)]
    tre = synliga[:soktak]
    if vantad not in tre:
        return "miss", f"fick {tre}"
    # Den första som föll utanför de tre, och den första som föll utanför de hämtade.
    utanfor = synliga[soktak] if len(synliga) > soktak else None
    nasta = rader[urvalstak][0] if len(rader) > urvalstak else None
    for granne in (utanfor, nasta):
        if granne and abs(rang[vantad] - rang[granne]) < 1e-6:
            return "bracklig", f"delar rang {rang[vantad]:.4f} med {granne!r}"
    return "ok", f"plats {tre.index(vantad) + 1}"


def _lokal_dsn() -> str:
    dsn = os.environ.get("LOKAL_DSN")
    if not dsn:
        kalla = (HAR / "lokal_stack.py").read_text(encoding="utf-8")
        dsn = re.search(r'os\.environ\.get\("LOKAL_DSN", "([^"]+)"\)', kalla).group(1)  # type: ignore[union-attr]
    delar = urlsplit(dsn)
    if delar.hostname not in _LOKALA:
        raise SystemExit("Provet körs bara mot en lokal databas. LOKAL_DSN pekar någon annanstans.")
    # Tabellen är temporär, så vilken databas som helst duger: 'postgres' finns alltid.
    return urlunsplit(delar._replace(path="/postgres"))


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    if "--vagar" in sys.argv[1:]:
        fel = vagprov()
        for rad in fel:
            print(rad)
        print(f"{len(VAGFACIT)} svar i facit, artiklarna om Snajp CRM: {len(fel)} fel.")
        return 1 if fel else 0
    fel = kontrollera_kallan()
    if fel:
        print("Sökningen har ändrats sedan provet skrevs. Rätta scripts/hjalp_sokprov.py först:")
        for rad in fel:
            print(f"  {rad}")
        return 2
    import psycopg2

    try:
        conn = psycopg2.connect(_lokal_dsn(), connect_timeout=5)
    except psycopg2.OperationalError as e:
        print(f"Ingen lokal Postgres svarade ({type(e).__name__}). python scripts/lokal_stack.py --kontrollera säger vad som saknas.")
        return 2
    urvalstak, soktak = _tak()
    visa = "--visa" in sys.argv[1:]
    missar: list[str] = []
    brackliga: list[str] = []
    try:
        with conn.cursor() as cur:
            cur.execute(
                "create temp table hjalp_sokprov (title text, content text, "
                "tsv tsvector generated always as (to_tsvector('swedish', title || ' ' || content)) stored)"
            )
            cur.executemany(
                "insert into hjalp_sokprov (title, content) values (%s, %s)",
                [(a["title"], a["content"]) for a in snajp_hjalp.artiklar_for()],
            )
            for sida, fraga, vantad in HJALPFRAGOR:
                yta, fragan = sokfraga(sida, fraga)
                cur.execute(SQL, (fragan,))
                dom, varfor = utfall([(t, float(r)) for t, r in cur.fetchall()], yta, vantad, urvalstak=urvalstak, soktak=soktak)
                rad = f"{sida} {fraga!r}: {vantad!r} {varfor}"
                if dom == "miss":
                    missar.append(rad)
                elif dom == "bracklig":
                    brackliga.append(rad)
                elif visa:
                    print(f"ok       {rad}")
    finally:
        conn.close()  # TEMP-tabellen försvinner med anslutningen; inget är sparat.
    for rad in missar:
        print(f"MISS     {rad}")
    for rad in brackliga:
        print(f"BRÄCKLIG {rad}")
    print(f"\n{len(HJALPFRAGOR)} frågor: {len(missar)} missar, {len(brackliga)} bräckliga.")
    if missar or brackliga:
        print("En artikel saknar orden kunden använder. Rätta artikeln, inte frågan.")
    return 1 if missar or brackliga else 0


if __name__ == "__main__":
    sys.exit(main())
