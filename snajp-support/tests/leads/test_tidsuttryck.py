"""Kodens tolk av tidsuttryck (planen 2026-12-04, del E steg 4).

En tabell på drygt 180 uttryck, ankrade i meddelandets tid, över
sommartidsbytena 2026-10-25 (klockan ställs tillbaka) och 2027-03-28
(klockan ställs fram). Förväntningarna är handskrivna i lokal tid; att den
lokala tiden blir rätt UTC-tid dagen klockan ställs om prövas för sig.

Korsprodukten är dagar × klockslag × två ankare, där varje dags datum och
varje klockslags tid är skrivna för hand. Fallen därefter prövar datum,
veckor, intervall, ärvda dagar och texter utan tid.
"""

from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pytest

from app.leads.tidsuttryck import tolka, tolka_ett

STHLM = ZoneInfo("Europe/Stockholm")

#: Torsdag före höstens byte (CEST, +2) och torsdag före vårens (CET, +1).
HOST = datetime(2026, 10, 22, 10, 15, tzinfo=STHLM)
VAR = datetime(2027, 3, 25, 10, 15, tzinfo=STHLM)

#: Dagen -> (datum från HOST, datum från VAR). Söndagarna är bytesdagarna.
DAGAR = {
    "imorgon": ("2026-10-23", "2027-03-26"),
    "i övermorgon": ("2026-10-24", "2027-03-27"),
    "på söndag": ("2026-10-25", "2027-03-28"),
    "måndag": ("2026-10-26", "2027-03-29"),
    "nästa tisdag": ("2026-10-27", "2027-03-30"),
    "tomorrow": ("2026-10-23", "2027-03-26"),
    "on Sunday": ("2026-10-25", "2027-03-28"),
    "next Wednesday": ("2026-10-28", "2027-03-31"),
}

#: Klockslaget -> (start, slut, slag) i lokal tid, med mötets längd 30 minuter.
TIDER = {
    "kl 14": ("14:00", "14:30", "exakt"),
    "kl. 9.30": ("09:30", "10:00", "exakt"),
    "15:45": ("15:45", "16:15", "exakt"),
    "halv tre": ("14:30", "15:00", "exakt"),
    "kvart över tio": ("10:15", "10:45", "exakt"),
    "at 3pm": ("15:00", "15:30", "exakt"),
    "förmiddag": ("09:00", "12:00", "fonster"),
    "eftermiddag": ("13:00", "17:00", "fonster"),
    "mellan 09:30 och 12:00": ("09:30", "12:00", "fonster"),
    "lunch": ("12:00", "13:00", "fonster"),
}

KORS = [
    (ankare, f"{dag} {tid} funkar", datum[i], *TIDER[tid])
    for dag, datum in DAGAR.items()
    for tid in TIDER
    for i, ankare in enumerate((HOST, VAR))
]

#: (ankare, text, datum, start, slut, slag) — det första (eller enda) som tolkas.
ENSKILDA = [
    (HOST, "Imorgon förmiddag funkar mellan 09:30 - 12:00", "2026-10-23", "09:30", "12:00", "fonster"),
    (HOST, "Funkar den 27 oktober kl 13?", "2026-10-27", "13:00", "13:30", "exakt"),
    (HOST, "8 december kl 10 passar", "2026-12-08", "10:00", "10:30", "exakt"),
    (HOST, "Hur ser 8/12 kl 10 ut?", "2026-12-08", "10:00", "10:30", "exakt"),
    (HOST, "December 8 at 10am works", "2026-12-08", "10:00", "10:30", "exakt"),
    (HOST, "Vi föreslår 2026-12-08 kl 10:00", "2026-12-08", "10:00", "10:30", "exakt"),
    (HOST, "tisdag v. 50 kl 10", "2026-12-08", "10:00", "10:30", "exakt"),
    (HOST, "torsdag nästa vecka kl 9", "2026-10-29", "09:00", "09:30", "exakt"),
    (HOST, "next week Monday at 10", "2026-10-26", "10:00", "10:30", "exakt"),
    (HOST, "between 10 and 12 on Friday", "2026-10-23", "10:00", "12:00", "fonster"),
    (HOST, "How about Tuesday at 2:30 pm?", "2026-10-27", "14:30", "15:00", "exakt"),
    (HOST, "kl 16 idag", "2026-10-22", "16:00", "16:30", "exakt"),
    (HOST, "Kl 15 passar", "2026-10-22", "15:00", "15:30", "exakt"),
    (HOST, "fredag kvart i tre", "2026-10-23", "14:45", "15:15", "exakt"),
    (HOST, "fredag 9-11", "2026-10-23", "09:00", "11:00", "fonster"),
    (HOST, "fredag kl 13-14", "2026-10-23", "13:00", "14:00", "fonster"),
    (HOST, "tomorrow morning", "2026-10-23", "09:00", "12:00", "fonster"),
    (HOST, "fredag eftermiddag", "2026-10-23", "13:00", "17:00", "fonster"),
    (VAR, "Söndag kl 10 går bra", "2027-03-28", "10:00", "10:30", "exakt"),
    (VAR, "den 1 april kl 11", "2027-04-01", "11:00", "11:30", "exakt"),
    (VAR, "v. 13", "2027-03-29", "00:00", "00:00", "fonster"),
]


