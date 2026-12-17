"""Sändvägen för supportsvar — godkända utkast och autosvar.

Fram till 2026-08-28 fanns ingen: `drafts.py` satte mejlets status till `sent`
och loggade "Utskick simulerat", och kunden såg "skickat" på ett svar som
aldrig lämnade databasen. Den här modulen är den enda platsen som får avgöra
om ett supportsvar faktiskt skickas, och dess kontrakt är att ALDRIG låta
"skickat" vara en lögn:

  * Skickas mejlet på riktigt returneras en notering som säger det.
  * Skickas det inte (simulering, torrkörning, testmejl) returneras en
    notering som säger DET — statusflödet får fortsätta, för i de lägena är
    simuleringen avsiktlig och känd.
  * MISSLYCKAS en riktig sändning kastas `SandningsFel`, och anroparen får
    inte sätta någon status alls. Godkännandevägen översätter till 502;
    autosvarsvägen faller ned till ett vanligt utkast i granskningskön.

## Varför testmejl aldrig skickas

"Hämta testmail" skriver ärenden med påhittade men VERKLIGA adresser
(anna.lindqvist@mail.se — mail.se är en riktig domän). Raderna är märkta
`provider='mock'` av connectorn, och den märkningen är spärren: ett godkänt
testärende övar granskningsflödet, det mejlar inte en främling.

## Avsändaridentiteten

Samma globala konto som leads-utskicken (SMTP_* i config, ETT konto i v1).
Det betyder att svaret INTE kommer från tenantens egen supportadress — tråden
i kundens mejlklient bryts. Det är en känd v1-begränsning, dokumenterad i
stället för gömd: per-tenant-avsändare kräver credentials som inte är
modellerade än (samma Del F-lucka som send_provider.py beskriver).

Undantaget är `skicka_kundsvar` (uppgift 4.4): hjälpens svar till en kund som
mejlat Snajps support går alltid från Snajps supportadress
(`SNAJP_SUPPORTADRESS`), och bara till adressen som den står i registret.

## Varför spärrlistan INTE kontrolleras här — medvetet, inte glömt

Supportsvar går inte genom send_guard och kontrolleras inte mot
`suppressions`. Det är rätt utfall: ett supportsvar är ett svar på
mottagarens EGEN inkommande fråga, inte marknadsföring, och en kund som
avregistrerat sig från en tenants kallmejl ska fortfarande få svar när den
själv mejlar supporten — att vägra svara vore det felaktiga utfallet.
Spärrlistan gäller kalla utskick, och de har sin enda väg genom
`leads/scheduler.py` + `send_guard`. Flytta inte in en suppressionskontroll
hit utan att läsa det här stycket igen (dokumenterat 2026-09-20 efter
granskningsfynd: valet var rätt men stod ingenstans).
"""

from __future__ import annotations

import logging
from typing import Any

from ..leads.send_provider import SendProvider, get_send_provider

logger = logging.getLogger("snajp-support.sender")

#: Noteringarna som hamnar i beslutsloggen. Konstanter för att tester och
#: läsare ska kunna skilja lägena åt utan att tolka fritext.
NOT_SIMULERAT = "Utskick simulerat — ingen SMTP-konfiguration i den här miljön."
NOT_TESTMEJL = "Testmejl (provider=mock) — skickas aldrig till mottagaradressen."
NOT_MOTTAGARE_SAKNAS = "Mejlraden saknar avsändaradress — inget kunde skickas."


class SandningsFel(RuntimeError):
    """En RIKTIG sändning misslyckades. Anroparen får inte markera något som
    skickat — det är hela skillnaden mot noteringarna ovan."""


class BegransadMottagare(SandningsFel):
    """Mottagaren har begärt begränsning av behandlingen (art. 18): inget
    skickas, och det är ett beslut, inte ett leveransfel."""


class TestlageSparr(SandningsFel):
    """Kunden är i testläge (app/testlage.py): inget skickas. Ett beslut,
    inte ett leveransfel."""


class MottagareInteRegistrerad(SandningsFel):
    """Kundsvaret (uppgift 4.4) har ingen registrerad adress att gå till: inget
    skickas. Ett beslut, inte ett leveransfel."""


class SupportadressSaknas(SandningsFel):
    """`SNAJP_SUPPORTADRESS` är tom eller ingen adress: kundsvaret har ingen
    avsändare, och inget faller tillbaka på en annan."""


