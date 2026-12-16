"""Inställningar › Mejl › Signatur (Sebbe 2026-12-10).

Signaturen skrivs i en editor som i Gmail: text med formatering, bilder och
filer från datorn i den storlek man vill, och ett val av vilka mejl den
läggs under (nya utskick, uppföljningar eller båda). Varje användare kan ha
en egen. Var och en läggs under mejlen till leads där användaren är
ansvarig (`prospects.ansvarig_anvandare`); övriga mejl får arbetsytans
signatur. Valet görs i kod i `leads/signatur.py:valj`.

Lagringen:

* arbetsytans signatur i `agent_configs.settings["signatur"]` (samma nyckel
  som förut, så att alla läsare av den gamla fältsignaturen fortsätter att
  fungera),
* användarnas i `settings["signaturer"][<användarens id>]`,
* bilder och filer i `signaturfiler` (migration 210), publika på webbens
  `/epost/signatur/<id>`.

Rätten: var och en skriver sin egen signatur (rollen arbeta); arbetsytans och
andras kräver ägare eller admin (rollen mejl). Ett anrop utan användare
(skript) får allt, som i resten av API:t (omfang.py).
"""

from __future__ import annotations

import base64
import binascii
import logging
from typing import Any, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field

from .. import omfang, testlage
from ..leads import signatur as signatur_modul
from ..leads.signatur_html import MAX_HTML
from ..leads.utskicksfot import minimalfot
from .deps import kraev_uuid, require_tenant

logger = logging.getLogger("snajp-support.leads")

router = APIRouter()

#: Största fil som går att ladda upp, och taket per kund.
MAX_FIL = 5 * 1024 * 1024
MAX_FILER_PER_KUND = 200
MAX_BYTE_PER_KUND = 100 * 1024 * 1024

#: Filtyperna som går att ladda upp. Bilderna visas i mejlet; de andra blir en länk.
BILDTYPER = {"image/png", "image/jpeg", "image/gif", "image/webp"}
FILTYPER = BILDTYPER | {
    "application/pdf",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.ms-excel",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.ms-powerpoint",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "text/plain",
    "text/calendar",
    "text/vcard",
}

#: Filens första byte per bildtyp: en fil som påstår sig vara en bild ska vara en.
_MAGI = {
    "image/png": (b"\x89PNG\r\n\x1a\n",),
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/gif": (b"GIF87a", b"GIF89a"),
    "image/webp": (b"RIFF",),
}

Galler = Literal["alla", "nya", "uppfoljningar"]


class SignaturBody(BaseModel):
    aktiv: bool = True
    html: str = Field("", max_length=MAX_HTML * 2)
    galler: Galler = "alla"


