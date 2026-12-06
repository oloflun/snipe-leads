"""Kundens produkter som rader (migration 195, planen P6).

Förut var produkterna en JSON-lista i leadsinställningarna
(`agent_configs.settings["produkter"]`, `[{namn, nytta}]`), och målsegmenten
och offentlig sektor stod på kunden. Nu är produkten en rad i `leads_produkter`
med egen målgrupp, egna upplägg för mejlen (`app/leads/upplagg.py`) och ett
eget test (`app/leads/upplaggstest.py`).

**Tabellen först, listan som reserv.** De nya vägarna och utkastkedjan läser
tabellen. JSON-listan har elva läsare till (`leads_research_v2.las_produkter`),
de flesta synkrona, och Iris-profilen läser kundens `segment` och
`offentlig_sektor` (`app/leads/profil.kundval`). I stället för att ändra dem
skrivs listan och segmenten om från tabellen efter varje ändring (`spegla`),
så att alla läser samma sak. En kund vars tabell är tom läses ur listan
(`lista`), och flyttas till tabellen första gången något skrivs (`sakra`), med
samma regler som migrationen.

Kundens text (namn, nytta, instruktion, länkar) är data. Den når modellen bara
i användarposition, inslagen av den som bygger prompten (INV-SEC-009).
"""

from __future__ import annotations

import logging
import re
from typing import Any

from . import produktkalla
from .profil import MAX_SEGMENT, validera_segment

logger = logging.getLogger("snajp-support.leads.produkter")

NAMN_MAX = 80
NYTTA_MAX = 400
INSTRUKTION_MAX = 600
#: Aktiva produkter per kund. Samma tak som listan hade (`las_produkter`).
MAX_PRODUKTER = 8
MAX_LANKAR = 5
ETIKETT_MAX = 60
URL_MAX = 300
_URL = re.compile(r"^https?://[^\s<>\"']{4,}$", re.IGNORECASE)

#: De låsta uppläggen varje produkt har (samma namn som migrationen ger dem).
LASTA_UPPLAGG = (("a", "A, utförlig"), ("b", "B, kort och rakt på"))


class Produktfel(ValueError):
    """Ett fel anroparen ska kunna svara på: en kod, och texten på två språk."""

    def __init__(self, kod: str, sv: str, en: str, *, status: int = 422) -> None:
        super().__init__(sv)
        self.kod, self.sv, self.en, self.status = kod, sv, en, status


def _text(varde: Any, tak: int) -> str:
    return str(varde or "").strip()[:tak]


def normalisera_malgrupp(raw: Any) -> dict[str, Any]:
    """`{segment: [{bransch, varfor}], offentlig_sektor: bool}`, tolerant läst."""
    raw = raw if isinstance(raw, dict) else {}
    return {
        "segment": validera_segment(raw.get("segment")),
        "offentlig_sektor": raw.get("offentlig_sektor") is True,
    }


def normalisera_lankar(raw: Any) -> list[dict[str, str]]:
    """`[{etikett, url}]`, tolerant läst: rader utan giltig adress faller bort."""
    ut: list[dict[str, str]] = []
    for rad in raw if isinstance(raw, list) else []:
        if not isinstance(rad, dict):
            continue
        url = _text(rad.get("url"), URL_MAX)
        if _URL.match(url) and url not in {u["url"] for u in ut}:
            ut.append({"etikett": _text(rad.get("etikett"), ETIKETT_MAX), "url": url})
    return ut[:MAX_LANKAR]


def _validera_lankar(raw: Any) -> list[dict[str, str]]:
    if not isinstance(raw, list) or len(raw) > MAX_LANKAR:
        raise Produktfel(
            "lankar", f"En produkt har högst {MAX_LANKAR} länkar.", f"A product has at most {MAX_LANKAR} links."
        )
    for rad in raw:
        url = str((rad or {}).get("url") or "").strip() if isinstance(rad, dict) else ""
        if not _URL.match(url) or len(url) > URL_MAX:
            raise Produktfel(
                "lank_ogiltig",
                "En länk måste vara en webbadress som börjar med https:// eller http://.",
                "A link must be a web address starting with https:// or http://.",
            )
    return normalisera_lankar(raw)