def _svarsheaders(email: dict[str, Any]) -> dict[str, str] | None:
    """In-Reply-To/References för ett svar, eller None när inget original-id finns.

    `provider_message_id` är mejlets eget Message-ID när det kom via IMAP
    (<...@...>); mock och API-ingest kan bära syntetiska id:n ("imap-3",
    "mock-1") och de får ALDRIG skickas som header — en ogiltig References
    är värre för trådningen än ingen alls. Utan de här headrarna hamnade
    varje svar som en NY tråd i kundens mejlklient, trots "Re:" i ämnet.
    """
    original = (email.get("provider_message_id") or "").strip()
    if original.startswith("<") and original.endswith(">") and "@" in original:
        return {"In-Reply-To": original, "References": original}
    return None


async def _vagra_begransad(storage: Any, tenant_id: str, mottagare: str) -> None:
    """Begränsad behandling (GDPR art. 18, migration 124) i sändningsögonblicket.

    Processorn stoppar AI:n när mejlet kommer in, men ett utkast eller autosvar
    som skapats före spärren gick förut ut när det godkändes (Codex-granskningen
    2026-11-19). Här prövas spärren igen, precis före sändningen, för varje
    supportsvar. Går listan inte att läsa skickas inget (fail closed)."""
    try:
        begransad = mottagare.casefold() in await storage.list_begransade(tenant_id)
    except Exception as fel:  # noqa: BLE001
        logger.exception("Kunde inte läsa behandlingsbegränsningarna för %s", tenant_id)
        raise SandningsFel(
            "Svaret skickades inte: listan över begränsad behandling gick inte att läsa. Försök igen om en stund."
        ) from fel
    if begransad:
        raise BegransadMottagare(
            "Svaret skickades inte: mottagaren har begärt begränsning av behandlingen (GDPR art. 18)."
        )


async def _vagra_testlage(storage: Any, tenant_id: str) -> None:
    """Testläget (app/testlage.py): en kund i testläge skickar inga svar per mejl."""
    from .. import testlage

    try:
        i_testlage = await testlage.ar_testlage(storage, tenant_id)
    except Exception as fel:  # noqa: BLE001 — läget går inte att avgöra: inget skickas
        logger.exception("Testläget för %s gick inte att läsa", tenant_id)
        raise SandningsFel(
            "Svaret skickades inte: kunduppgifterna gick inte att läsa. Försök igen om en stund."
        ) from fel
    if i_testlage:
        raise TestlageSparr(testlage.detalj()["message"])


async def _vagra_spegel(storage: Any) -> None:
    """En miljö med spegelmarkör (development speglar produktionen) skickar inga kundsvar:
    registret där är mains riktiga användare. Som de andra utskicken i en spegel
    (svarsmottagning, kundnotiser, kalendern). Går markören inte att läsa skickas inget."""
    try:
        spegel = await storage.spegel_info()
    except Exception as fel:  # noqa: BLE001 — miljön går inte att avgöra: inget skickas
        logger.exception("Spegelmarkören gick inte att läsa för kundsvaret")
        raise SandningsFel(
            "Svaret skickades inte: miljön gick inte att avgöra. Försök igen om en stund."
        ) from fel
    if spegel:
        raise SandningsFel(
            "Svaret skickades inte: miljön speglar produktionen och skickar inga svar. Utskicket provas i main."
        )


#: Reservämnet när kundens mejl saknade ämne, per svarsspråk (planen
#: 2026-12-04, del D).
_RESERVAMNE = {"sv": "Re: ert ärende", "en": "Re: your enquiry"}


def _svarsamne(amne: str | None, sprak: str | None = "sv") -> str:
    text = (amne or "").strip()
    if not text:
        return _RESERVAMNE["en" if sprak == "en" else "sv"]
    # Ett "Re: Re: Re:" ser maskinellt ut; ett enda prefix räcker.
    return text if text.lower().startswith("re:") else f"Re: {text}"


