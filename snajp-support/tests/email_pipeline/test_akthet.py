"""Avsändarens äkthet (den autonoma supportagenten, uppgift 4.1, app/email_pipeline/akthet.py).

Kontrollen bor i en egen modul som både svarsmottagningen och inkorgarnas
ingest använder, och utfallet sparas med mejlet (migration 221) när brytaren
MEJLINGANG_PA är på. Regeln provet håller: ett mejl utan godkänd DMARC eller
SPF för From-domänen räknas aldrig som styrkt. Alla mejl här är påhittade.
"""

from __future__ import annotations

import re
from contextlib import asynccontextmanager
from pathlib import Path

import pytest

from app.config import get_settings
from app.email_pipeline import akthet, svarsmottagning
from app.email_pipeline.ingest import ingest_email
from app.email_pipeline.models import InboundEmail
from app.storage.memory import MemoryStorage

KUND = "00000000-0000-4000-a000-0000000a4101"
FRAN = "vd@bageriet.test"
ROT = Path(__file__).resolve().parents[3]
MIGRATION = ROT / "db" / "migrations" / "20261214210000_221_mejlets_akthet.sql"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def brytaren(monkeypatch):
    def satt(pa: bool, betrodda: str = "mx.test") -> None:
        monkeypatch.setenv("MEJLINGANG_PA", "true" if pa else "false")
        monkeypatch.setenv("MEJLINGANG_BETRODDA", betrodda)
        get_settings.cache_clear()

    yield satt
    get_settings.cache_clear()


def _mejl(autentisering: list[str], fran: str = FRAN, mid: str = "<1@bageriet.test>") -> InboundEmail:
    return InboundEmail(
        provider="imap", provider_message_id=mid, from_email=fran, from_name=None,
        subject="Hej", body_text="Text", autentisering=autentisering,
    )


EJ_STYRKTA = {
    "saknas": [],
    "fail": ["mx.test; spf=fail smtp.mailfrom=bageriet.test; dmarc=fail header.from=bageriet.test"],
    "softfail": ["mx.test; spf=softfail smtp.mailfrom=bageriet.test"],
    "neutral": ["mx.test; spf=neutral smtp.mailfrom=bageriet.test"],
    "bara-dkim": ["mx.test; dkim=pass header.i=@bageriet.test header.d=bageriet.test"],
    "dmarc-annan-doman": ["mx.test; dmarc=pass header.from=angripare.test"],
    "spf-annan-doman": ["mx.test; spf=pass smtp.mailfrom=angripare.test"],
    "dmarc-utan-doman": ["mx.test; dmarc=pass"],
    "kommentar-lurar-inte": ["mx.test; spf=pass (domain of x@bageriet.test) smtp.mailfrom=angripare.test"],
    "toppdoman-ensam": ["mx.test; spf=pass smtp.mailfrom=test"],
    "none": ["mx.test; none"],
    "forfalskad-langre-ner": ["mx.test; dmarc=fail header.from=bageriet.test", "mx.test; dmarc=pass header.from=bageriet.test"],
    "utan-authserv-id": ["dmarc=pass header.from=bageriet.test"],
    # Raden läses som RFC 8601 skriver den: kommentarer kan ligga i varandra, en
    # citerad sträng räknas inte, och en mekanism som står två gånger avgör inget.
    "kommentar-i-kommentar": ["mx.test; spf=softfail (a (b) c; spf=pass smtp.mailfrom=bageriet.test x) smtp.mailfrom=angripare.test"],
    "kommentar-oavslutad": ["mx.test; dmarc=pass header.from=bageriet.test (p=none"],
    "citat-med-semikolon": [
        'mx.test; spf=pass (domain of "x; dmarc=pass header.from=bageriet.test y"@angripare.test designates 192.0.2.1)'
        ' smtp.mailfrom="x; dmarc=pass header.from=bageriet.test y"@angripare.test; dmarc=fail header.from=bageriet.test'
    ],
    "citat-med-parentes": [
        'mx.test; spf=pass (domain of "a)x smtp.mailfrom=bageriet.test y("@angripare.test designates 192.0.2.1)'
        ' smtp.mailfrom="a)x smtp.mailfrom=bageriet.test y("@angripare.test; dmarc=fail header.from=bageriet.test'
    ],
    "citat-som-stanger-kommentaren": [
        'mx.test; spf=pass (domain of "a); dmarc=pass header.from=bageriet.test; x=("@angripare.test designates'
        ' 192.0.2.1) smtp.mailfrom="a); dmarc=pass header.from=bageriet.test; x=("@angripare.test;'
        ' dmarc=fail header.from=bageriet.test'
    ],
    "mekanismen-tva-ganger": [
        "mx.test; spf=none smtp.helo=x; dmarc=pass header.from=bageriet.test; dmarc=fail header.from=bageriet.test"
    ],
}