def _validera_namn(namn: Any) -> str:
    namn = str(namn or "").strip()
    if not namn or len(namn) > NAMN_MAX:
        raise Produktfel(
            "namn",
            f"Produkten behöver ett namn på högst {NAMN_MAX} tecken.",
            f"The product needs a name of at most {NAMN_MAX} characters.",
        )
    return namn


def validera_lista(rader: list[Any]) -> None:
    """Den gamla skrivvägens kontroll, FÖRE sparningen (granskningen av P6, S6):
    ett namn av bara blanksteg släpps igenom av schemat, och tabellen nekade det
    först efter att inställningarna sparats. Nu nekas hela PUT:en med 422."""
    for rad in rader:
        if isinstance(rad, dict):
            _validera_namn(rad.get("namn"))


def _validera_text(varde: Any, tak: int, kod: str, sv: str, en: str) -> str:
    text = str(varde or "").strip()
    if len(text) > tak:
        raise Produktfel(kod, f"{sv} får vara högst {tak} tecken.", f"{en} can be at most {tak} characters.")
    return text


_NAMN_UPPTAGET = (
    "namn_upptaget",
    "Ni har redan en produkt med det namnet.",
    "You already have a product with that name.",
)


def for_kunden(rad: dict[str, Any]) -> dict[str, Any]:
    """Produkten som API:t lämnar den."""
    return {
        "id": rad.get("id"),
        "namn": rad.get("namn") or "",
        "nytta": rad.get("nytta") or "",
        "instruktion": rad.get("instruktion") or "",
        "lankar": normalisera_lankar(rad.get("lankar")),
        "malgrupp": normalisera_malgrupp(rad.get("malgrupp")),
        "avsandare_id": rad.get("avsandare_id"),
        "ordning": int(rad.get("ordning") or 0),
        "arkiverad": bool(rad.get("arkiverad")),
        "created_at": rad.get("created_at"),
        "updated_at": rad.get("updated_at"),
    }