async def skicka_supportsvar(
    email: dict[str, Any] | None,
    *, content: str, tenant_id: str | None = None, storage: Any = None,
    provider: SendProvider | None = None,
    sprak: str | None = None,
) -> str:
    """Skicka ett supportsvar till mejlets avsändare, om det ska skickas.

    Returnerar noteringen för beslutsloggen. Kastar `SandningsFel` enbart när
    en riktig sändning försöktes och misslyckades.

    `sprak` är svarets språk och väljer reservämnet. Utan det (ett godkänt
    utkast) avgörs det på svarstexten med chattens ordkontroll: tydlig
    engelska ger engelska, allt annat svenska.
    """
    provider = provider or get_send_provider()

    if email is None or not (email.get("from_email") or "").strip():
        # Ingen mottagare är inte ett sändfel — det är en rad som inte GÅR att
        # svara på per mejl. Godkännandet ska ändå kunna slutföras (svaret
        # ligger i konversationen), men loggen ska säga sanningen.
        logger.warning("Supportsvar utan mottagaradress — inget skickas.")
        return NOT_MOTTAGARE_SAKNAS

    if (email.get("provider") or "") == "mock":
        return NOT_TESTMEJL

    # Testläget (app/testlage.py): en kund i testläge skickar inga svar per
    # mejl, varken godkända eller automatiska. Fallet är ett SandningsFel, så
    # att autosvaret blir ett utkast i granskningskön och ett godkännande
    # står kvar oskickat.
    if tenant_id and storage:
        await _vagra_testlage(storage, tenant_id)

    if not provider.levererar:
        return NOT_SIMULERAT

    mottagare = str(email["from_email"]).strip()
    if tenant_id and storage:
        await _vagra_begransad(storage, tenant_id, mottagare)
    if sprak is None:
        from ..agent.support_regler import tydlig_engelska

        sprak = "en" if tydlig_engelska(content) else "sv"
    amne = _svarsamne(email.get("subject"), sprak)
    from_email = from_name = reply_to = None
    fallback = ""
    if tenant_id and storage:
        from ..sending_domains import get_config
        cfg = await get_config(storage, tenant_id)
        if cfg and cfg.get("status") == "verified":
            from_email = f"{cfg['from_local_part']}@{cfg['sending_domain']}"
            from_name, reply_to = cfg.get("from_name") or "", cfg.get("reply_to")
        elif cfg:
            fallback = f" Tenant-domänen {cfg.get('sending_domain')} är {cfg.get('status')}; synlig fallback användes."
    try:
        import inspect
        params = inspect.signature(provider.send).parameters
        har_kwargs = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
        extra: dict[str, Any] = {}
        if "from_email" in params or har_kwargs:
            extra.update(
                from_email=from_email, from_name=from_name, reply_to=reply_to,
                tags=[{"name": "tenant_id", "value": tenant_id}] if tenant_id else None,
            )
        # Trådning: svaret bär originalets Message-ID så kundens mejlklient
        # lägger det i samma konversation. Skickas bara till providers som
        # tar emot parametern — samma mjuka kontrakt som from_email ovan.
        if "headers" in params or har_kwargs:
            extra["headers"] = _svarsheaders(email)
        # Samma svar på samma mejl skickas en gång (K5, 2026-11-09): ett
        # dubbelklick på Godkänn, eller ett omtag efter att webbens proxy
        # gett upp, bar förut ut svaret två gånger. Texten ingår i nyckeln,
        # så ett ÄNDRAT svar på samma mejl är ett nytt utskick.
        if ("idempotensnyckel" in params or har_kwargs) and email.get("id"):
            import hashlib

            avtryck = hashlib.sha256(content.encode("utf-8")).hexdigest()[:16]
            extra["idempotensnyckel"] = f"svar-{email['id']}-{avtryck}"
        message_id = await provider.send(to=mottagare, subject=amne, body=content, **extra)
    except Exception as fel:
        # Loggen får detaljerna; anroparen får ett svenskt besked utan
        # serverns interna feltext (den kan bära adresser och kontonamn).
        logger.exception("Supportsvar till %s kunde inte skickas.", mottagare)
        raise SandningsFel(
            "Svaret kunde inte skickas — ingenting har markerats som skickat. "
            "Försök igen om en stund."
        ) from fel

    if tenant_id and storage:
        # Svaret gick över Resend/SMTP och passerade aldrig kundens eget
        # konto — kopian är det som gör att det syns i kundens "Skickat".
        # Efter sändningen med flit: kopiera_till_skickat kastar aldrig och
        # får aldrig påverka noteringen eller statusflödet.
        from . import skickatkopia

        await skickatkopia.kopiera_till_skickat(
            storage, tenant_id, till=mottagare, amne=amne, brodtext=content,
            fran=from_email or "",
            fran_namn=from_name or getattr(provider, "avsandarnamn", "") or "",
        )

    kanal = "Resend" if provider.__class__.__name__ == "ResendMailer" else "SMTP"
    identitet = from_email or "global avsändare"
    id_del = f" Resend-id: {message_id}." if message_id else ""
    return f"Skickat till {mottagare} via {kanal} från {identitet}.{id_del}{fallback}"


def supportadress() -> tuple[str, str] | None:
    """Snajps supportadress ur inställningen `SNAJP_SUPPORTADRESS`: (namn, adress),
    eller None när värdet är tomt eller inte en ensam mejladress."""
    from email.utils import parseaddr

    from ..config import get_settings
    from ..storage.base import anvandaradress

    varde = (get_settings().snajp_supportadress or "").strip()
    if not varde or any(tecken in varde for tecken in "\r\n\x00"):
        return None
    namn, adress = parseaddr(varde)
    adress = adress.strip()
    if anvandaradress(adress) is None:
        return None
    return namn.strip(), adress


