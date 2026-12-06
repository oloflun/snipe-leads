"""Kundsynken in: en sats poster från ett källsystem blir bolag och personer.

Tre saker avgör kvaliteten, och de står här i ordning.

## 1. Vilken post är det?

    källans id  →  organisationsnummer  →  domän  →  namn

Källans id (crm_externa_id) är det säkra: samma post i HubSpot är samma post
hos oss, också efter ett namnbyte. Organisationsnumret är nästa: det är unikt
per kund i databasen, så två källor som beskriver samma bolag hamnar på samma
rad. Domän och namn används bara för poster UTAN organisationsnummer, och bara
när exakt en post matchar. Två "Bygg AB" slås aldrig ihop på namnet.
gmail.com, telia.com och liknande är aldrig en bolagsdomän.

## 2. Vad vinner när källan och Snajp säger olika?

Avgörs fält för fält av anslutningens konfliktregel:

- `kallan_vinner`  källans värde gäller (standard: källan är kundens register).
- `snajp_vinner`   ett fält någon ändrat för hand i Snajp står kvar.
- `nyast_vinner`   det som ändrades senast gäller. Kräver att källan skickar
                   en ändringstid; annars räknas handändringen som nyast.

Ett fält källan inte skickar rörs aldrig: en sats med bara namn och telefon
tömmer inte adressen.

## 3. Vad händer med det som försvunnit ur källan?

Bara en FULL synk kan veta det. När den avslutas jämförs källans poster med
dem körningen nämnde, och anslutningens `saknade` avgör: `behall`,
`tidigare_kund` (kunden blir tidigare kund) eller `ta_bort` (mjuk radering).
En full synk utan en enda post gör ingenting: ett tomt svar från källan är
oftare ett fel än en tömd kundstock.

Synken hoppar över fält som inte går att tolka, inte posten: en kund med ett
felskrivet telefonnummer ska fortfarande bli en kund. Felen sparas på
körningen (crm_synkkorningar.fel) så att de går att rätta i källan.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any

from .. import omfang
from . import adaptrar, falt, handelser, lagring, supportrapport

#: Styr och härledda fält som inte jämförs mot källan.
_HARLEDDA = ("namnnyckel", "orgnr_nyckel", "enskild_firma", "doman")
_HOR_IHOP = {"orgnr": ("orgnr_nyckel", "enskild_firma"), "webbplats": ("doman",), "namn": ("namnnyckel",)}
#: Fält som inte nämns i händelseloggen: de följer av andra fält eller är bokföring.
_TYSTA = (*_HARLEDDA, "manuellt_andrade", "raderad_at", "updated_at")
#: Skäl där raden inte får bära ett namn i felloggen: posten är en privatperson
#: eller hör till någon som begärt begränsad behandling.
_UTAN_NAMN = ("privatperson", "behandlingen_ar_begransad")


#: Fälten som bär en Kontakta inte-spärr ur posten: (spärrens slag, postens fält).
_SPARRFALT = {
    "bolag": (("epost", "epost"), ("telefon", "telefon"), ("orgnr", "orgnr_nyckel")),
    "person": (("epost", "epost"), ("telefon", "telefon"), ("telefon", "mobil")),
}


class HavaKraverForetag(PermissionError):
    """Att häva Kontakta inte på en post är ägarens och adminens
    (granskningen RM2), som att häva en spärr i spärrlistan."""


def _far_hava() -> bool:
    o = omfang.begaran()
    return o is None or o.far("foretag")


async def _blockerar(storage: Any, tenant_id: str, objekt: str, post: dict[str, Any]) -> bool:
    """Gör posten att en adress inte får utskick? Bolaget med Kontakta inte,
    och personen med det själv eller hos ett sådant bolag (samma urval som
    `lagring.kontakta_inte_adresser`)."""
    if post.get("kontakta_inte"):
        return True
    if objekt == "person" and post.get("bolag_id"):
        bolag = await lagring.hamta_post(storage, tenant_id, "bolag", str(post["bolag_id"]))
        return bool((bolag or {}).get("kontakta_inte"))
    return False


async def _bevara_kontakta_inte(
    storage: Any, tenant_id: str, objekt: str, post: dict[str, Any], *, via: str, aktor: str | None,
    med_personerna: bool = False,
) -> None:
    """Kontakta inte följer inte med när posten raderas eller dess adress byts
    (granskningen RM2): adresserna, numren och organisationsnumret som posten
    spärrar läggs i spärrlistan, där bara ägaren och admin häver dem. Spärren
    gäller då vem som än raderar posten och vilken väg det sker. `med_personerna`:
    ett bolag med Kontakta inte spärrar också sina personer."""
    from . import sparr

    if not await _blockerar(storage, tenant_id, objekt, post):
        return
    varden = [(slag, post.get(falt_)) for slag, falt_ in _SPARRFALT[objekt]]
    if objekt == "bolag" and med_personerna and post.get("kontakta_inte"):
        for person in await lagring.hitta_poster(storage, tenant_id, "person", "bolag_id", [post["id"]]):
            varden += [(slag, person.get(falt_)) for slag, falt_ in _SPARRFALT["person"]]
    kalla = via if via in sparr.KALLOR else "api"
    for slag, varde in varden:
        if not varde:
            continue
        try:
            await sparr.lagg_till(
                storage, tenant_id, kanal="alla", slag=slag, varde=varde, orsak="annat", kalla=kalla,
                anteckning="Kontakta inte på en post som raderades eller ändrades.",
                bolag_id=post["id"] if objekt == "bolag" else None,
                person_id=post["id"] if objekt == "person" else None, via=via, aktor=aktor)
        except sparr.OgiltigSparr:
            # Ett äldre värde som inte går att normalisera.
            continue


#: Personens källa (GDPR art. 14, migration 165): var uppgiften FÖRST kom
#: ifrån, och när. En synk fyller ett tomt fält men skriver aldrig över ett
#: som redan står, vad konfliktregeln än säger.
KALLFALT = ("kalla_typ", "kalla_namn", "insamlad_at")


def _andrade(skriv: dict[str, Any]) -> list[str]:
    return [k for k in skriv if k not in _TYSTA]

#: Mappning där källans nycklar ÄR målfälten. För poster som redan har
#: CRM:ets egna fältnamn (API:t och appen), så att samma kontroller gäller.
IDENTITET = {
    objekt: {**{f: f for f in adaptrar.MALFALT[objekt]}, "externt_id": "externt_id",
             "uppdaterad": "uppdaterad", "raderad": "raderad"}
    for objekt in adaptrar.OBJEKT
}


@dataclass
class Utfall:
    status: str  # skapad | uppdaterad | oforandrad | hoppad | konflikt | raderad
    index: int
    id: str | None = None
    externt_id: str | None = None
    orsak: str | None = None
    #: Fält där Snajps värde stod kvar enligt konfliktregeln.
    behallna: list[str] = field(default_factory=list)
    fel: list[dict[str, Any]] = field(default_factory=list)
    #: Bolagets namn, så att den som läser felen ser vilken rad det gäller.
    #: Sätts aldrig för en person eller en privatperson.
    namn: str | None = None
    #: Posten som redan har nyckeln, vid en konflikt.
    krockar_med: str | None = None

    def som_dict(self) -> dict[str, Any]:
        ut = {"index": self.index, "status": self.status, "id": self.id, "externt_id": self.externt_id}
        if self.orsak:
            ut["orsak"] = self.orsak
        if self.krockar_med:
            ut["krockar_med"] = self.krockar_med
        if self.behallna:
            ut["behallna_falt"] = self.behallna
        if self.fel:
            ut["faltfel"] = self.fel
        return ut


def _hash(m: adaptrar.Mappad) -> str:
    stoff = json.dumps([m.falt, m.extra, m.raderad], sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(stoff.encode()).hexdigest()


def _andringar(
    post: dict[str, Any], m: adaptrar.Mappad, regel: str
) -> tuple[dict[str, Any], list[str]]:
    """(fält att skriva, fält där Snajps värde stod kvar)."""
    manuellt: dict[str, str] = dict(post.get("manuellt_andrade") or {})
    skriv: dict[str, Any] = {}
    behallna: list[str] = []
    for namn, nytt in m.falt.items():
        if namn in _HARLEDDA or namn not in lagring.TABELLER[_tabell(post)] or post.get(namn) == nytt:
            continue
        if namn in KALLFALT and post.get(namn) is not None:
            continue
        hand = manuellt.get(namn)
        if hand and regel == "snajp_vinner":
            behallna.append(namn)
            continue
        if hand and regel == "nyast_vinner" and (not m.uppdaterad or lagring._tid(hand) >= lagring._tid(m.uppdaterad)):
            behallna.append(namn)
            continue
        skriv[namn] = nytt
        for foljer in _HOR_IHOP.get(namn, ()):
            if foljer in m.falt:
                skriv[foljer] = m.falt[foljer]
        manuellt.pop(namn, None)
    extra = {**(post.get("extra") or {}), **m.extra}
    if extra != (post.get("extra") or {}):
        skriv["extra"] = extra
    if skriv and manuellt != (post.get("manuellt_andrade") or {}):
        skriv["manuellt_andrade"] = manuellt
    return skriv, behallna


def _tabell(post: dict[str, Any]) -> str:
    return "crm_bolag" if "namnnyckel" in post else "crm_personer"


async def _sparrar(storage: Any, tenant_id: str) -> tuple[set[str], set[str]]:
    """(avregistrerade adresser hos kunden, adresser med begränsad behandling).
    Kastar aldrig: utan underlag synkas posten, och utskicken har sin egen vakt."""
    try:
        return await storage.list_suppressions(tenant_id), await storage.list_begransade(tenant_id)
    except Exception:  # noqa: BLE001
        return set(), set()


async def synka_sats(
    storage: Any,
    tenant_id: str,
    anslutning: dict[str, Any],
    korning: dict[str, Any],
    objekt: str,
    poster: list[Any],
    *,
    mappning: dict[str, dict[str, Any]] | None = None,
    torrkorning: bool = False,
) -> dict[str, Any]:
    """Synkar en sats och lägger utfallet på körningen. Vid `torrkorning`
    skrivs ingenting: svaret visar vad som SKULLE hända, för att prova en
    mappning."""
    regler = mappning or adaptrar.gallande_mappning(anslutning["system"], anslutning.get("mappning"))
    mappade = adaptrar.mappa_sats(poster, objekt, regler)
    avregistrerade, begransade = await _sparrar(storage, tenant_id)

    externa = await lagring.externa_for_kalla(
        storage, tenant_id, anslutning["id"], objekt, [m.externt_id for m in mappade])
    kanda = {p["id"]: p for p in await lagring.hitta_poster(
        storage, tenant_id, objekt, "id", [e["post_id"] for e in externa.values()], med_raderade=True)}

    if objekt == "bolag":
        per_orgnr = {p["orgnr_nyckel"]: p for p in await lagring.hitta_poster(
            storage, tenant_id, "bolag", "orgnr_nyckel", [m.falt.get("orgnr_nyckel") for m in mappade])}
        utan = [m for m in mappade if not m.falt.get("orgnr_nyckel")]
        per_doman = _unika(await lagring.hitta_poster(
            storage, tenant_id, "bolag", "doman",
            [m.falt.get("doman") for m in utan if not falt.doman_ar_privat(m.falt.get("doman"))]), "doman")
        per_namn = _unika(await lagring.hitta_poster(
            storage, tenant_id, "bolag", "namnnyckel",
            [falt.namnnyckel(m.falt.get("namn")) for m in utan if m.falt.get("namn")]), "namnnyckel")
        bolag_for = {}
    else:
        per_epost = {p["epost"]: p for p in await lagring.hitta_poster(
            storage, tenant_id, "person", "epost", [m.falt.get("epost") for m in mappade])}
        bolag_externa = await lagring.externa_for_kalla(
            storage, tenant_id, anslutning["id"], "bolag", [m.falt.get("bolag_externt_id") for m in mappade])
        bolag_for = {eid: rad["post_id"] for eid, rad in bolag_externa.items()}
        bolag_per_orgnr = {p["orgnr_nyckel"]: p["id"] for p in await lagring.hitta_poster(
            storage, tenant_id, "bolag", "orgnr_nyckel", [m.falt.get("bolag_orgnr_nyckel") for m in mappade])}

    utfall: list[Utfall] = []
    logg: list[handelser.Handelse] = []
    for index, m in enumerate(mappade):
        u = Utfall("hoppad", index, externt_id=m.externt_id, fel=m.fel)
        utfall.append(u)
        if objekt == "bolag" and not m.falt.get("privatperson"):
            u.namn = m.falt.get("namn")
        if m.hoppa_over:
            u.orsak = "hoppas_over_enligt_mappningen"
            continue
        if objekt == "bolag" and m.falt.get("privatperson") and not anslutning.get("privatpersoner"):
            # Antons svar 2026-11-26: privatpersoner hoppas över om inte
            # anslutningen uttryckligen slår på dem. Snajp är ett B2B-verktyg,
            # och det register som inte behövs ska inte finnas.
            u.orsak = "privatperson"
            continue
        extern = externa.get(m.externt_id) if m.externt_id else None
        post = kanda.get(extern["post_id"]) if extern else None

        if objekt == "bolag":
            nyckel = m.falt.get("orgnr_nyckel")
            pa_orgnr = per_orgnr.get(nyckel) if nyckel else None
            if post and pa_orgnr and pa_orgnr["id"] != post["id"]:
                u.status, u.id, u.orsak = "konflikt", post["id"], "orgnr_tillhor_annat_bolag"
                u.krockar_med = pa_orgnr["id"]
                continue
            if post is None:
                post = pa_orgnr
            if post is None and not nyckel:
                post = (per_doman.get(m.falt.get("doman"))
                        or per_namn.get(falt.namnnyckel(m.falt.get("namn")) if m.falt.get("namn") else None))
            if m.falt.get("namn"):
                m.falt["namnnyckel"] = falt.namnnyckel(m.falt["namn"])
        else:
            adress = m.falt.get("epost")
            if adress and adress in begransade:
                u.orsak = "behandlingen_ar_begransad"
                continue
            if adress and adress in avregistrerade:
                m.falt["kontakta_inte"] = True
            if post is None and adress:
                post = per_epost.get(adress)
            bolag_id = (bolag_for.get(m.falt.pop("bolag_externt_id", None))
                        or bolag_per_orgnr.get(m.falt.pop("bolag_orgnr_nyckel", None)))
            m.falt.pop("bolag_externt_id", None)
            m.falt.pop("bolag_orgnr_nyckel", None)
            if bolag_id:
                m.falt["bolag_id"] = bolag_id

        if m.raderad:
            if post and not post.get("raderad_at"):
                u.status, u.id = "raderad", post["id"]
                if not torrkorning:
                    await _bevara_kontakta_inte(storage, tenant_id, objekt, post, via="synk", aktor=None,
                                                med_personerna=True)
                    await lagring.uppdatera_post(storage, tenant_id, objekt, post["id"],
                                                 {"raderad_at": lagring.nu()})
                    post["raderad_at"] = lagring.nu()
                    logg.append(handelser.Handelse(objekt, post["id"], "raderad", post=post))
            else:
                u.orsak, u.id = "redan_borta", post["id"] if post else None
            await _markera(storage, tenant_id, anslutning, korning, objekt, m, extern, post, torrkorning)
            continue

        ny_hash = _hash(m)
        if post is None:
            har_namn = m.falt.get("namn") if objekt == "bolag" else (
                m.falt.get("epost") or m.falt.get("fornamn") or m.falt.get("efternamn"))
            if not har_namn:
                u.orsak = "saknar_namn" if objekt == "bolag" else "saknar_namn_och_epost"
                continue
            u.status = "skapad"
            ny = {**m.falt, "extra": m.extra, "kalla": "synk"}
            if objekt == "bolag":
                ny.setdefault("relation", anslutning.get("standardrelation") or "kund")
            else:
                # Utan giltig källtyp från källan är källan synken från
                # anslutningen, och uppgiften samlades in nu. Källans namn
                # ersätts då också: typ och namn ska beskriva samma ursprung.
                if not ny.get("kalla_typ"):
                    ny["kalla_typ"] = "synk"
                    ny["kalla_namn"] = anslutning.get("namn")
                ny.setdefault("insamlad_at", lagring.nu())
            if torrkorning:
                # Inget skrivs, men posten som SKULLE skapas ska synas för nästa rad i
                # satsen. Annars sa förhandsvisningen "skapad" om två rader för samma
                # bolag, där synken skapar en och uppdaterar den med den andra.
                post = {**ny, "id": None}
            else:
                try:
                    post = await lagring.skapa_post(storage, tenant_id, objekt, ny)
                except lagring.FinnsRedan:
                    # En annan sats hann före med samma orgnr eller adress.
                    u.status, u.orsak = "konflikt", "finns_redan"
                    continue
                logg.append(handelser.Handelse(objekt, post["id"], "skapad", post=post))
        else:
            u.id = post["id"]
            if extern and extern.get("innehallshash") == ny_hash and not post.get("raderad_at"):
                u.status = "oforandrad"
            else:
                skriv, u.behallna = _andringar(post, m, anslutning.get("konfliktregel") or "kallan_vinner")
                if post.get("raderad_at"):
                    skriv["raderad_at"] = None
                u.status = "uppdaterad" if skriv else "oforandrad"
                if skriv and torrkorning:
                    # Som ovan: nästa rad för samma post ska se det den här raden hade skrivit.
                    post = {**post, **skriv}
                if skriv and not torrkorning:
                    try:
                        post = await lagring.uppdatera_post(storage, tenant_id, objekt, post["id"], skriv) or post
                    except lagring.FinnsRedan:
                        u.status, u.orsak = "konflikt", "finns_redan"
                        continue
                    logg.append(handelser.Handelse(
                        objekt, post["id"], "aterstalld" if "raderad_at" in skriv else "andrad",
                        falt=_andrade(skriv), post=post))
        u.id = post["id"] if post else None
        # Senare poster i samma sats ska se den här: två rader för samma bolag
        # i en fil blir en post, inte en krock.
        if post and objekt == "bolag":
            if post.get("orgnr_nyckel"):
                per_orgnr[post["orgnr_nyckel"]] = post
            # Också utan nummer: nästa rad med samma domän eller samma namn är samma bolag,
            # som den hade varit i nästa sats (2026-11-30, handoffen § 5). Den första
            # posten på en nyckel står kvar; samma post ersätts med sin nyare form.
            for karta, nyckel in ((per_doman, post.get("doman")), (per_namn, post.get("namnnyckel"))):
                if not nyckel or (karta is per_doman and falt.doman_ar_privat(nyckel)):
                    continue
                if nyckel not in karta or karta[nyckel].get("id") == post.get("id"):
                    karta[nyckel] = post
        elif post and post.get("epost"):
            per_epost[post["epost"]] = post
        if post and post.get("id"):
            kanda[post["id"]] = post
        ny_extern = await _markera(storage, tenant_id, anslutning, korning, objekt, m, extern, post,
                                   torrkorning, ny_hash)
        if ny_extern and m.externt_id:
            externa[m.externt_id] = ny_extern

    delta = {"totalt": len(utfall)}
    for u in utfall:
        nyckel = {"skapad": "skapade", "uppdaterad": "uppdaterade", "oforandrad": "oforandrade",
                  "hoppad": "hoppade", "konflikt": "konflikter", "raderad": "borttagna"}[u.status]
        delta[nyckel] = delta.get(nyckel, 0) + 1
    fel = [{"objekt": objekt, "index": u.index, "externt_id": u.externt_id,
            **({"namn": u.namn} if u.namn and u.orsak not in _UTAN_NAMN else {}),
            **({"orsak": u.orsak} if u.orsak else {}),
            **({"krockar_med": u.krockar_med} if u.krockar_med else {}),
            **({"faltfel": u.fel} if u.fel else {})}
           for u in utfall if u.fel or u.status in ("hoppad", "konflikt")]
    if not torrkorning:
        await lagring.rakna_korning(storage, tenant_id, korning["id"], delta, fel)
        await handelser.logga(storage, tenant_id, logg, kalla="synk", aktor=f"anslutning:{anslutning['namn']}")
    return {"summering": delta, "poster": [u.som_dict() for u in utfall], "omappade": _omappade(mappade),
            "okanda": _okanda(mappade)}


def _okanda(mappade: list[adaptrar.Mappad]) -> list[dict[str, Any]]:
    """Värden som ett uppslag inte kände, per målfält, med hur många poster som bar dem.
    De tjugo vanligaste: det är kategorier (status, typ), och listan är till för att
    kunden ska kunna lägga dem i anslutningens uppslag."""
    antal: dict[tuple[str, str], int] = {}
    for m in mappade:
        for par in m.okanda:
            antal[par] = antal.get(par, 0) + 1
    ordnade = sorted(antal.items(), key=lambda par: (-par[1], par[0]))[:20]
    return [{"falt": mal, "varde": varde, "antal": n} for (mal, varde), n in ordnade]


def _omappade(mappade: list[adaptrar.Mappad]) -> list[dict[str, Any]]:
    """Källans fält som ingen regel läste, med hur många poster som hade ett
    värde där. Bara namnen: värdena kan vara personuppgifter."""
    antal: dict[str, int] = {}
    for m in mappade:
        for namn in m.oanvanda:
            antal[namn] = antal.get(namn, 0) + 1
    return [{"falt": namn, "antal": n} for namn, n in sorted(antal.items(), key=lambda par: (-par[1], par[0]))[:50]]


def _unika(poster: list[dict[str, Any]], kolumn: str) -> dict[str, dict[str, Any]]:
    """Bara värden som pekar ut exakt en post."""
    per: dict[str, list[dict[str, Any]]] = {}
    for p in poster:
        per.setdefault(p[kolumn], []).append(p)
    return {k: v[0] for k, v in per.items() if len(v) == 1}


async def _markera(storage, tenant_id, anslutning, korning, objekt, m, extern, post, torrkorning,
                   ny_hash: str | None = None):
    """Källans id sett i den här körningen. Utan id hos källan finns inget att minnas."""
    if torrkorning or not m.externt_id or not post:
        return None
    try:
        return await lagring.satt_externt_id(
            storage, tenant_id, befintlig=extern, anslutning_id=anslutning["id"], objekt=objekt,
            externt_id=m.externt_id, post_id=post["id"], senast_korning=korning["id"],
            extern_uppdaterad_at=m.uppdaterad,
            **({"innehallshash": ny_hash} if ny_hash else {}))
    except lagring.FinnsRedan:
        return None


async def slutfor(
    storage: Any, tenant_id: str, anslutning: dict[str, Any], korning: dict[str, Any]
) -> dict[str, Any]:
    """Avslutar körningen. En full synk tar hand om det som saknades i källan."""
    korning = await lagring.hamta_korning(storage, tenant_id, korning["id"]) or korning
    _, begransade = await _sparrar(storage, tenant_id)
    borttagna, fel = 0, None
    logg: list[handelser.Handelse] = []
    regel = anslutning.get("saknade") or "behall"
    if korning["lage"] == "full" and regel != "behall":
        if not korning["totalt"]:
            fel = "tom_full_synk"
        else:
            for objekt in adaptrar.OBJEKT:
                saknade = await lagring.externa_ej_sedda(storage, tenant_id, anslutning["id"], objekt, korning["id"])
                poster = await lagring.hitta_poster(storage, tenant_id, objekt, "id", [s["post_id"] for s in saknade])
                for post in poster:
                    if (post.get("epost") or "").casefold() in begransade:
                        continue
                    if regel == "ta_bort":
                        andring = {"raderad_at": lagring.nu()}
                        await _bevara_kontakta_inte(storage, tenant_id, objekt, post, via="synk", aktor=None,
                                                    med_personerna=True)
                    elif objekt == "bolag" and post["relation"] == "kund":
                        andring = {"relation": "tidigare_kund"}
                    else:
                        continue
                    ny = await lagring.uppdatera_post(storage, tenant_id, objekt, post["id"], andring) or post
                    logg.append(handelser.Handelse(
                        objekt, post["id"], "raderad" if regel == "ta_bort" else "andrad",
                        falt=_andrade(andring), post=ny))
                    borttagna += 1
    for objekt in adaptrar.OBJEKT:
        await lagring.tom_papperskorg(storage, tenant_id, objekt, undanta=begransade)
    await lagring.tom_papperskorgarna(storage, tenant_id)
    await lagring.uppdatera_anslutning(storage, tenant_id, anslutning["id"], senaste_synk_at=lagring.nu())
    await handelser.logga(storage, tenant_id, logg, kalla="synk", aktor=f"anslutning:{anslutning['namn']}")
    klar = await lagring.avsluta_korning(storage, tenant_id, korning["id"],
                                         status="failed" if fel else "completed", error=fel, borttagna=borttagna)
    if klar:
        # Fel går vidare till supporten med hela rapporten (migration 163).
        klar = await supportrapport.lamna(storage, tenant_id, anslutning, klar)
        from . import webhooks

        await webhooks.koa(storage, tenant_id, [("sync.completed", {
            "object": "sync_run", "id": klar["id"], "connection": anslutning["namn"], "mode": klar["lage"],
            "status": klar["status"], "error": klar.get("error"),
            "counts": {k: klar[k] for k in lagring.RAKNARE}})])
    return klar


# -- Poster som skrivs för hand (API:t och appen) ----------------------------


class OgiltigPost(ValueError):
    """Fälten gick inte att tolka. `fel` är listan API:t lämnar ut."""

    def __init__(self, fel: list[dict[str, Any]]) -> None:
        super().__init__("ogiltig post")
        self.fel = fel


def _tolka(objekt: str, falten: dict[str, Any]) -> adaptrar.Mappad:
    m = adaptrar.mappa(falten, objekt, IDENTITET)
    if m.fel:
        raise OgiltigPost(m.fel)
    if isinstance(falten.get("extra"), dict):
        m.extra = {str(k)[:60]: v for k, v in list(falten["extra"].items())[:50]
                   if not isinstance(v, (dict, list))}
    if objekt == "bolag" and m.falt.get("namn"):
        m.falt["namnnyckel"] = falt.namnnyckel(m.falt["namn"])
    if objekt == "person":
        m.falt.pop("bolag_externt_id", None)
        m.falt.pop("bolag_orgnr_nyckel", None)
        if falten.get("bolag_id"):
            m.falt["bolag_id"] = str(falten["bolag_id"])
    return m


async def skapa(
    storage: Any, tenant_id: str, objekt: str, falten: dict[str, Any], *, kalla: str,
    via: str = "api", aktor: str | None = None,
) -> tuple[dict, bool]:
    """(posten, skapad). Ett bolag med ett organisationsnummer som redan finns,
    eller en person med en adress som redan finns, uppdateras i stället:
    ett bolag, en rad."""
    m = _tolka(objekt, falten)
    if objekt == "bolag" and not m.falt.get("namn"):
        raise OgiltigPost([{"falt": "namn", "kod": "saknas"}])
    if objekt == "person" and not (m.falt.get("epost") or m.falt.get("fornamn") or m.falt.get("efternamn")):
        raise OgiltigPost([{"falt": "epost", "kod": "saknar_namn_och_epost"}])
    kolumn, varde = (("orgnr_nyckel", m.falt.get("orgnr_nyckel")) if objekt == "bolag"
                     else ("epost", m.falt.get("epost")))
    befintlig = (await lagring.hitta_poster(storage, tenant_id, objekt, kolumn, [varde]))[:1] if varde else []
    if befintlig:
        return await andra(storage, tenant_id, objekt, befintlig[0]["id"], falten, via=via, aktor=aktor), False
    ny = {**m.falt, "extra": m.extra, "kalla": kalla}
    if objekt == "person":
        # Källans typ anges av den som skriver, eller lämnas tom: det ska gå
        # att se vilka personer som saknar källa. Insamlingsdagen är i dag.
        ny.setdefault("insamlad_at", lagring.nu())
    post = await lagring.skapa_post(storage, tenant_id, objekt, ny)
    await handelser.logga(storage, tenant_id, [handelser.Handelse(objekt, post["id"], "skapad", post=post)],
                          kalla=via, aktor=aktor)
    return post, True


async def andra(
    storage: Any, tenant_id: str, objekt: str, rad_id: str, falten: dict[str, Any], *,
    via: str = "api", aktor: str | None = None,
) -> dict | None:
    """Ändrar de fält som skickas. Varje ändrat fält märks som ändrat för hand,
    så att konfliktregeln vet om det vid nästa synk. `None` tömmer fältet."""
    post = await lagring.hamta_post(storage, tenant_id, objekt, rad_id)
    if post is None:
        return None
    m = _tolka(objekt, {k: v for k, v in falten.items() if v is not None})
    skriv = {k: v for k, v in m.falt.items() if k in lagring.TABELLER[_tabell(post)] and post.get(k) != v}
    for namn, varde in falten.items():
        if varde is None and namn in adaptrar.MALFALT[objekt] and namn not in ("namn", "relation", "land"):
            if post.get(namn) is not None:
                skriv[namn] = None
            for foljer in _HOR_IHOP.get(namn, ()):
                skriv[foljer] = False if foljer == "enskild_firma" else None
    if objekt == "person" and "bolag_id" in falten and falten["bolag_id"] != post.get("bolag_id"):
        skriv["bolag_id"] = falten["bolag_id"]
    if objekt == "bolag" and skriv.get("privatperson", post.get("privatperson")):
        # En privatperson går inte att göra kontaktbar (migration 161).
        skriv.pop("kontakta_inte", None)
        if not post.get("kontakta_inte"):
            skriv["kontakta_inte"] = True
    if isinstance(falten.get("extra"), dict):
        extra = {**(post.get("extra") or {}), **m.extra}
        extra = {k: v for k, v in extra.items() if falten["extra"].get(k, "") is not None}
        if extra != (post.get("extra") or {}):
            skriv["extra"] = extra
    if not skriv:
        return post
    if await _blockerar(storage, tenant_id, objekt, post):
        # Kontakta inte hävs bara av ägaren och admin (granskningen RM2). Byts
        # adressen, numret eller bolaget står spärren kvar på det gamla värdet.
        if post.get("kontakta_inte") and skriv.get("kontakta_inte") is False and not _far_hava():
            raise HavaKraverForetag()
        rors = any(f in skriv for _, f in _SPARRFALT[objekt]) or (objekt == "person" and "bolag_id" in skriv)
        if rors:
            await _bevara_kontakta_inte(storage, tenant_id, objekt, post, via=via, aktor=aktor)
    tid = lagring.nu()
    skriv["manuellt_andrade"] = {**(post.get("manuellt_andrade") or {}),
                                 **{k: tid for k in skriv if k not in _HARLEDDA and k != "extra"}}
    ny = await lagring.uppdatera_post(storage, tenant_id, objekt, rad_id, skriv)
    if ny:
        await handelser.logga(storage, tenant_id, [
            handelser.Handelse(objekt, rad_id, "andrad", falt=_andrade(skriv), post=ny)], kalla=via, aktor=aktor)
    return ny


async def radera(
    storage: Any, tenant_id: str, objekt: str, rad_id: str, *, permanent: bool = False,
    via: str = "api", aktor: str | None = None,
) -> bool:
    """Mjuk radering: posten ligger i papperskorgen i 30 dagar och går att
    återställa. `permanent` tömmer den direkt. I båda fallen finns id och
    raderingstid kvar som gravsten för den som synkar ut."""
    post = await lagring.hamta_post(storage, tenant_id, objekt, rad_id, med_raderade=permanent)
    if post is None or post.get("kalla") == lagring.GRAVSTEN:
        return False
    _, begransade = await _sparrar(storage, tenant_id)
    if permanent and (post.get("epost") or "").casefold() in begransade:
        raise BegransadBehandling()
    # Spärren överlever raderingen (granskningen RM2, docs/BESLUT.md 2026-12-06).
    await _bevara_kontakta_inte(storage, tenant_id, objekt, post, via=via, aktor=aktor, med_personerna=True)
    if permanent:
        await lagring.gor_gravsten(storage, tenant_id, objekt, rad_id, via=via, aktor=aktor)
    else:
        ny = await lagring.uppdatera_post(storage, tenant_id, objekt, rad_id, {"raderad_at": lagring.nu()})
        await handelser.logga(storage, tenant_id, [handelser.Handelse(objekt, rad_id, "raderad", post=ny)],
                              kalla=via, aktor=aktor)
    await lagring.tom_papperskorg(storage, tenant_id, objekt, undanta=begransade)
    await lagring.tom_papperskorgarna(storage, tenant_id)
    return True


class BegransadBehandling(ValueError):
    """Adressen har begränsad behandling (GDPR art. 18). Uppgifterna får
    ligga kvar i papperskorgen men inte tömmas förrän begränsningen hävts."""


class RedanTomd(ValueError):
    """Posten är permanent raderad och går inte att återställa."""


async def aterstall(
    storage: Any, tenant_id: str, objekt: str, rad_id: str, *, via: str = "api", aktor: str | None = None,
) -> dict | None:
    """Tar tillbaka en post ur papperskorgen. Höjer `lagring.FinnsRedan` om
    organisationsnumret eller adressen hunnit tas av en annan post."""
    post = await lagring.hamta_post(storage, tenant_id, objekt, rad_id, med_raderade=True)
    if post is None or not post.get("raderad_at"):
        return post
    if post.get("kalla") == lagring.GRAVSTEN:
        raise RedanTomd()
    ny = await lagring.uppdatera_post(storage, tenant_id, objekt, rad_id, {"raderad_at": None})
    await handelser.logga(storage, tenant_id, [handelser.Handelse(objekt, rad_id, "aterstalld", post=ny)],
                          kalla=via, aktor=aktor)
    return ny