class FilBody(BaseModel):
    filnamn: str = Field(..., min_length=1, max_length=200)
    mime: str = Field(..., min_length=3, max_length=100)
    data: str = Field(..., min_length=4, max_length=(MAX_FIL * 4) // 3 + 8)


class FotBody(BaseModel):
    #: False: ingen egen fot (Snajps fot gäller); fälten nedan läses då inte.
    egen: bool = True
    text: str = Field("", max_length=2000)
    policytext: str = Field("", max_length=400)
    avregistreringstext: str = Field("", max_length=400)
    #: Länken till kundens integritetspolicy. None rör den inte; den sparas i
    #: kundregistret, samma fält som under Inställningar › Företaget.
    policy_url: str | None = Field(None, max_length=500)


class ProvBody(BaseModel):
    html: str = Field("", max_length=MAX_HTML * 2)
    galler: Galler = "alla"
    sprak: Literal["sv", "en"] = "sv"


def _rattigheter() -> tuple[str | None, bool]:
    """(användarens id, får ändra arbetsytans och andras signaturer)."""
    o = omfang.begaran()
    if o is None:
        return None, True
    return omfang.som_uuid(o.anvandare), o.far("mejl")


def _nekad(sv: str, en: str) -> HTTPException:
    return HTTPException(status_code=403, detail={"code": "signatur_nekad", "message": en, "meddelande": sv})


def _vy(varde: Any) -> dict[str, Any]:
    """En signatur som editorn läser den: också en avstängd kommer tillbaka."""
    lagrad = varde if isinstance(varde, dict) else {}
    html = signatur_modul.editorhtml(lagrad)
    galler = lagrad.get("galler") if lagrad.get("galler") in signatur_modul.GALLER else "alla"
    return {
        "aktiv": bool(html) and lagrad.get("aktiv") is not False,
        "html": html,
        "galler": galler,
        # En äldre fältsignatur visas omgjord; den sparas formaterad först när någon sparar.
        "fran_falt": bool(html) and not lagrad.get("html"),
    }


@router.get("/api/leads/signaturer")
async def hamta_signaturer(request: Request, tenant: dict = Depends(require_tenant)) -> dict:
    """Arbetsytans signatur och användarnas egna. En säljare ser bara sin egen."""
    installningar = await request.app.state.storage.get_agent_settings(tenant["tenant_id"], agent_type="leads")
    jag, far_andra = _rattigheter()
    egna_lagrade = installningar.get("signaturer") if isinstance(installningar.get("signaturer"), dict) else {}
    egna = {
        uid: _vy(v)
        for uid, v in egna_lagrade.items()
        if omfang.som_uuid(uid) and (far_andra or uid == jag)
    }
    return {
        "standard": _vy(installningar.get("signatur")),
        "egna": egna,
        "jag": jag,
        "far_andra": far_andra,
        **await _fotvy(request.app.state.storage, tenant["tenant_id"], installningar),
    }


async def _fotvy(storage: Any, tenant_id: str, installningar: dict) -> dict[str, Any]:
    """Foten som vyn läser den: texten som går ut (`fot`), Snajps fot som
    exempel (`fot_standard`, `fot_standard_funktion`) och det editorn behöver
    för att kunden ska kunna skriva sin egen (`fotredigering`). Underlaget
    läses en gång; varje fot byggs ur det med utskickets kod."""
    from ..agent.leads_tools import _fotunderlag, provfot_ur
    from ..leads import egen_fot as egen_fot_modul
    from ..leads.utskicksfot import egen_fot, provlank, standarddelar

    tom = {"sv": "", "en": ""}
    try:
        bas_url, underlag = await _fotunderlag(storage, tenant_id)
        _, ur_bruk = egen_fot_modul.gallande(
            installningar, foretagsnamn=underlag["foretagsnamn"], policy_url=underlag["policy_url"]
        )

        def fot(**val: Any) -> dict[str, str]:
            return {sprak: provfot_ur(bas_url, underlag, sprak=sprak, **val) for sprak in ("sv", "en")}

        fotter = {
            "fot": fot(),
            # Foten utan kundens egen: det förhandsvisningen visar när den egna stängs av.
            "fot_standard": fot(utan_egen=True),
            # Samma fot till en funktionsadress (info@): utan stycket om personuppgifter. Fotkortet
            # visar båda som exempel, med kundens egna uppgifter (Anton 2026-12-11).
            "fot_standard_funktion": fot(utan_egen=True, personlig=False),
            # Snajps fot till en namngiven person i sin hela form, med stycket om personuppgifter,
            # också när kunden har den korta foten: då är de två ovan lika, och utan den här
            # stod förklaringen "Varför behövs det här?" under ett exempel utan stycket
            # (Antons fråga 2026-12-12, Buddy i development).
            "fot_fullstandig": fot(fullstandig=True),
        }
    except Exception:  # noqa: BLE001 — foten får aldrig fälla signaturvyn
        logger.exception("Foten gick inte att bygga för %s", tenant_id)
        return {
            "fot": tom, "fot_standard": tom, "fot_standard_funktion": tom, "fot_fullstandig": tom,
            "fot_minimal": False, "fotredigering": None,
        }
    redigering = None
    if bas_url and underlag["foretagsnamn"]:
        redigering = {
            # Kundens sparade egna fot, också när den inte gäller just nu: fälten
            # visar den, så att kunden kan rätta den. None: kunden har ingen egen.
            "egen": egen_fot(installningar),
            # Skälet när den sparade foten inte gäller och Snajps fot går ut i
            # stället (egen_fot.gallande): "foretagsnamn", "policylank" eller "policytext".
            "egen_ur_bruk": ur_bruk,
            "standard": standarddelar(
                foretagsnamn=underlag["foretagsnamn"], orgnr=underlag["orgnr"], jag=underlag["jag"]
            ),
            "foretagsnamn": underlag["foretagsnamn"],
            "policy_url": underlag["policy_url"],
            # Avregistreringslänken i förhandsvisningen: provlänken, som inte avregistrerar någon.
            "provlank": provlank(bas_url),
        }
    return {
        **fotter,
        # Samma fot till alla adresser: kundens egen, eller den minimala.
        "fot_minimal": bool(underlag["egen"]) or minimalfot(installningar),
        "fotredigering": redigering,
    }


def _lagrad(body: SignaturBody, tidigare: Any) -> dict[str, Any]:
    """Värdet som sparas. Den formaterade signaturen ersätter fälten, men en
    tidigare e-post står kvar: provmejlet läser den som kundens egen adress."""
    ren = signatur_modul.normalisera({"html": body.html, "aktiv": True})
    if body.aktiv and not ren:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "signatur_tom",
                "message": "The signature needs at least one line of text.",
                "meddelande": "Signaturen behöver minst en rad text.",
            },
        )
    varde: dict[str, Any] = {"aktiv": body.aktiv, "html": ren["html"] if ren else "", "galler": body.galler}
    if isinstance(tidigare, dict) and tidigare.get("epost"):
        varde["epost"] = tidigare["epost"]
    return varde