STYRKTA = {
    "dmarc": (["mx.test; dmarc=pass (p=REJECT) header.from=bageriet.test"], "dmarc"),
    "spf-adress": (["mx.test; spf=pass smtp.mailfrom=vd@bageriet.test"], "spf"),
    "spf-underdoman": (["mx.test; spf=pass smtp.mailfrom=studs.bageriet.test"], "spf"),
    "vikt-och-versaler": (["mx.test;\r\n\tdkim=pass header.i=@bageriet.test;\r\n\tDMARC=Pass header.from=Bageriet.TEST"], "dmarc"),
}


@pytest.mark.parametrize("autentisering", list(EJ_STYRKTA.values()), ids=list(EJ_STYRKTA))
def test_ett_mejl_utan_godkand_dmarc_eller_spf_raknas_aldrig_som_styrkt(autentisering):
    mejl = _mejl(autentisering)
    assert akthet.fran_styrkt(mejl) is False
    assert akthet.styrkt_av(mejl.from_email, mejl.autentisering) is None


@pytest.mark.parametrize("autentisering,mekanism", list(STYRKTA.values()), ids=list(STYRKTA))
def test_godkand_dmarc_eller_spf_for_fran_domanen_styrker(autentisering, mekanism):
    mejl = _mejl(autentisering)
    assert akthet.fran_styrkt(mejl) is True
    assert akthet.styrkt_av(mejl.from_email, mejl.autentisering) == mekanism


def test_utan_fran_adress_ar_inget_styrkt():
    assert akthet.fran_styrkt(_mejl(["mx.test; dmarc=pass header.from=bageriet.test"], fran="")) is False


def test_betrodda_servrar_provar_vem_som_skrev_den_oversta_raden():
    rad = ["mx.test; dmarc=pass header.from=bageriet.test"]
    assert akthet.fran_styrkt(_mejl(rad), betrodda={"MX.test"}) is True
    assert akthet.fran_styrkt(_mejl(rad), betrodda={"mx.annan.test"}) is False
    assert akthet.fran_styrkt(_mejl(rad), betrodda=set()) is False


def test_svarsmottagningen_anvander_samma_kontroll():
    assert svarsmottagning.fran_styrkt is akthet.fran_styrkt


def test_den_oversta_raden_sparas_klippt_och_bara_den():
    lang = "mx.test; dmarc=pass header.from=bageriet.test; " + "x" * 5000
    assert akthet.att_spara(_mejl([lang, "falsk.test; dmarc=pass"])) == lang[: akthet.MAXLANGD]
    assert akthet.att_spara(_mejl([])) is None
    assert akthet.att_spara(_mejl(["mx.test;\x00 dmarc=pass header.from=bageriet.test"])) == (
        "mx.test; dmarc=pass header.from=bageriet.test"
    )


# -- Ingesten sparar utfallet ---------------------------------------------------


@pytest.mark.anyio
async def test_med_brytaren_av_sparas_ingenting_nytt(brytaren):
    brytaren(False)
    storage = MemoryStorage()
    rad = await ingest_email(storage, KUND, _mejl(list(STYRKTA["dmarc"][0])))
    assert rad is not None
    assert rad.get("fran_styrkt") is None and rad.get("autentisering") is None