async def skicka_kundsvar(
    storage: Any,
    email: dict[str, Any],
    *, user_id: str, tenant_id: str, content: str,
    provider: SendProvider | None = None,
    sprak: str | None = None,
) -> str:
    """Hjälpens svar till en kund som mejlat Snajps support (uppgift 4.4, bron i
    `kundmejl.py`).

    Svaret går bara till adressen som den står i registret: avsändaren slås upp
    igen här (`anvandare_for_adress`), och träffen måste vara användaren svaret
    gäller (`user_id`). Mejlets egna rader (Reply-To, adresser i texten, From
    som det skrevs) blir aldrig mottagare. Avsändaren och svarsadressen är Snajps
    supportadress ur inställningen, aldrig en adress i koden, och en provider som
    inte kan sätta avsändaren får inget att skicka.

    `tenant_id` är Snajps eget konto, vars inkorg mejlet kom till: spärren för
    begränsad behandling, testläget och kopian till Skickat gäller det.

    Kontraktet är `skicka_supportsvar`s: en notering för beslutsloggen, och
    `SandningsFel` (eller en underklass) när inget skickades och någon behöver
    veta det."""
    provider = provider or get_send_provider()

    if (email.get("provider") or "") == "mock":
        return NOT_TESTMEJL

    try:
        anvandare = await storage.anvandare_for_adress(str(email.get("from_email") or ""))
    except Exception as fel:  # noqa: BLE001 — registret går inte att läsa: inget skickas
        logger.exception("Registret gick inte att läsa för kundsvaret på mejlet %s", email.get("id"))
        raise SandningsFel(
            "Svaret skickades inte: registret gick inte att läsa. Försök igen om en stund."
        ) from fel
    from ..storage.base import anvandaradress

    registrerad = str((anvandare or {}).get("email") or "").strip()
    if not anvandare or str(anvandare.get("user_id")) != str(user_id) or anvandaradress(registrerad) is None:
        raise MottagareInteRegistrerad(
            "Svaret skickades inte: avsändaren är inte användarens registrerade adress."
        )

    avsandare = supportadress()
    if avsandare is None:
        raise SupportadressSaknas(
            "Svaret skickades inte: Snajps supportadress (SNAJP_SUPPORTADRESS) är inte inställd."
        )
    fran_namn, fran = avsandare

    await _vagra_testlage(storage, tenant_id)
    await _vagra_spegel(storage)

    if not provider.levererar:
        return NOT_SIMULERAT

    await _vagra_begransad(storage, tenant_id, registrerad)
    if sprak is None:
        from ..agent.support_regler import tydlig_engelska

        sprak = "en" if tydlig_engelska(content) else "sv"
    amne = _svarsamne(email.get("subject"), sprak)

    import hashlib
    import inspect

    params = inspect.signature(provider.send).parameters
    har_kwargs = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
    if not har_kwargs and not {"from_email", "from_name", "reply_to"} <= set(params):
        # Utan avsändaren hade svaret gått från den globala adressen: hellre inget.
        raise SandningsFel("Svaret skickades inte: sändvägen kan inte sätta Snajps supportadress.")
    extra: dict[str, Any] = {"from_email": fran, "from_name": fran_namn, "reply_to": fran}
    if "tags" in params or har_kwargs:
        extra["tags"] = [{"name": "tenant_id", "value": tenant_id}]
    if "headers" in params or har_kwargs:
        extra["headers"] = _svarsheaders(email)
    if ("idempotensnyckel" in params or har_kwargs) and email.get("id"):
        avtryck = hashlib.sha256(content.encode("utf-8")).hexdigest()[:16]
        extra["idempotensnyckel"] = f"kundsvar-{email['id']}-{avtryck}"
    try:
        message_id = await provider.send(to=registrerad, subject=amne, body=content, **extra)
    except Exception as fel:
        logger.exception("Kundsvaret på mejlet %s kunde inte skickas.", email.get("id"))
        raise SandningsFel(
            "Svaret kunde inte skickas — ingenting har markerats som skickat. Försök igen om en stund."
        ) from fel

    from . import skickatkopia

    await skickatkopia.kopiera_till_skickat(
        storage, tenant_id, till=registrerad, amne=amne, brodtext=content, fran=fran, fran_namn=fran_namn,
    )
    kanal = "Resend" if provider.__class__.__name__ == "ResendMailer" else "SMTP"
    id_del = f" Resend-id: {message_id}." if message_id else ""
    return f"Skickat till {registrerad} via {kanal} från {fran}.{id_del}"


__all__ = [
    "NOT_MOTTAGARE_SAKNAS",
    "NOT_SIMULERAT",
    "NOT_TESTMEJL",
    "MottagareInteRegistrerad",
    "SandningsFel",
    "SupportadressSaknas",
    "skicka_kundsvar",
    "skicka_supportsvar",
    "supportadress",
]