async def _byt_i_utkast(storage: Any, tenant_id: str) -> int:
    """Den nya signaturen i alla osända utkast, granskade och köade (Anton
    2026-12-10). Ett fel här fäller aldrig sparningen: sändvägen byter
    signaturen igen i sändögonblicket."""
    try:
        return await signatur_modul.byt_i_utkast(storage, tenant_id)
    except Exception:  # noqa: BLE001
        logger.exception("Signaturen kunde inte bytas i utkasten för %s.", tenant_id)
        return 0


@router.put("/api/leads/signaturer/standard")
async def spara_standard(request: Request, body: SignaturBody, tenant: dict = Depends(require_tenant)) -> dict:
    _, far_andra = _rattigheter()
    if not far_andra:
        raise _nekad(
            "Bara arbetsytans ägare och admin kan ändra företagets signatur.",
            "Only the workspace owner and admins can change the company signature.",
        )
    storage = request.app.state.storage
    installningar = await storage.get_agent_settings(tenant["tenant_id"], agent_type="leads")
    varde = _lagrad(body, installningar.get("signatur"))
    await storage.satt_agent_installning(tenant["tenant_id"], agent_type="leads", nyckel="signatur", varde=varde)
    return {**_vy(varde), "utkast_uppdaterade": await _byt_i_utkast(storage, tenant["tenant_id"])}