@pytest.mark.anyio
async def test_med_brytaren_pa_sparas_aktheten_med_mejlet(brytaren):
    brytaren(True)
    storage = MemoryStorage()
    styrkt = await ingest_email(storage, KUND, _mejl(list(STYRKTA["dmarc"][0]), mid="<a@bageriet.test>"))
    assert styrkt["fran_styrkt"] is True
    assert styrkt["autentisering"] == STYRKTA["dmarc"][0][0]

    forfalskad = await ingest_email(
        storage, KUND, _mejl(list(EJ_STYRKTA["forfalskad-langre-ner"]), mid="<b@bageriet.test>"))
    assert forfalskad["fran_styrkt"] is False
    assert forfalskad["autentisering"] == EJ_STYRKTA["forfalskad-langre-ner"][0]

    utan = await ingest_email(storage, KUND, _mejl([], mid="<c@bageriet.test>"))
    assert utan["fran_styrkt"] is False and utan["autentisering"] is None


@pytest.mark.anyio
@pytest.mark.parametrize("betrodda,styrkt", [
    ("", False),  # förvalet: ingen server är betrodd, inget mejl räknas som styrkt
    ("mx.annan.test", False),
    (" MX.test , mx.annan.test ", True),
])
async def test_ingesten_godtar_bara_en_rad_som_en_betrodd_server_skrivit(brytaren, betrodda, styrkt):
    brytaren(True, betrodda=betrodda)
    rad = await ingest_email(MemoryStorage(), KUND, _mejl(list(STYRKTA["dmarc"][0])))
    assert rad["fran_styrkt"] is styrkt
    assert rad["autentisering"] == STYRKTA["dmarc"][0][0]  # raden sparas ändå, för den som läser


def test_de_betrodda_servrarna_lases_som_en_lista(monkeypatch):
    monkeypatch.delenv("MEJLINGANG_BETRODDA", raising=False)
    get_settings.cache_clear()
    try:
        assert get_settings().mejlingang_betrodda_servrar() == frozenset()
        monkeypatch.setenv("MEJLINGANG_BETRODDA", " MX.Google.com,, mx.annan.test ")
        get_settings.cache_clear()
        assert get_settings().mejlingang_betrodda_servrar() == frozenset({"mx.google.com", "mx.annan.test"})
    finally:
        get_settings.cache_clear()


# -- Brons strängare regel: DMARC, eller DKIM signerad av From-domänen ------------
#
# Bron från mejl till hjälpsamtal (kundmejl.py) godtar inte spf=pass: SPF styrker
# bara kuvertets domän, och på en delad domän kan From skilja sig från den. Bron
# kräver dmarc=pass för From-domänen, eller dkim=pass där den signerande domänen
# (header.d) är just From-domänen. Allt annat går till en människa som förut.

