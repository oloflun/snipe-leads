"""Kundens avsändare för leadsutskick (planen 2026-12-04, P2 "Avsändare och
svar", docs/plan-buddy/p2.md).

Serventus leadsmejl gick 2026-12-04 från plattformens adress, och svaren gick
inte att knyta till kunden. Den här modulen är den enda platsen som avgör
vilken adress ett kundutskick går från och vart svaret går. Sändaren
(`scheduler._avsandaridentitet`), provmejlet, beredskapen och sidan
Inställningar › Mejl läser alla `valj`.

## Reglerna

* Ett utskick för en kund går aldrig från plattformens adress (`SMTP_FROM`).
  Finns ingen avsändare stoppas utskicket med kravet Avsändare saknas
  (INV-AVS-001).
* Ordningen (planen): produktens avsändare, kundens standard, kundens
  Snajp-adress.
* Avsändardomänens namn läses ur `SNAJP_AVSANDARDOMAN` och står aldrig i koden.
* Tills kundens egen domän eller inkorg är klar och kontrollerad går mejlen
  från kundens Snajp-adress (tillägg A punkt 4).

## Tre slag

* `egen`: kundens verifierade sändningsdomän (`ss_sending_domains`).
* `snajp`: `<företagsnamnet>@<avsändardomänen>` (slugen när namnet inte går
  att använda, `lokaldel_ur_namn`). Skapas när domänen finns.
* `inkorg`: en kopplad inkorg. From är inkorgens adress när dess domän är
  kundens egen verifierade sändningsdomän, eller när inkorgen själv kan
  skicka (`inkorg_sandning.sandsatt`: inloggningen hos Google eller
  Microsoft, eller SMTP med app-lösenordet där plattformen släpper ut SMTP;
  Buddy 2026-12-08). Då bär valet inkorgens id (`Val.inkorg_id`) och
  utskicket går genom inkorgen. Annars går mejlet från Snajp-adressen med
  inkorgen som svarsadress. Sidan säger det i klartext.

Avsändardomänen, svarsdomänen och plattformens domän (`reserverade_domaner`)
är aldrig en kunds egen. En inkorg går att koppla med vilken adress som helst
som en IMAP-server släpper in (värden står i anropet), så en inkorgsadress
bevisar inte att adressen är kundens: utan regeln hade kund A kunnat skicka
från kund B:s Snajp-adress eller från plattformens adress (granskningen
2026-12-05). Kopplingen nekar sådana adresser (`api/inbox.py`), och valet här
godkänner dem aldrig.

## Svarsvägen

1. En aktiv inkorg: Reply-To är inkorgens adress, och svaret läses där
   (email_pipeline, klassningen till lead) som förut.
2. Annars, med svarsläget `via_snajp` och mottagningen på: Reply-To är
   `<trådens kod>@<svarsdomänen>` (email_pipeline/svarsmottagning.py).
3. Annars adressen i `vidare_till` (eller domänens `reply_to`).
4. En Snajp-adress utan någon av dem har ingen svarsväg: adressen har ingen
   brevlåda, så svaret hade försvunnit. Utskicket stoppas.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass
from email.utils import parseaddr
from typing import Any

from ..config import get_settings

logger = logging.getLogger("snajp-support.leads.avsandare")

#: Hindren, samma ord som sändspärrarnas regel och orsak (scheduler.py).
HINDER_MEJLVAL = "mejlval"
HINDER_SAKNAS = "saknas"
HINDER_SVARSVAG = "svarsvag"

#: Mejlvalets slag: raden kunden helst skickar från.
_SLAG_FOR_VAL = {"egen_doman": "egen", "inkorg": "inkorg", "snajp_adress": "snajp"}


@dataclass(frozen=True)
class Val:
    """Avsändaren för ett utskick, eller hindret.

    `svarsvag`: `inkorg`, `via_snajp`, `vidare`, `egen_doman` (svaret går till
    avsändaradressen på kundens egen domän) eller None. `svar_syns`: svaren
    hamnar i Snajp. `fran_snajpdoman`: mejlet går från avsändardomänen och
    räknas mot det gemensamma taket."""

    hinder: str | None = None
    fran_adress: str | None = None
    fran_namn: str | None = None
    svar_till: str | None = None
    slag: str | None = None
    avsandare_id: str | None = None
    svarsvag: str | None = None
    svar_syns: bool = False
    fran_snajpdoman: bool = False
    #: Inkorgen mejlet skickas genom (inkorg_sandning.sandare_for), när From
    #: är inkorgens egen adress och inkorgen själv kan skicka.
    inkorg_id: str | None = None

    def identitet(self) -> dict[str, Any]:
        """Parametrarna till `provider.send`. `inkorg_id` följer med när
        utskicket går genom inkorgen; anroparen väljer sändaren ur den."""
        ut: dict[str, Any] = {"from_email": self.fran_adress, "from_name": self.fran_namn or None}
        if self.svar_till and self.svar_till != self.fran_adress:
            ut["reply_to"] = self.svar_till
        if self.inkorg_id:
            ut["inkorg_id"] = self.inkorg_id
        return ut

    def sparas(self, leverantor_id: object = None) -> dict[str, Any]:
        """Det som sparas på det skickade meddelandet (migration 186)."""
        return {
            "fran_adress": self.fran_adress,
            "fran_namn": self.fran_namn,
            "svar_till": self.svar_till,
            "leverantor_id": str(leverantor_id) if isinstance(leverantor_id, (str, int)) and leverantor_id else None,
        }


# -- Miljön --------------------------------------------------------------------


def _idna(doman: object) -> str | None:
    """Domänen som DNS ser den: gemener, utan punkt sist och i IDNA-form
    (åkeri.se blir xn--keri-poa.se). None när den inte går att skriva så."""
    text = str(doman or "").strip().lower().rstrip(".")
    if not text:
        return None
    try:
        return text.encode("idna").decode("ascii")
    except UnicodeError:
        return None


def normalisera_adress(varde: object) -> str | None:
    """En mejladress i den form varje kontroll jämför: lokaldelen i gemener och
    domänen genom `_idna` (punkt sist är samma domän i DNS). Samma
    normalisering före varje kontroll av inkorg, avsändare, svarsadress och
    vidare-adress (andra rättningsrundan av P2 2026-12-06): förut gick
    `kund-b@utskick.test.` förbi kontrollen av reserverade domäner."""
    text = str(varde or "").strip()
    if "@" not in text:
        return None
    lokal, doman = text.rsplit("@", 1)
    lokal, doman = lokal.strip().lower(), _idna(doman)
    return f"{lokal}@{doman}" if lokal and doman else None


def _doman(varde: object) -> str | None:
    text = _idna(str(varde or "").strip().lstrip("@")) or ""
    return text if re.fullmatch(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+", text) else None


def avsandardoman() -> str | None:
    """Domänen för Snajp-adresserna, eller None när den inte är satt."""
    return _doman(get_settings().snajp_avsandardoman)


def svarsdoman() -> str | None:
    """Domänen i svarsadresserna: den uttalade, annars `svar.<avsändardomänen>`."""
    uttalad = _doman(get_settings().snajp_svarsdoman)
    if uttalad:
        return uttalad
    bas = avsandardoman()
    return f"svar.{bas}" if bas else None


def mottagning_pa() -> bool:
    """Tar Snajp emot svar på svarsdomänen? Kräver domänen, brevlådans
    uppgifter och att inkorgspollern går (`INBOX_POLL_SECONDS` > 0, samma villkor
    som startar den i main.py): bara pollern läser svarsbrevlådan. Utan något av
    dem sätts aldrig en svarsadress med kod (granskningen av P2 2026-12-05,
    fynd 7)."""
    s = get_settings()
    return bool(
        svarsdoman() and s.snajp_svar_imap_host and s.snajp_svar_imap_user and s.snajp_svar_imap_password
        and s.inbox_poll_seconds > 0
    )


def dagstak() -> int:
    return max(0, int(get_settings().snajp_adress_dagstak or 0))


def reserverade_domaner() -> set[str]:
    """Domäner som aldrig är en kunds egen: avsändardomänen, svarsdomänen och
    plattformens domän (ur `SMTP_FROM` och `SMTP_USER`). Den enda platsen i
    modulen som läser plattformens adress, och bara för att utesluta den
    (INV-AVS-001)."""
    s = get_settings()
    ut = {d for d in (avsandardoman(), svarsdoman()) if d}
    # Snajps egen avsändare (`plattformens_egen`) är plattformens också: ingen
    # kund får skicka från dess domän, inte ens om SMTP_FROM byts.
    for adress in (s.smtp_from, s.smtp_user, s.snajp_egen_avsandare):
        doman = _doman(_domandel(parseaddr(str(adress or ""))[1]))
        if doman:
            ut.add(doman)
    return ut


def ar_reserverad(adress: object) -> bool:
    """Ligger adressen på en domän som aldrig är en kunds egen?"""
    doman = _domandel(adress)
    return bool(doman) and doman in reserverade_domaner()


def plattformens_egen(tenant_id: object) -> tuple[str, str | None] | None:
    """(adress, namn) som Snajps eget konto skickar alla utskick från, eller None.

    Anton 2026-12-10: "Vi själva på Snajp ska kunna skicka mail från vår egen
    adress, kunder ska inte kunna det." Bara `SNAJP_TENANT_ID` får den, och bara
    när `SNAJP_EGEN_AVSANDARE` är satt. Undantaget från regeln om plattformens
    domän (INV-AVS-001) gäller därför Snajp självt och aldrig en kund: kundens
    id är aldrig plattformens, och kundens egna vägar (domän, inkorg) nekar
    fortfarande de reserverade domänerna."""
    from ..config import SNAJP_TENANT_ID

    if str(tenant_id or "") != SNAJP_TENANT_ID:
        return None
    namn, adress = parseaddr(str(get_settings().snajp_egen_avsandare or ""))
    adress = normalisera_adress(adress)
    if not adress:
        return None
    return adress, (" ".join(namn.split()) or None)


def _kundens_domaner(domancfg: dict | None) -> set[str]:
    """Kundens egen verifierade sändningsdomän: den enda domän en inkorg eller
    en rad av slaget egen får skicka från. Aldrig en reserverad domän."""
    if domancfg and domancfg.get("status") == "verified" and domancfg.get("sending_domain"):
        doman = _doman(domancfg["sending_domain"])
        if doman and doman not in reserverade_domaner():
            return {doman}
    return set()


def svarsadress(kod: str) -> str | None:
    doman = svarsdoman()
    return f"{kod}@{doman}" if doman and kod else None


# -- Snajp-adressen ------------------------------------------------------------


def lokaldel(slug: object, tenant_id: str) -> str:
    """Snajp-adressens del före @, ur kundens slug. Bara a–z, 0–9 och
    bindestreck, högst 40 tecken. En slug som inte ger något blir
    `kund-<början av kundens id>`."""
    text = re.sub(r"[^a-z0-9-]+", "-", str(slug or "").lower()).strip("-")
    text = re.sub(r"-{2,}", "-", text)[:40].strip("-")
    return text or f"kund-{str(tenant_id).replace('-', '')[:8]}"


#: Bolagsformer som skalas av sist i namnet: "Företaget AB" blir foretaget@.
_BOLAGSFORMER = {
    "ab", "hb", "kb", "aktiebolag", "handelsbolag", "kommanditbolag", "publ",
    "ek", "for", "ekonomisk", "forening", "enskild", "firma", "ef", "ltd", "inc", "gmbh", "as", "aps", "oy",
}

#: Lokaldelar som aldrig blir en kunds: domänen tar emot mejl (svaren och
#: vidaresändningen), och de här adresserna hör till domänen själv (RFC 2142)
#: eller till Snajp.
_RESERVERADE_LOKALDELAR = {
    "postmaster", "abuse", "hostmaster", "webmaster", "security", "noc", "mailer-daemon",
    "noreply", "no-reply", "dmarc", "bounce", "bounces", "admin", "root", "support",
    "info", "kontakt", "hej", "svar", "snajp", "iris", "jev",
}


def lokaldel_ur_namn(namn: object) -> str | None:
    """Snajp-adressens del före @ ur företagsnamnet (Antons beställning
    2026-12-07: `foretag@<avsändardomänen>`), eller None när namnet inte ger
    något som går att använda.

    Å, ä och ö blir a, a och o (och andra accenter faller bort), allt som
    inte är a–z eller 0–9 blir bindestreck, bolagsformen sist skalas av
    ("Bygg-Nisse HB" blir bygg-nisse) och det hela klipps till 40 tecken.
    En reserverad adress (postmaster, abuse …) ger None."""
    text = unicodedata.normalize("NFKD", str(namn or "").lower())
    text = "".join(t for t in text if not unicodedata.combining(t))
    ord_ = [o for o in re.split(r"[^a-z0-9]+", text) if o]
    while ord_ and ord_[-1] in _BOLAGSFORMER:
        ord_.pop()
    lokal = "-".join(ord_)[:40].strip("-")
    if not lokal or lokal in _RESERVERADE_LOKALDELAR:
        return None
    return lokal


async def sakra_snajp_adress(storage: Any, tenant_id: str, *, tenant: dict | None = None) -> dict | None:
    """Kundens Snajp-adress på den nuvarande avsändardomänen. Skapas om den
    saknas. None när domänen inte är satt: då finns ingen Snajp-adress.

    Adressen bär företagsnamnet (`lokaldel_ur_namn`). Utan namn, eller med
    ett namn som bara ger en reserverad adress, tas slugen som förut. En
    adress som redan finns byts aldrig: svar och vidaresända mejl kan vara
    på väg till den."""
    doman = avsandardoman()
    if not doman:
        return None
    rader = await storage.list_avsandare(tenant_id)
    for rad in rader:
        if rad["slag"] == "snajp" and rad["adress"].endswith("@" + doman):
            return rad
    tenant = tenant if tenant is not None else await _kund(storage, tenant_id)
    namn = _foretagsnamn(tenant)
    bas = lokaldel_ur_namn(namn) or lokaldel(tenant.get("slug"), tenant_id)
    if bas in _RESERVERADE_LOKALDELAR:
        bas = f"kund-{str(tenant_id).replace('-', '')[:8]}"
    # Sluggen är unik per kund, men lokaldelen är tvättad och kan krocka.
    # Då får adressen ett stycke av kundens id efter sig.
    kandidater = [bas, f"{bas[:31]}-{str(tenant_id).replace('-', '')[:8]}"]
    for lokal in kandidater:
        try:
            return await storage.spara_avsandare(
                tenant_id, {"adress": f"{lokal}@{doman}", "slag": "snajp", "namn": namn, "svarslage": "via_snajp"}
            )
        except ValueError:
            continue
    logger.error("Snajp-adressen gick inte att skapa för %s", tenant_id)
    return None


async def _kund(storage: Any, tenant_id: str) -> dict:
    """Kundraden. En kund utan rad har inget mejlval och ingen avsändare."""
    return await storage.get_tenant(tenant_id) or {}


def _foretagsnamn(tenant: dict | None) -> str:
    t = tenant or {}
    return " ".join(str(t.get("company_name") or t.get("name") or "").split())[:120]


# -- Synken mot sändningsdomänen och inkorgarna ---------------------------------


async def _domancfg(storage: Any, tenant_id: str) -> dict | None:
    from ..sending_domains import get_config

    return await get_config(storage, tenant_id)


def sandbara_inkorgar(inkorgar: list[dict], tenant: dict | None) -> dict[str, dict]:
    """Adress → inkorg för de inkorgar som själva kan skicka
    (`inkorg_sandning.sandsatt`). Aldrig en adress på en reserverad domän."""
    from .inkorg_sandning import sandsatt

    slug = str((tenant or {}).get("slug") or "")
    return {
        str(m["address"]).strip().lower(): m
        for m in inkorgar
        if not ar_reserverad(m.get("address")) and sandsatt(m, slug)
    }


async def aktiva_inkorgar(storage: Any, tenant_id: str) -> list[dict]:
    """Kundens aktiva riktiga inkorgar, den för leads först."""
    rang = {"leads": 0, "bada": 1}
    rader = [
        m for m in await storage.list_mailboxes(tenant_id)
        if m.get("status") == "active" and m.get("provider") != "mock" and m.get("address")
    ]
    return sorted(rader, key=lambda m: rang.get(m.get("syfte") or "support", 2))


async def synka(storage: Any, tenant_id: str, *, tenant: dict | None = None) -> list[dict]:
    """Håller kundens avsändare i takt med det som faktiskt finns: den
    verifierade domänen, de aktiva inkorgarna och Snajp-adressen. Rader vars
    domän eller inkorg försvunnit tas bort. Standarden följer mejlvalet när
    en rad av rätt slag finns. Returnerar raderna."""
    from ..granskare.session import endast_lasning

    if endast_lasning():
        # Granskarens session (uppgift 2.1) läser raderna som de står och stämmer inte av.
        return await storage.list_avsandare(tenant_id)
    tenant = tenant if tenant is not None else await _kund(storage, tenant_id)
    cfg = await _domancfg(storage, tenant_id)
    inkorgar = await aktiva_inkorgar(storage, tenant_id)
    rader = await storage.list_avsandare(tenant_id)
    namn = _foretagsnamn(tenant)

    egen_adress = None
    if cfg and cfg.get("status") == "verified":
        egen_adress = f"{cfg['from_local_part']}@{cfg['sending_domain']}".lower()
    inkorgsadresser = {str(m["address"]).strip().lower() for m in inkorgar}

    andrat = False
    for rad in rader:
        dod = (rad["slag"] == "egen" and rad["adress"] != egen_adress) or (
            rad["slag"] == "inkorg" and rad["adress"] not in inkorgsadresser
        )
        if dod:
            await storage.ta_bort_avsandare(tenant_id, rad["id"])
            andrat = True
    finns = {r["adress"] for r in rader}
    if egen_adress and egen_adress not in finns:
        await storage.spara_avsandare(tenant_id, {
            # Namnet görs till en rad och klipps till kolumnens tak (120): ett
            # längre namn på domänen fällde annars synken, GET /api/mejl och
            # varje utskick (granskningen av P2 2026-12-05, fynd 9).
            "adress": egen_adress, "slag": "egen",
            "namn": " ".join(str(cfg.get("from_name") or "").split())[:120] or namn,
            "vidare_till": _adress_eller_inget(cfg.get("reply_to")),
        })
        andrat = True
    for adress in sorted(inkorgsadresser - finns):
        try:
            await storage.spara_avsandare(tenant_id, {"adress": adress, "slag": "inkorg", "namn": namn})
            andrat = True
        except ValueError:
            logger.warning("Inkorgens adress hos %s gick inte att spara som avsändare", tenant_id)
    if avsandardoman() and not any(
        r["slag"] == "snajp" and r["adress"].endswith("@" + avsandardoman()) for r in rader
    ):
        andrat = bool(await sakra_snajp_adress(storage, tenant_id, tenant=tenant)) or andrat
    if andrat:
        rader = await storage.list_avsandare(tenant_id)

    # Standarden följer mejlvalet: raden av valets slag när den finns, annars
    # Snajp-adressen (tillägg A punkt 4). Flera rader av samma slag: den som
    # redan är standard står kvar.
    onskat = _SLAG_FOR_VAL.get(str(tenant.get("mejlval") or ""))
    if onskat:
        standard = next((r for r in rader if r["standard"]), None)
        av_slaget = [r for r in rader if r["slag"] == onskat]
        if onskat == "inkorg" and av_slaget:
            ordning = [str(m["address"]).strip().lower() for m in inkorgar]
            av_slaget.sort(key=lambda r: ordning.index(r["adress"]) if r["adress"] in ordning else 99)
        mal = None
        if av_slaget and (standard is None or standard["slag"] != onskat):
            mal = av_slaget[0]
        elif not av_slaget and standard is None:
            mal = next((r for r in rader if r["slag"] == "snajp"), None)
        if mal is not None:
            await storage.satt_standardavsandare(tenant_id, mal["id"])
            rader = await storage.list_avsandare(tenant_id)
    return rader


def _adress_eller_inget(varde: object) -> str | None:
    text = normalisera_adress(varde) or ""
    return text if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", text) else None


# -- Valet ---------------------------------------------------------------------


async def valj(
    storage: Any,
    tenant_id: str,
    *,
    trad_id: str | None = None,
    avsandare_id: str | None = None,
    tenant: dict | None = None,
) -> Val:
    """Avsändaren för ett utskick hos kunden, eller hindret.

    `avsandare_id`: en avsändare som går före kundens standard. Utan den och
    med `trad_id` tas produktens avsändare (tråd → lead → produkt,
    `produktens_avsandare`; granskningen av samlat, S5). Bara kundens egna
    rader kan väljas, och bara en som får skicka (`skickar_fran`); annars
    faller valet tillbaka på kundens standard. `trad_id`: tråden utskicket hör
    till; med den får svarsadressen trådens kod när svaren tas emot av Snajp.
    """
    tenant = tenant if tenant is not None else await _kund(storage, tenant_id)
    egen = plattformens_egen(tenant_id)
    if egen:
        # Snajps eget konto: alltid samma adress, vem som än skrev eller
        # godkände mejlet, och svaren till adressen själv. Mejlet går genom
        # standardsändaren (Resend på plattformens verifierade domän).
        adress, namn = egen
        inkorg = any(str(m.get("address") or "").strip().lower() == adress for m in await aktiva_inkorgar(storage, tenant_id))
        return Val(
            fran_adress=adress, fran_namn=namn or _foretagsnamn(tenant) or None, svar_till=adress,
            slag="egen", svarsvag="egen_doman", svar_syns=inkorg,
        )
    if not tenant.get("mejlval"):
        return Val(hinder=HINDER_MEJLVAL)
    if avsandare_id is None and trad_id:
        avsandare_id = await produktens_avsandare(storage, tenant_id, trad_id)
    rader = await synka(storage, tenant_id, tenant=tenant)
    cfg = await _domancfg(storage, tenant_id)
    # En inkorg på en reserverad domän (kopplad före kontrollen, eller med
    # punkt sist) blir aldrig svarsadress: svaren hade gått till en annan kund
    # eller till plattformen. From skyddas av skickar_fran.
    inkorgar = [m for m in await aktiva_inkorgar(storage, tenant_id) if not ar_reserverad(m.get("address"))]
    kundens = _kundens_domaner(cfg)
    snajp = _snajprad(rader)
    sandbara = sandbara_inkorgar(inkorgar, tenant)

    def fran(rad: dict) -> str | None:
        return skickar_fran(rad, kundens, snajp, sandbara)

    kandidater: list[dict] = []
    if avsandare_id:
        kandidater += [r for r in rader if r["id"] == avsandare_id]
    kandidater += [r for r in rader if r["standard"]]
    onskat = _SLAG_FOR_VAL.get(str(tenant.get("mejlval")))
    kandidater += [r for r in rader if r["slag"] == onskat]
    if snajp:
        kandidater.append(snajp)
    rad = next((r for r in kandidater if fran(r)), None)
    if rad is None:
        return Val(hinder=HINDER_SAKNAS)

    fran_adress = fran(rad)
    namn = rad.get("namn") or _foretagsnamn(tenant) or None
    genom_inkorgen = (
        rad["slag"] == "inkorg" and fran_adress == rad["adress"] and fran_adress in sandbara
        and _domandel(fran_adress) not in kundens
    )
    gemensam = dict(
        fran_adress=fran_adress, fran_namn=namn, slag=rad["slag"], avsandare_id=rad["id"],
        fran_snajpdoman=_domandel(fran_adress) == avsandardoman(),
        inkorg_id=str(sandbara[fran_adress]["id"]) if genom_inkorgen else None,
    )
    if genom_inkorgen:
        # Mejlet går från inkorgen, och svaren kommer dit.
        return Val(svar_till=fran_adress, svarsvag="inkorg", svar_syns=True, **gemensam)
    if inkorgar:
        return Val(svar_till=str(inkorgar[0]["address"]).strip().lower(), svarsvag="inkorg", svar_syns=True, **gemensam)
    if rad.get("svarslage") == "via_snajp" and mottagning_pa():
        kod = await storage.sakra_svarskod(tenant_id, trad_id) if trad_id else None
        # Utan tråd (provmejlet) finns ingen kod: svaret går då till
        # vidare-adressen, aldrig till en kod som pekar på en tråd.
        svar_till = svarsadress(kod) if kod else _adress_eller_inget(rad.get("vidare_till"))
        return Val(svar_till=svar_till, svarsvag="via_snajp", svar_syns=True, **gemensam)
    if rad.get("vidare_till"):
        return Val(svar_till=rad["vidare_till"], svarsvag="vidare", **gemensam)
    if gemensam["fran_snajpdoman"]:
        # Snajp-adressen har ingen brevlåda: utan svarsväg hade svaret försvunnit.
        return Val(hinder=HINDER_SVARSVAG, **gemensam)
    return Val(svarsvag="egen_doman", **gemensam)


async def produktens_avsandare(storage: Any, tenant_id: str, trad_id: str) -> str | None:
    """Avsändaren på produkten tråden hör till (tråd → lead → produkt), eller
    None när leadet saknar produkt eller produkten saknar avsändare."""
    trad = await storage.get_outreach_thread(tenant_id, trad_id)
    prospekt_id = (trad or {}).get("prospect_id")
    prospekt = await storage.get_prospect(tenant_id, str(prospekt_id)) if prospekt_id else None
    produkt_id = (prospekt or {}).get("produkt_id")
    produkt = await storage.hamta_produkt(tenant_id, str(produkt_id)) if produkt_id else None
    return str(produkt["avsandare_id"]) if produkt and produkt.get("avsandare_id") else None


def _domandel(adress: object) -> str | None:
    """Domänen i adressen, normaliserad (`normalisera_adress`)."""
    adress = normalisera_adress(adress)
    return adress.rsplit("@", 1)[1] if adress else None


def skickat_fran(meddelande: dict) -> dict[str, Any] | None:
    """Avsändaren ett skickat mejl gick med, så som leadets historik visar den
    ("Skickat från"). Läst ur meddelandet som det sparades (`Val.sparas`),
    aldrig ur dagens inställningar. None för mejl utan sparad avsändare (från
    före migration 186).

    `svar_till` är adressen mottagaren svarar till när den är en annan än
    avsändarens. En svarsadress med kod (Snajps svarsdomän) visas inte som
    adress: `svar_via_snajp` säger att Snajp tar emot svaret. Leverantörens id
    lämnar aldrig API:t."""
    adress = _adress_eller_inget(meddelande.get("fran_adress"))
    if not adress:
        return None
    svar = _adress_eller_inget(meddelande.get("svar_till"))
    via_snajp = bool(svar) and _domandel(svar) == svarsdoman()
    return {
        "adress": adress,
        "namn": str(meddelande.get("fran_namn") or "").strip() or None,
        "svar_till": None if via_snajp or svar == adress else svar,
        "svar_via_snajp": via_snajp,
    }


def _snajprad(rader: list[dict]) -> dict | None:
    """Kundens Snajp-adress på den nuvarande avsändardomänen."""
    return next((r for r in rader if r["slag"] == "snajp" and _domandel(r["adress"]) == avsandardoman()), None)


def skickar_fran(
    rad: dict, kundens: set[str], snajp: dict | None, sandbara: dict[str, dict] | None = None
) -> str | None:
    """Adressen mejlet går från med den här raden, eller None.

    * Snajp-adressen: bara på den nuvarande avsändardomänen.
    * En inkorg eller en rad av slaget egen: på kundens egen verifierade
      domän (`kundens`, `_kundens_domaner`). En inkorg som själv kan skicka
      (`sandbara`, `sandbara_inkorgar`) skickar från sin egen adress. En
      annan inkorg skickar från kundens Snajp-adress, med inkorgen som
      svarsadress."""
    doman = _domandel(rad["adress"])
    if rad["slag"] == "snajp":
        return rad["adress"] if doman and doman == avsandardoman() else None
    if doman and doman in kundens and doman not in reserverade_domaner():
        return rad["adress"]
    if rad["slag"] == "inkorg" and sandbara and rad["adress"] in sandbara and doman not in reserverade_domaner():
        return rad["adress"]
    if rad["slag"] == "inkorg":
        return snajp["adress"] if snajp else None
    return None


async def oversikt(storage: Any, tenant_id: str, *, tenant: dict | None = None) -> dict[str, Any]:
    """Allt sidan Inställningar › Mejl och rutan Välj hur ni skickar visar:
    valet, hur mejlen går i dag, avsändarna och de tre sätten med läge och
    skäl. Skapar Snajp-adressen om den saknas (den finns före valet)."""
    tenant = tenant if tenant is not None else await _kund(storage, tenant_id)
    rader = await synka(storage, tenant_id, tenant=tenant)
    cfg = await _domancfg(storage, tenant_id)
    inkorgar = await aktiva_inkorgar(storage, tenant_id)
    kundens = _kundens_domaner(cfg)
    snajp = _snajprad(rader)
    sandbara = sandbara_inkorgar(inkorgar, tenant)
    val = await valj(storage, tenant_id, tenant=tenant)
    if tenant.get("mejlval"):
        # valj synkar och kan ha flyttat standarden.
        rader = await storage.list_avsandare(tenant_id)
        snajp = _snajprad(rader)
    inkorgsrader = [r for r in rader if r["slag"] == "inkorg"]
    return {
        "mejlval": tenant.get("mejlval") or None,
        "idag": {
            "hinder": val.hinder, "fran_adress": val.fran_adress, "fran_namn": val.fran_namn,
            "svar_till": val.svar_till, "svarsvag": val.svarsvag, "svar_syns": val.svar_syns, "slag": val.slag,
            # Raden i `avsandare` som skickar i dag: sidan ändrar dess namn och svarsadress.
            "avsandare_id": val.avsandare_id,
        },
        "avsandare": [
            {
                "id": r["id"], "namn": r.get("namn") or "", "adress": r["adress"], "slag": r["slag"],
                "svarslage": r.get("svarslage") or "direkt", "vidare_till": r.get("vidare_till"),
                "standard": bool(r.get("standard")), "skickar_fran": skickar_fran(r, kundens, snajp, sandbara),
            }
            for r in rader
        ],
        "satt": {
            "egen_doman": {
                "tillganglig": True,
                "klar": bool(cfg and cfg.get("status") == "verified"),
                "doman": (cfg or {}).get("sending_domain"),
                "status": (cfg or {}).get("status"),
            },
            "inkorg": {
                "tillganglig": True,
                "klar": bool(inkorgar),
                "inkorgar": [str(m["address"]).strip().lower() for m in inkorgar],
                # Går mejlen från inkorgens egen adress? Bara när dess domän
                # är verifierad hos mejlleverantören.
                "fran_inkorgen": any(skickar_fran(r, kundens, snajp, sandbara) == r["adress"] for r in inkorgsrader),
                # Inloggningen hos Google och Microsoft (inkorg_oauth): de
                # leverantörer som är uppsatta i miljön. Microsoft 365 och
                # Outlook går bara att koppla så; utan klienten står de som
                # kommer snart.
                "inloggning": _inloggningar(),
                "microsoft365": "tillganglig" if "microsoft" in _inloggningar() else "kommer_snart",
                # En inkorg med app-lösenord skickar från sin egen adress (SMTP).
                "smtp": bool(get_settings().inkorg_smtp_sandning),
            },
            "snajp_adress": {
                "tillganglig": bool(snajp),
                "skal": None if snajp else "doman_saknas",
                "adress": snajp["adress"] if snajp else None,
                "klar": bool(snajp),
            },
        },
        # Snajp-adressen har ingen brevlåda: utan kopplad inkorg behövs en
        # adress dit svaren går.
        "behover_svarsadress": bool(snajp and not inkorgar and not snajp.get("vidare_till")),
        "mottagning": mottagning_pa(),
    }


def _inloggningar() -> list[str]:
    from ..email_pipeline.inkorg_oauth import tillgangliga

    return tillgangliga()