async def _spara_fot(request: Request, tenant: dict, varde: dict | None, *, policy_url: str | None = None) -> dict:
    """Sparar kundens egen fot (eller tar bort den, `None`), policylänken när
    den skickats med, och bygger om foten i de osända utkasten, så att
    granskaren ser det som skickas. Allt prövas innan något skrivs: en fot som
    inte går att spara lämnar också länken orörd."""
    from ..leads import egen_fot as egen_fot_modul
    from ..leads import kunduppgifter

    _, far_andra = _rattigheter()
    if not far_andra:
        raise _nekad(
            "Bara arbetsytans ägare och admin kan ändra foten.",
            "Only the workspace owner and admins can change the footer.",
        )
    storage = request.app.state.storage
    tenant_id = tenant["tenant_id"]
    kund = await storage.get_tenant(tenant_id) or {}
    nuvarande = str(kund.get("policy_url") or "").strip()
    lank = nuvarande
    if policy_url is not None:
        # Samma regler som fältet under Företaget (leads/kunduppgifter.py): en
        # webbadress med domännamn, https:// läggs till när det saknas.
        try:
            lank = kunduppgifter.policy_url_ur(policy_url)
        except kunduppgifter.Faltfel as fel:
            raise HTTPException(
                status_code=422, detail={"code": "fot_policy_url", "message": fel.en, "meddelande": fel.sv}
            ) from fel
    if varde is not None:
        try:
            varde = egen_fot_modul.normalisera(
                varde,
                foretagsnamn=str(kund.get("juridiskt_namn") or kund.get("company_name") or kund.get("name") or "").strip(),
                policy_url=lank,
            )
        except egen_fot_modul.EgenFotFel as fel:
            raise HTTPException(
                status_code=422, detail={"code": f"fot_{fel.kod}", "message": fel.en, "meddelande": fel.sv}
            ) from fel
    if lank != nuvarande:
        await storage.spara_kunduppgifter(tenant_id, policy_url=lank)
        await storage.log_platform_event(
            level="info",
            source="kunduppgifter",
            message="Kunden ändrade sina uppgifter i utskicken: policy_url.",
            tenant_id=tenant_id,
        )
    # Nyckeln ordagrant (utskicksfot.FOT_EGEN): varje riktad skrivning har en konstant nyckel (test_apify).
    await storage.satt_agent_installning(tenant_id, agent_type="leads", nyckel="fot_egen", varde=varde)
    try:
        utkast = await egen_fot_modul.byt_i_utkast(storage, tenant_id)
    except Exception:  # noqa: BLE001 — sändvägen bygger om foten när utkastet godkänns
        logger.exception("Foten kunde inte bytas i utkasten för %s.", tenant_id)
        utkast = 0
    installningar = await storage.get_agent_settings(tenant_id, agent_type="leads")
    return {
        **await _fotvy(storage, tenant_id, installningar),
        "utkast_uppdaterade": utkast,
        "policy_url_andrad": lank != nuvarande,
    }


@router.put("/api/leads/signaturer/fot")
async def spara_fot(request: Request, body: FotBody, tenant: dict = Depends(require_tenant)) -> dict:
    """Foten under signaturen (Anton 2026-12-11): kundens egen fot (raderna och
    vad de två länkarna säger) och länken till kundens integritetspolicy.
    Länkarnas adresser sätter koden, så länkarna finns alltid kvar."""
    egen = body.model_dump(include={"text", "policytext", "avregistreringstext"}) if body.egen else None
    return await _spara_fot(request, tenant, egen, policy_url=body.policy_url)


@router.delete("/api/leads/signaturer/fot")
async def aterstall_fot(request: Request, tenant: dict = Depends(require_tenant)) -> dict:
    """Tillbaka till standardfoten."""
    return await _spara_fot(request, tenant, None)


@router.put("/api/leads/signaturer/anvandare/{anvandare_id}")
async def spara_egen(
    request: Request, anvandare_id: str, body: SignaturBody, tenant: dict = Depends(require_tenant)
) -> dict:
    kraev_uuid(anvandare_id, "Användaren")
    uid = omfang.som_uuid(anvandare_id)
    jag, far_andra = _rattigheter()
    if uid != jag and not far_andra:
        raise _nekad(
            "Du kan bara ändra din egen signatur. Ägaren eller en admin ändrar andras.",
            "You can only change your own signature. The owner or an admin changes others'.",
        )
    storage = request.app.state.storage
    installningar = await storage.get_agent_settings(tenant["tenant_id"], agent_type="leads")
    egna = dict(installningar.get("signaturer") or {}) if isinstance(installningar.get("signaturer"), dict) else {}
    varde = _lagrad(body, egna.get(uid))
    egna[uid] = varde
    await storage.satt_agent_installning(tenant["tenant_id"], agent_type="leads", nyckel="signaturer", varde=egna)
    return {**_vy(varde), "utkast_uppdaterade": await _byt_i_utkast(storage, tenant["tenant_id"])}