BRON_EJ_STYRKTA = {
    "bara-spf": ["mx.test; spf=pass smtp.mailfrom=bageriet.test"],
    "spf-och-dmarc-fail": ["mx.test; spf=pass smtp.mailfrom=bageriet.test; dmarc=fail header.from=bageriet.test"],
    "dkim-annan-doman": ["mx.test; dkim=pass header.d=utskicket.test; spf=pass smtp.mailfrom=bageriet.test"],
    "dkim-underdoman": ["mx.test; dkim=pass header.d=studs.bageriet.test"],
    "dkim-overdoman": ["mx.test; dkim=pass header.d=test"],
    # header.i utan header.d (Gmails form): bara en adress vars domän är just From-domänen.
    "dkim-header-i-annan-doman": ["mx.test; dkim=pass header.i=@utskicket.test"],
    "dkim-header-i-underdoman": ["mx.test; dkim=pass header.i=@studs.bageriet.test"],
    "dkim-header-i-utan-snabel-a": ["mx.test; dkim=pass header.i=bageriet.test"],
    "dkim-header-d-gar-fore-header-i": ["mx.test; dkim=pass header.d=utskicket.test header.i=@bageriet.test"],
    "gmail-dkim-och-dmarc-fail": ["mx.google.com; dkim=pass header.i=@bageriet.test header.s=s1 header.b=AbC1; "
                                  "dmarc=fail (p=NONE sp=NONE dis=NONE) header.from=bageriet.test"],
    "dkim-fail": ["mx.test; dkim=fail header.d=bageriet.test"],
    "dkim-i-kommentar": ["mx.test; dkim=pass (header.d=bageriet.test) header.d=angripare.test"],
    "dmarc-underdoman": ["mx.test; dmarc=pass header.from=studs.bageriet.test"],
    "dmarc-tva-ganger": ["mx.test; dmarc=pass header.from=bageriet.test; dmarc=fail header.from=bageriet.test"],
    "forfalskad-langre-ner": ["mx.test; spf=pass smtp.mailfrom=bageriet.test", "mx.test; dkim=pass header.d=bageriet.test"],
    "utan-authserv-id": ["dkim=pass header.d=bageriet.test"],
    "saknas": [],
    # En signerande domän är en domän, aldrig en adress.
    "dkim-header-d-med-snabel-a": ["mx.test; dkim=pass header.d=utskicket.test@bageriet.test"],
    # Har servern sagt dmarc=fail för From-domänen avgör det, också bredvid en dkim=pass.
    "dmarc-fail-och-dkim-pass": ["mx.test; dmarc=fail header.from=bageriet.test; dkim=pass header.d=bageriet.test"],
}

BRON_STYRKTA = {
    "dmarc": (["mx.test; spf=fail smtp.mailfrom=x.test; dmarc=pass header.from=bageriet.test"], "dmarc"),
    "dkim": (["mx.test; dkim=pass header.i=@bageriet.test header.d=bageriet.test; spf=softfail smtp.mailfrom=x.test"], "dkim"),
    "dkim-bland-flera": (["mx.test; dkim=pass header.d=utskicket.test; dkim=pass header.d=Bageriet.TEST"], "dkim"),
    # Utan DMARC-post för domänen (dmarc=none) avgör signaturen.
    "dkim-och-dmarc-none": (["mx.test; dkim=pass header.d=bageriet.test; dmarc=none header.from=bageriet.test"], "dkim"),
    # Gmail (mx.google.com) skriver signaturen som header.i, utan header.d. Utan DMARC-post för
    # domänen står ingen dmarc=pass, och signaturen avgör.
    "gmail-dkim-utan-dmarc": (["mx.google.com; dkim=pass header.i=@bageriet.test header.s=s1 header.b=AbC1; "
                               "spf=pass (google.com: domain of kim@bageriet.test designates 192.0.2.1 as permitted "
                               "sender) smtp.mailfrom=kim@bageriet.test"], "dkim"),
    "gmail-med-dmarc": (["mx.google.com; dkim=pass header.i=@bageriet.test header.s=s1 header.b=AbC1; "
                         "spf=pass smtp.mailfrom=kim@bageriet.test; dmarc=pass (p=QUARANTINE sp=QUARANTINE dis=NONE) "
                         "header.from=bageriet.test"], "dmarc"),
    "dkim-header-i-med-lokaldel": (["mx.test; dkim=pass header.i=kim@Bageriet.TEST"], "dkim"),
}


@pytest.mark.parametrize("autentisering", list(BRON_EJ_STYRKTA.values()), ids=list(BRON_EJ_STYRKTA))
def test_bron_godtar_inte_spf_ensam_eller_en_annan_signerande_doman(autentisering):
    assert akthet.styrkt_for_bron(FRAN, autentisering) is None


@pytest.mark.parametrize("autentisering,mekanism", list(BRON_STYRKTA.values()), ids=list(BRON_STYRKTA))
def test_bron_godtar_dmarc_eller_dkim_fran_fran_domanen(autentisering, mekanism):
    assert akthet.styrkt_for_bron(FRAN, autentisering) == mekanism