def _lokal(datum: str, klocka: str) -> datetime:
    return datetime.fromisoformat(f"{datum}T{klocka}").replace(tzinfo=STHLM)


@pytest.mark.parametrize("ankare,text,datum,start,slut,slag", KORS + ENSKILDA)
def test_tabellen(ankare, text, datum, start, slut, slag):
    tider = tolka(text, mottaget=ankare)
    assert tider, f"ingen tid ur {text!r}"
    forsta = tider[0]
    assert forsta.slag == slag, (text, forsta)
    assert forsta.start == _lokal(datum, start), (text, forsta)
    if text == "v. 13":
        # Ett veckofönster: måndag till lördag 00:00.
        assert forsta.slut == _lokal("2027-04-03", "00:00")
    else:
        assert forsta.slut == _lokal(datum, slut), (text, forsta)


def test_tabellen_ar_ungefar_150_uttryck():
    assert len(KORS + ENSKILDA) >= 150


@pytest.mark.parametrize("ankare,text,utc", [
    # Lördag 24 oktober: sommartid, +2.
    (HOST, "i övermorgon kl 14", "2026-10-24T12:00:00+00:00"),
    # Söndag 25 oktober: klockan har ställts tillbaka, +1.
    (HOST, "på söndag kl 14", "2026-10-25T13:00:00+00:00"),
    (HOST, "måndag kl 14", "2026-10-26T13:00:00+00:00"),
    # Lördag 27 mars: normaltid, +1.
    (VAR, "i övermorgon kl 10", "2027-03-27T09:00:00+00:00"),
    # Söndag 28 mars: klockan har ställts fram, +2.
    (VAR, "på söndag kl 10", "2027-03-28T08:00:00+00:00"),
])
def test_sommartiden_ger_ratt_utc(ankare, text, utc):
    assert tolka(text, mottaget=ankare)[0].start.astimezone(timezone.utc).isoformat() == utc


def test_uttrycken_raknas_fran_mottagandet_inte_fran_behandlingen():
    # Samma text, mottagen en dag senare, ger en dag senare.
    a = tolka_ett("imorgon kl 14", mottaget=HOST)
    b = tolka_ett("imorgon kl 14", mottaget=datetime(2026, 10, 23, 8, 0, tzinfo=timezone.utc))
    assert (b.start - a.start).days == 1


def test_ankaret_i_utc_tolkas_i_arbetsytans_zon():
    # 23:30 UTC den 22:a är redan den 23:e i Stockholm: imorgon är den 24:e.
    sent = datetime(2026, 10, 22, 23, 30, tzinfo=timezone.utc)
    assert tolka_ett("imorgon kl 10", mottaget=sent).start.date().isoformat() == "2026-10-24"
    # En annan tidszon i inställningarna.
    london = tolka_ett("imorgon kl 10", mottaget=sent, tidszon="Europe/London")
    assert london.start.utcoffset().total_seconds() == 3600


def test_ett_klockslag_utan_dag_arver_den_senast_namnda():
    tider = tolka("Vi kan på fredag. Kl 11 passar bäst.", mottaget=HOST)
    assert tider[-1].slag == "exakt"
    assert tider[-1].start == _lokal("2026-10-23", "11:00")


def test_flera_dagar_med_samma_tid():
    tider = tolka("tisdag eller onsdag kl 10", mottaget=HOST)
    assert [t.start for t in tider] == [_lokal("2026-10-27", "10:00"), _lokal("2026-10-28", "10:00")]


def test_en_dag_utan_tid_ar_hela_dagen():
    [t] = tolka("imorgon", mottaget=HOST)
    assert (t.slag, t.start, t.slut) == ("dag", _lokal("2026-10-23", "00:00"), _lokal("2026-10-24", "00:00"))


def test_nasta_vecka_ar_ett_fonster_over_arbetsveckan():
    [t] = tolka("nästa vecka", mottaget=HOST)
    assert (t.slag, t.start, t.slut) == ("fonster", _lokal("2026-10-26", "00:00"), _lokal("2026-10-31", "00:00"))


@pytest.mark.parametrize("text", [
    "Tack för mejlet, vi återkommer.",
    "Ring mig på 070-123 45 67.",
    "Org.nr 556000-0000",
    "Kl 8 passar",  # redan passerat i dag och ingen dag nämnd: tvetydigt
    "Vi har 3 kontor och 25 anställda.",
    "",
])
def test_text_utan_tid_ger_ingen(text):
    assert tolka(text, mottaget=HOST) == []


def test_tolka_ett_kraver_exakt_en_tid():
    assert tolka_ett("tisdag eller onsdag kl 10", mottaget=HOST) is None
    assert tolka_ett("tisdag kl 10", mottaget=HOST) is not None