@router.post("/api/leads/signaturer/filer")
async def ladda_upp(request: Request, body: FilBody, tenant: dict = Depends(require_tenant)) -> dict:
    """En bild eller fil till signaturen. Svarar med adressen som editorn lägger in."""
    mime = body.mime.strip().lower()
    if mime not in FILTYPER:
        raise HTTPException(
            status_code=415,
            detail={
                "code": "signatur_filtyp",
                "message": "That file type cannot be used. Images (PNG, JPG, GIF, WebP), PDF and Office files work.",
                "meddelande": "Den filtypen går inte att använda. Bilder (PNG, JPG, GIF, WebP), PDF och Office-filer fungerar.",
            },
        )
    try:
        data = base64.b64decode(body.data, validate=True)
    except (binascii.Error, ValueError) as fel:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "signatur_olasbar",
                "message": "The file could not be read.",
                "meddelande": "Filen gick inte att läsa.",
            },
        ) from fel
    if not data or len(data) > MAX_FIL:
        raise HTTPException(
            status_code=413,
            detail={
                "code": "signatur_for_stor",
                "message": "The file is larger than 5 MB.",
                "meddelande": "Filen är större än 5 MB.",
            },
        )
    if mime in _MAGI and not data.startswith(_MAGI[mime]):
        raise HTTPException(
            status_code=415,
            detail={
                "code": "signatur_falsk_bild",
                "message": "The file is not the image it claims to be.",
                "meddelande": "Filen är inte den bild den säger sig vara.",
            },
        )
    storage = request.app.state.storage
    antal, byte = await storage.rakna_signaturfiler(tenant["tenant_id"])
    if antal >= MAX_FILER_PER_KUND or byte + len(data) > MAX_BYTE_PER_KUND:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "signatur_tak",
                "message": "Your workspace has reached its limit for signature files.",
                "meddelande": "Arbetsytan har nått taket för signaturfiler.",
            },
        )
    filnamn = " ".join(body.filnamn.replace("/", " ").replace("\\", " ").split())[:200] or "fil"
    rad = await storage.spara_signaturfil(tenant["tenant_id"], filnamn=filnamn, mime=mime, data=data)
    return {**rad, "url": f"/epost/signatur/{rad['id']}", "bild": mime in BILDTYPER}


@router.post("/api/leads/signaturer/prov", dependencies=[Depends(testlage.sparr)])
async def skicka_prov(
    request: Request,
    body: ProvBody,
    tenant: dict = Depends(require_tenant),
    x_snajp_egen_adress: str | None = Header(default=None),
) -> dict:
    """Ett testmejl med signaturen i editorn (också osparad) till användarens
    egen inloggningsadress, från kundens avsändare. Adressen sätts av webbens
    server ur sessionen (app/api/snajp-support/leads/signaturer/prov/route.ts)
    och litas bara på med ett användaromfång, som bara servern kan sätta."""
    from ..leads.provmejl import ProvmejlFel, skicka_signaturprov
    from ..leads.send_provider import get_send_provider

    if omfang.begaran() is None or not x_snajp_egen_adress:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "signatur_prov_adress",
                "message": "The test email only goes to the signed-in user's own address.",
                "meddelande": "Testmejlet går bara till den inloggades egen adress.",
            },
        )
    try:
        return await skicka_signaturprov(
            request.app.state.storage,
            tenant["tenant_id"],
            get_send_provider(),
            till=x_snajp_egen_adress,
            signatur={"html": body.html, "galler": body.galler},
            sprak=body.sprak,
        )
    except ProvmejlFel as fel:
        raise HTTPException(status_code=fel.status, detail=fel.text) from fel


@router.get("/api/publik/signaturfil/{fil_id}")
async def publik_fil(request: Request, fil_id: str) -> Response:
    """Bilden eller filen, utan nyckel: mottagarens mejlklient hämtar den.
    Id:t är ett slumpat uuid; ingen lista finns att läsa."""
    if not omfang.som_uuid(fil_id):
        raise HTTPException(status_code=404, detail="Hittades inte.")
    fil = await request.app.state.storage.hamta_signaturfil(fil_id)
    if not fil:
        raise HTTPException(status_code=404, detail="Hittades inte.")
    bild = fil["mime"] in BILDTYPER
    namn = fil["filnamn"].encode("ascii", "replace").decode().replace('"', "")
    return Response(
        content=fil["data"],
        media_type=fil["mime"],
        headers={
            # En fil byts aldrig: en ny uppladdning får ett nytt id.
            "Cache-Control": "public, max-age=31536000, immutable",
            "Content-Disposition": f'{"inline" if bild else "attachment"}; filename="{namn}"',
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; sandbox",
        },
    )