def ur_listan(installningar: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Reserven: JSON-listans produkter i tabellens form, utan id. Segmenten
    och offentlig sektor, som var kundens, står på den första."""
    from ..agent.leads_research_v2 import las_produkter

    installningar = installningar or {}
    ut: list[dict[str, Any]] = []
    for plats, p in enumerate(_utan_dubbletter(las_produkter(installningar))):
        malgrupp = {"segment": installningar.get("segment"), "offentlig_sektor": installningar.get("offentlig_sektor")}
        ut.append(for_kunden({
            "id": None, "namn": p["namn"], "nytta": p["nytta"], "ordning": plats,
            "malgrupp": malgrupp if plats == 0 else {},
        }))
    return ut


def _utan_dubbletter(rader: list[dict[str, str]]) -> list[dict[str, str]]:
    sedda: set[str] = set()
    ut = []
    for p in rader:
        nyckel = p["namn"].casefold()
        if nyckel not in sedda:
            sedda.add(nyckel)
            ut.append(p)
    return ut


async def _installningar(storage, tenant_id: str) -> dict[str, Any]:
    return await storage.get_agent_settings(tenant_id, agent_type="leads") or {}


async def sakra_upplagg(storage, tenant_id: str, produkt_id: str, *, standard: str = "a") -> None:
    """Produkten har de låsta uppläggen A och B, och ett standardupplägg."""
    finns = await storage.lista_upplagg(tenant_id, produkt_id, med_arkiverade=True)
    har_standard = any(u["standard"] for u in finns)
    for bas, namn in LASTA_UPPLAGG:
        if any(u["bas"] == bas and u["last"] for u in finns):
            continue
        try:
            await storage.skapa_upplagg(
                tenant_id, produkt_id=produkt_id, namn=namn, bas=bas, last=True,
                standard=not har_standard and bas == standard,
            )
        except ValueError:
            # En samtidig skrivning hann före: raden finns.
            continue
        har_standard = har_standard or bas == standard


async def sakra(storage, tenant_id: str, installningar: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Kundens rader, alla (också arkiverade). Är tabellen tom flyttas
    JSON-listan dit, med migrationens regler: ett namn en gång, den första
    produkten får kundens segment och offentlig sektor, och varje produkt får
    A och B med standard enligt det automationen körde."""
    rader = await storage.lista_produkter(tenant_id, med_arkiverade=True)
    if rader:
        return rader
    if installningar is None:
        installningar = await _installningar(tenant_id=tenant_id, storage=storage)
    reserv = ur_listan(installningar)
    if not reserv:
        return []
    standard = "b" if (installningar.get("automation") or {}).get("struktur") == "b" else "a"
    for p in reserv:
        try:
            rad = await storage.skapa_produkt(
                tenant_id, namn=p["namn"], nytta=p["nytta"], ordning=p["ordning"],
                malgrupp=p["malgrupp"] if p["ordning"] == 0 else None,
            )
        except ValueError:
            # En samtidig flytt hann före.
            continue
        await sakra_upplagg(storage, tenant_id, rad["id"], standard=standard)
    return await storage.lista_produkter(tenant_id, med_arkiverade=True)


async def lista(
    storage,
    tenant_id: str,
    installningar: dict[str, Any] | None = None,
    *,
    flytta: bool = False,
    med_arkiverade: bool = False,
) -> list[dict[str, Any]]:
    """Kundens produkter i ordning: tabellen först, JSON-listan som reserv.

    Utan `flytta` skrivs ingenting: en kund utan rader läses ur listan, och
    raderna saknar då id. Med `flytta` görs flytten för just den kunden först.
    Faller tabellen (en miljö där migrationen inte körts) lämnas reserven."""
    try:
        rader = (
            await sakra(storage, tenant_id, installningar)
            if flytta
            else await storage.lista_produkter(tenant_id, med_arkiverade=True)
        )
    except Exception:  # noqa: BLE001 - reserven ska hålla körningen uppe
        logger.exception("Produkttabellen gick inte att läsa för %s; JSON-listan används.", tenant_id)
        rader = []
    if rader:
        return [for_kunden(r) for r in rader if med_arkiverade or not r["arkiverad"]]
    if installningar is None:
        installningar = await _installningar(storage, tenant_id)
    return ur_listan(installningar)


async def for_prospekt(
    storage, tenant_id: str, prospekt: dict[str, Any] | None, rader: list[dict[str, str]]
) -> list[dict[str, str]]:
    """Produkterna researchen får välja bland för ett bolag. Har körningen
    valt produkt (`prospects.produkt_id`) är det bara den; annars hela listan,
    som förut. Kastar aldrig: ett läsfel ger hela listan."""
    produkt_id = (prospekt or {}).get("produkt_id")
    if not produkt_id:
        return rader
    try:
        rad = await storage.hamta_produkt(tenant_id, str(produkt_id))
    except Exception:  # noqa: BLE001 - researchen ska inte falla på produktvalet
        return rader
    if not rad or rad.get("arkiverad"):
        return rader
    return [{"namn": _text(rad.get("namn"), NAMN_MAX), "nytta": _text(rad.get("nytta"), NYTTA_MAX)}]


async def for_korning(storage, tenant_id: str, produkt_id: str | None) -> dict[str, Any] | None:
    """Produkten en körning beställts för, eller None när ingen valts. En
    arkiverad eller en annan kunds produkt är ett fel (404), inte tyst ingen."""
    if not produkt_id:
        return None
    rad = await storage.hamta_produkt(tenant_id, str(produkt_id))
    if not rad or rad.get("arkiverad"):
        raise Produktfel(
            "produkt_saknas", "Produkten finns inte.", "The product does not exist.", status=404
        )
    return for_kunden(rad)


def segment_som_branscher(produkt: dict[str, Any] | None) -> list[str]:
    """Produktens segment som körningens branscher."""
    return [
        str(s["bransch"]).strip()
        for s in ((produkt or {}).get("malgrupp") or {}).get("segment") or []
        if isinstance(s, dict) and str(s.get("bransch") or "").strip()
    ]


async def hamta(storage, tenant_id: str, produkt_id: str) -> dict[str, Any] | None:
    rad = await storage.hamta_produkt(tenant_id, produkt_id)
    return for_kunden(rad) if rad else None


async def spegla(storage, tenant_id: str) -> None:
    """Skriver om JSON-listan och kundens segment från tabellen, så att de
    gamla läsarna och Iris-profilen ser samma sak. En nyckel i taget: resten
    av inställningarna rörs inte."""
    rader = [for_kunden(r) for r in await storage.lista_produkter(tenant_id)]
    segment: list[dict[str, str]] = []
    for r in rader:
        for s in r["malgrupp"]["segment"]:
            if s["bransch"].casefold() not in {x["bransch"].casefold() for x in segment}:
                segment.append(s)
    # Varje nyckel som en konstant (spår D:s test_apify: ingen kod skriver en
    # inställning med en nyckel som räknas fram).
    await storage.satt_agent_installning(
        tenant_id, agent_type="leads", nyckel="produkter",
        varde=[{"namn": r["namn"], "nytta": r["nytta"]} for r in rader][:MAX_PRODUKTER],
    )
    await storage.satt_agent_installning(tenant_id, agent_type="leads", nyckel="segment", varde=segment[:MAX_SEGMENT])
    await storage.satt_agent_installning(
        tenant_id, agent_type="leads", nyckel="offentlig_sektor",
        varde=any(r["malgrupp"]["offentlig_sektor"] for r in rader),
    )


async def _for_manga(storage, tenant_id: str) -> None:
    if len(await storage.lista_produkter(tenant_id)) >= MAX_PRODUKTER:
        raise Produktfel(
            "for_manga",
            f"Ni kan ha högst {MAX_PRODUKTER} produkter. Arkivera en för att lägga till en ny.",
            f"You can have at most {MAX_PRODUKTER} products. Archive one to add a new one.",
            status=409,
        )


async def skapa(
    storage,
    tenant_id: str,
    *,
    namn: Any,
    nytta: Any = "",
    instruktion: Any = "",
    lankar: Any = None,
    malgrupp: Any = None,
) -> dict[str, Any]:
    """Ny produkt, sist i ordningen, med A och B som upplägg."""
    installningar = await _installningar(storage, tenant_id)
    forsta = not await sakra(storage, tenant_id, installningar)
    await _for_manga(storage, tenant_id)
    if malgrupp is None and forsta:
        # Kundens segment från före produkterna följer med till den första,
        # annars hade spegeln tömt dem.
        malgrupp = {"segment": installningar.get("segment"), "offentlig_sektor": installningar.get("offentlig_sektor")}
    try:
        rad = await storage.skapa_produkt(
            tenant_id,
            namn=_validera_namn(namn),
            nytta=_validera_text(nytta, NYTTA_MAX, "nytta", "Nyttan", "The benefit"),
            instruktion=_validera_text(instruktion, INSTRUKTION_MAX, "instruktion", "Instruktionen", "The instruction"),
            lankar=_validera_lankar(lankar or []),
            malgrupp=normalisera_malgrupp(malgrupp),
        )
    except Produktfel:
        raise
    except ValueError:
        raise Produktfel(*_NAMN_UPPTAGET, status=409) from None
    standard = "b" if (installningar.get("automation") or {}).get("struktur") == "b" else "a"
    await sakra_upplagg(storage, tenant_id, rad["id"], standard=standard)
    await spegla(storage, tenant_id)
    return for_kunden(rad)


async def andra(storage, tenant_id: str, produkt_id: str, **falt: Any) -> dict[str, Any] | None:
    """Ändrar produkten. Bara fälten som skickas rörs. Ett namnbyte följer med
    i erbjudandenas nycklar per produkt, i samma sparning. None när produkten
    inte är kundens."""
    fore = await storage.hamta_produkt(tenant_id, produkt_id)
    if fore is None:
        return None
    nytt: dict[str, Any] = {}
    if "namn" in falt:
        nytt["namn"] = _validera_namn(falt["namn"])
    if "nytta" in falt:
        nytt["nytta"] = _validera_text(falt["nytta"], NYTTA_MAX, "nytta", "Nyttan", "The benefit")
    if "instruktion" in falt:
        nytt["instruktion"] = _validera_text(
            falt["instruktion"], INSTRUKTION_MAX, "instruktion", "Instruktionen", "The instruction"
        )
    if "lankar" in falt:
        nytt["lankar"] = _validera_lankar(falt["lankar"] or [])
    if "malgrupp" in falt:
        nytt["malgrupp"] = normalisera_malgrupp(falt["malgrupp"])
    if falt.get("arkiverad") is False and fore["arkiverad"]:
        await _for_manga(storage, tenant_id)
        nytt["arkiverad"] = False
    namnbyte = "namn" in nytt and nytt["namn"] != fore["namn"]
    # Produkterna före namnbytet: säljfakta knyts till dem genom namnet
    # (produktkalla.matcha), så det är mot dem det gamla namnet ska sökas.
    produkter_fore = await produktkalla.kundens_produkter(storage, tenant_id) if namnbyte else []
    try:
        rad = await storage.uppdatera_produkt(tenant_id, produkt_id, **nytt)
    except ValueError:
        raise Produktfel(*_NAMN_UPPTAGET, status=409) from None
    if rad is None:
        return None
    if namnbyte:
        await _byt_namn_i_erbjudanden(storage, tenant_id, fore["namn"], nytt["namn"])
        await _byt_namn_i_saljfakta(storage, tenant_id, fore["namn"], nytt["namn"], produkter_fore)
    if falt.get("arkiverad") is True and not fore["arkiverad"]:
        return await arkivera(storage, tenant_id, produkt_id)
    await spegla(storage, tenant_id)
    return for_kunden(rad)


async def arkivera(storage, tenant_id: str, produkt_id: str) -> dict[str, Any] | None:
    """Tar produkten ur bruk. Raden står kvar, så att leads och trådar som hör
    till den går att läsa, och produktens test avslutas."""
    rad = await storage.uppdatera_produkt(tenant_id, produkt_id, arkiverad=True)
    if rad is None:
        return None
    test = await storage.oavslutat_test(tenant_id, produkt_id)
    if test:
        await storage.satt_teststatus(tenant_id, test["id"], "avslutat")
    await spegla(storage, tenant_id)
    return for_kunden(rad)


async def ordna(storage, tenant_id: str, ids: list[str]) -> list[dict[str, Any]]:
    await storage.ordna_produkter(tenant_id, ids)
    await spegla(storage, tenant_id)
    return [for_kunden(r) for r in await storage.lista_produkter(tenant_id)]


async def fran_lista(storage, tenant_id: str, rader: list[dict[str, Any]]) -> None:
    """Den gamla skrivvägen (`PUT /api/leads/config` med `produkter`): listan
    ÄR kundens produkter. Samma namn uppdateras, nya läggs till, och de som
    saknas arkiveras. Ordningen blir listans."""
    onskade = _utan_dubbletter([
        {"namn": _validera_namn(r.get("namn")), "nytta": _text(r.get("nytta"), NYTTA_MAX)}
        for r in rader if isinstance(r, dict)
    ])[:MAX_PRODUKTER]
    installningar = await _installningar(storage, tenant_id)
    alla = await storage.lista_produkter(tenant_id, med_arkiverade=True)
    aktiva = {r["namn"].casefold(): r for r in alla if not r["arkiverad"]}
    standard = "b" if (installningar.get("automation") or {}).get("struktur") == "b" else "a"
    kvar = {p["namn"].casefold() for p in onskade}
    for nyckel, rad in aktiva.items():
        if nyckel not in kvar:
            await arkivera_utan_spegel(storage, tenant_id, rad["id"])
    ids: list[str] = []
    for plats, p in enumerate(onskade):
        rad = aktiva.get(p["namn"].casefold())
        if rad:
            if (rad["namn"], rad["nytta"]) != (p["namn"], p["nytta"]):
                await storage.uppdatera_produkt(tenant_id, rad["id"], namn=p["namn"], nytta=p["nytta"])
        else:
            forsta = not alla and plats == 0
            rad = await storage.skapa_produkt(
                tenant_id, namn=p["namn"], nytta=p["nytta"],
                malgrupp=normalisera_malgrupp(installningar) if forsta else None,
            )
            await sakra_upplagg(storage, tenant_id, rad["id"], standard=standard)
        ids.append(rad["id"])
    await storage.ordna_produkter(tenant_id, ids)
    await spegla(storage, tenant_id)


async def arkivera_utan_spegel(storage, tenant_id: str, produkt_id: str) -> None:
    await storage.uppdatera_produkt(tenant_id, produkt_id, arkiverad=True)
    test = await storage.oavslutat_test(tenant_id, produkt_id)
    if test:
        await storage.satt_teststatus(tenant_id, test["id"], "avslutat")


async def satt_kundniva(
    storage, tenant_id: str, *, segment: list[dict[str, Any]] | None = None, offentlig_sektor: bool | None = None
) -> bool:
    """Den gamla skrivvägen för `segment` och `offentlig_sektor`, som förut var
    kundens. Har kunden produkter hamnar värdena på den första produkten, och
    kundens inställning speglas därifrån. False när kunden saknar produkter:
    då gäller inställningen som den skrevs."""
    rader = await storage.lista_produkter(tenant_id)
    if not rader:
        return False
    forsta = for_kunden(rader[0])
    malgrupp = dict(forsta["malgrupp"])
    if segment is not None:
        # De andra produkternas egna segment står kvar hos dem.
        andras = {
            s["bransch"].casefold() for r in rader[1:] for s in for_kunden(r)["malgrupp"]["segment"]
        }
        malgrupp["segment"] = [s for s in validera_segment(segment) if s["bransch"].casefold() not in andras]
    if offentlig_sektor is not None:
        malgrupp["offentlig_sektor"] = bool(offentlig_sektor)
        if not offentlig_sektor:
            for r in rader[1:]:
                m = for_kunden(r)["malgrupp"]
                if m["offentlig_sektor"]:
                    await storage.uppdatera_produkt(tenant_id, r["id"], malgrupp={**m, "offentlig_sektor": False})
    await storage.uppdatera_produkt(tenant_id, forsta["id"], malgrupp=malgrupp)
    await spegla(storage, tenant_id)
    return True


def _byt_nyckel(per_produkt: Any, gammalt: str, nytt: str) -> Any:
    """Byter produktnamnet i en `{produktnamn: värde}`, utan hänsyn till versaler."""
    if not isinstance(per_produkt, dict):
        return per_produkt
    return {
        (nytt if str(k).strip().casefold() == gammalt.casefold() else k): v for k, v in per_produkt.items()
    }


async def _byt_namn_i_saljfakta(
    storage, tenant_id: str, gammalt: str, nytt: str, produkter_fore: list[dict[str, str]]
) -> None:
    """Säljfakta är knutna till produkten genom namnet (ss_knowledge_base.produkt,
    context_pack.galler_produkt). Utan det här föll en omdöpt produkts fakta
    tyst ur varje utkast (granskningen av samlat, S6). Produkten har ett id
    sedan P6, så ett namnbyte är samma produkt: faktan följer med, under samma
    regler som när kunden flyttar den själv (produktkalla.flytta_saljfakta).
    Det som krockar står kvar under det gamla namnet och syns i luckorna.

    Varje namn i faktan som knöts till produkten före bytet flyttas: samma
    namn och de `matcha` knöt dit ("Webbdesign, för småföretag")."""
    if produktkalla.produktnyckel(gammalt) == produktkalla.produktnyckel(nytt):
        return  # bara versaler eller skiljetecken: faktan träffar redan
    varden = {str(a.get("produkt") or "") for a in await storage.list_kb(tenant_id)}
    varden |= {str(f.get("produkt") or "") for f in await storage.list_kb_forslag(tenant_id, status="vantar")}
    fran = {
        produktkalla.produktnyckel(v)
        for v in varden
        if v.strip() and (
            produktkalla.produktnyckel(v) == produktkalla.produktnyckel(gammalt)
            or produktkalla.matcha(v, produkter_fore) == gammalt
        )
    }
    if not fran:
        return
    utfall = await produktkalla.flytta_saljfakta(storage, tenant_id, fran=fran, till=nytt, rubrikdel=nytt)
    if utfall["krockar"]:
        logger.info(
            "Namnbytet %r -> %r hos %s: %d säljfakta stod kvar i krock och syns i luckorna",
            gammalt, nytt, tenant_id, len(utfall["krockar"]),
        )


async def _byt_namn_i_erbjudanden(storage, tenant_id: str, gammalt: str, nytt: str) -> None:
    """Erbjudandenas villkor, ämnesrader, korta utfall, demolänk och
    webbplatslänk är nycklade på produktens namn (app/leads/erbjudanden.py).
    Utan det här hade ett namnbyte tyst tagit bort dem ur utkasten."""
    val = (await _installningar(storage, tenant_id)).get("erbjudanden")
    if not isinstance(val, dict):
        return
    nytt_val = dict(val)
    if isinstance(val.get("villkor"), dict):
        nytt_val["villkor"] = {k: _byt_nyckel(v, gammalt, nytt) for k, v in val["villkor"].items()}
    for nyckel in ("amnen", "kort_utfall", "demo", "webbplats"):
        if nyckel in val:
            nytt_val[nyckel] = _byt_nyckel(val[nyckel], gammalt, nytt)
    if nytt_val != val:
        await storage.satt_agent_installning(tenant_id, agent_type="leads", nyckel="erbjudanden", varde=nytt_val)