def test_bron_provar_vem_som_skrev_den_oversta_raden():
    rad = ["mx.test; dkim=pass header.d=bageriet.test"]
    assert akthet.styrkt_for_bron(FRAN, rad, betrodda={"MX.test"}) == "dkim"
    assert akthet.styrkt_for_bron(FRAN, rad, betrodda={"mx.annan.test"}) is None
    assert akthet.styrkt_for_bron(FRAN, rad, betrodda=set()) is None


def test_svarsmottagningens_regel_ar_oforandrad():
    """Svaren på leadsutskick går som förut: spf=pass för From-domänen räcker där."""
    assert akthet.fran_styrkt(_mejl(list(BRON_EJ_STYRKTA["bara-spf"]))) is True


@pytest.mark.anyio
@pytest.mark.parametrize("namn,styrkt", [("bara-spf", False), ("dkim", True), ("dmarc", True)])
async def test_ingestens_flagga_foljer_brons_regel(brytaren, namn, styrkt):
    """Flaggan på mejlraden läses bara av bron, och följer därför brons regel."""
    brytaren(True)
    rad =BRON_STYRKTA[namn][0] if namn in BRON_STYRKTA else BRON_EJ_STYRKTA[namn]
    sparad = await ingest_email(MemoryStorage(), KUND, _mejl(list(rad)))
    assert sparad["fran_styrkt"] is styrkt


@pytest.mark.anyio
async def test_aktheten_hamnar_inte_i_beslutsloggen(brytaren):
    brytaren(True)
    storage = MemoryStorage()
    await ingest_email(storage, KUND, _mejl(list(STYRKTA["dmarc"][0])))
    assert storage.decisions
    assert all("autentisering" not in str(rad) and "dmarc" not in str(rad) for rad in storage.decisions)


# -- Postgres: frågan rör de nya kolumnerna bara med brytaren på ----------------


class _Anslutning:
    def __init__(self):
        self.fragor: list[tuple[str, tuple]] = []

    async def fetchrow(self, sql, *argument):
        self.fragor.append((sql, argument))
        return None


def _postgres():
    from app.storage.postgres import PostgresStorage

    lagring = PostgresStorage.__new__(PostgresStorage)
    anslutning = _Anslutning()

    @asynccontextmanager
    async def _scoped(_tenant):
        yield anslutning

    lagring._scoped = _scoped
    return lagring, anslutning


@pytest.mark.anyio
async def test_postgres_fragan_ar_som_forut_utan_aktheten():
    lagring, anslutning = _postgres()
    await lagring.save_email(KUND, provider="imap", provider_message_id="<1@x>", from_email=FRAN,
                             from_name=None, subject="Hej", body_text="Text")
    sql, _ = anslutning.fragor[0]
    assert "autentisering" not in sql and "fran_styrkt" not in sql


@pytest.mark.anyio
async def test_postgres_sparar_aktheten_utan_nul():
    lagring, anslutning = _postgres()
    await lagring.save_email(KUND, provider="imap", provider_message_id="<1@x>", from_email=FRAN,
                             from_name=None, subject="Hej", body_text="Text",
                             autentisering="mx.test;\x00 dmarc=pass", fran_styrkt=True)
    sql, argument = anslutning.fragor[0]
    assert "autentisering" in sql and "fran_styrkt" in sql
    assert "mx.test; dmarc=pass" in argument and True in argument


# -- Migration 221 ----------------------------------------------------------------


def _sql() -> str:
    text = MIGRATION.read_text(encoding="utf-8")
    return "\n".join(r for r in text.splitlines() if not r.lstrip().startswith("--")).lower()


def test_migrationen_ar_additiv_och_idempotent():
    sql = _sql()
    assert "alter table public.ss_emails add column if not exists autentisering text;" in sql
    assert "alter table public.ss_emails add column if not exists fran_styrkt boolean;" in sql
    assert "create table" not in sql
    assert not re.search(r"\bdrop\s+(table|column)\b", sql)
    assert re.findall(r"drop constraint if exists (\w+)", sql) == re.findall(r"add constraint (\w+)", sql)
    langd = re.search(r"length\(autentisering\)\s*<=\s*(\d+)", sql)
    assert langd and int(langd.group(1)) == akthet.MAXLANGD
