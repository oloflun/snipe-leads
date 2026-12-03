"""Frågan om autopiloten efter de tre första godkända utkasten.

Antons specifikation 2026-11-30 (handoffen § 4.2): efter de 3 första godkända
utkasten får kunden en dialogruta som frågar om den vill sätta igång Iris på
autopilot, med ett reglage för hur långt Iris får gå (utkast, första svar,
möte) och ett för antalet per dag (1 till 50).

"Påminn mig senare": påminnelsen kommer först om 1 dag, sedan om 2 dagar,
sedan varje vecka, tills kunden valt något högre än första utkast. En
inställning stänger av påminnelsen.

Här står reglerna som rena funktioner. Tillståndet bor i kundens
leadsinställningar under `autopilotforslag` (en egen nyckel bredvid
`automation`, som normaliseras vid varje sparning och hade tappat det):

    {"senare": 2, "nasta": "2026-12-03T09:00:00+00:00", "av": false}

Ingenting här startar en körning: autopiloten själv är leads/autopilot.py.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from .autonomy import DEFAULT_AUTONOMY, normalize

#: Så många godkända utkast innan frågan ställs första gången.
GRANS = 3
#: Väntan efter "Påminn mig senare": första gången, andra gången, och sedan
#: `VECKA` varje gång.
PAMINNELSER = (timedelta(days=1), timedelta(days=2))
VECKA = timedelta(days=7)
#: Nyckeln i leadsinställningarna.
NYCKEL = "autopilotforslag"
#: Nivåerna reglaget erbjuder, i stigande ordning (leads/autonomy.py). Den
#: fjärde nivån i koden, `auto_send`, erbjuds inte här.
NIVAER = ("draft", "first_contact", "meeting")
#: Så många bokade leads och uppföljningar behövs innan uppföljningarnas andel
#: redovisas som en siffra. Under det är talet brus.
MINSTA_UNDERLAG = 20
#: Fönstret andelen mäts över.
ANDELSDAGAR = 14


def normalisera(ratt: Any) -> dict[str, Any]:
    """Sparat värde → fullständigt tillstånd. Kastar aldrig."""
    ut: dict[str, Any] = {"senare": 0, "nasta": None, "av": False}
    if not isinstance(ratt, dict):
        return ut
    senare = ratt.get("senare")
    if isinstance(senare, int) and not isinstance(senare, bool) and senare > 0:
        ut["senare"] = senare
    nasta = ratt.get("nasta")
    if isinstance(nasta, str) and _tid(nasta) is not None:
        ut["nasta"] = nasta
    ut["av"] = ratt.get("av") is True
    return ut


def _tid(varde: Any) -> datetime | None:
    try:
        tid = datetime.fromisoformat(str(varde))
    except ValueError:
        return None
    return tid if tid.tzinfo else tid.replace(tzinfo=timezone.utc)


def ska_visas(tillstand: dict[str, Any], *, godkanda: int, autonomy: Any, nu: datetime) -> bool:
    """Ska frågan ställas nu?

    Inte före de tre första godkända utkasten, inte när kunden stängt av
    påminnelsen, inte när kunden redan valt något högre än utkast, och inte
    före nästa påminnelse."""
    t = normalisera(tillstand)
    if t["av"] or godkanda < GRANS or normalize(autonomy) != DEFAULT_AUTONOMY:
        return False
    nasta = _tid(t["nasta"]) if t["nasta"] else None
    return nasta is None or nu >= nasta


def efter_senare(tillstand: dict[str, Any], nu: datetime) -> dict[str, Any]:
    """"Påminn mig senare": om 1 dag, sedan om 2 dagar, sedan varje vecka."""
    t = normalisera(tillstand)
    vantan = PAMINNELSER[t["senare"]] if t["senare"] < len(PAMINNELSER) else VECKA
    return {**t, "senare": t["senare"] + 1, "nasta": (nu + vantan).isoformat()}


def efter_svar(tillstand: dict[str, Any], *, autonomy: Any, nu: datetime) -> dict[str, Any]:
    """Kunden sparade sitt val. Valde den något högre än utkast är frågan
    besvarad (`ska_visas` säger nej på nivån). Stannade den på utkast kommer
    påminnelsen tillbaka om en vecka, som specifikationen säger: tills kunden
    valt något högre än första utkast."""
    t = normalisera(tillstand)
    if normalize(autonomy) != DEFAULT_AUTONOMY:
        return {**t, "nasta": None}
    return {**t, "nasta": (nu + VECKA).isoformat()}


def uppfoljningsandel(period: dict[str, Any]) -> float | None:
    """Andelen av autopilotens antal som gått till uppföljningar under
    perioden (storage.autopilot_period), eller None när underlaget är för
    litet för att vara ett tal att lita på."""
    korningar = int(period.get("korningar") or 0)
    uppfoljningar = int(period.get("uppfoljningar") or 0)
    totalt = korningar + uppfoljningar
    if totalt < MINSTA_UNDERLAG:
        return None
    return round(uppfoljningar / totalt, 2)
