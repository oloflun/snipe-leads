"""Mejlsignaturen i Iris utgående leads-mejl — byggd i KOD, aldrig av modellen.

## Varför den här filen finns

Signaturen är tenantens avsändaridentitet i mejlet — namn, titel, telefon
och logotyp. Precis som utskicksfoten (`utskicksfot.py`) får den inte bero
på att modellen råkar komma ihåg den: den läggs på av kod vid KÖNINGEN, så
att den text en människa granskar i dashboarden är exakt den text som
skickas. Konfigurationen bor i `agent_configs.settings["signatur"]`
(leads-agenten) och sätts via PUT /api/leads/config.

## Text och HTML

Sändvägen är ren text i grunden, och textversionen av signaturen är den som
ligger i `send_queue.body` och granskas. Logotypen går inte att uttrycka i
text — den finns bara i HTML-delen, som `bygg_html` renderar deterministiskt
ur SAMMA brödtext i sändögonblicket (multipart/alternative: mottagare med
HTML-klient ser loggan, textklienter ser exakt granskningstexten). HTML-delen
är alltså en presentation av den granskade texten plus logotypen — aldrig
annan text, aldrig modellskriven.

## Ordningen vid köningen

textkvalitet -> signatur -> lagstadgad fot. Signaturen läggs på EFTER
kvalitetskontrollen (den är kodens egen text och ska inte LLM-korras) och
FÖRE foten (foten är alltid sist i mejlet, se utskicksfot.py).
"""

from __future__ import annotations

import html as _html
import re
from typing import Any

from .utskicksfot import AVREGISTRERA, AVREGISTRERA_EN, AVREGISTRERA_JAG, AVREGISTRERA_JAG_EN

#: Fälten i settings["signatur"], i den ordning textblocket renderar dem.
#: `verksamhet` (2026-11-23) är raden under titeln, "Snajp | AI för leads och
#: kundtjänst", så att blocket kan stå som i avsändarens egen Gmail-signatur:
#: namn, titel, verksamhet, telefon, e-post.
_TEXTFALT = ("namn", "titel", "verksamhet", "telefon", "epost")
_PLATSFALT = ("ort", "webb")

#: Samma mönster som `leads_agent._DANGLING_SIGN_OFF`. Duplicerat med flit —
#: leads_agent importerar paket som i sin tur når hit, och en import åt andra
#: hållet hade knutit ihop agentmodulen med köningsvägen. Faller mönstren
#: isär fångas det av tests/leads/test_signatur.py.
_HANGANDE_HALSNING = re.compile(
    r"(?:med\s+vänliga\s+hälsningar|vänliga\s+hälsningar|hälsningar|mvh|bästa\s+hälsningar)\s*,\s*$",
    re.IGNORECASE,
)


def normalisera(val: Any) -> dict[str, str] | None:
    """Ett användbart signaturvärde, eller None.

    None betyder "ingen signatur": fältet saknas, är avstängt (`aktiv: false`)
    eller saknar namn — ett signaturblock utan namn är inte en signatur.
    Alla värden strippas och klipps; en signatur är korta rader, och ett
    inklistrat stycke på tusen tecken i telefonfältet ska inte nå ett mejl.
    """
    if not isinstance(val, dict):
        return None
    if val.get("aktiv") is False:
        return None
    galler = val.get("galler") if val.get("galler") in GALLER else None
    if val.get("html"):
        # Den formaterade signaturen (Inställningar › Mejl › Signatur): HTML:en
        # saneras och textversionen byggs ur den. Namnraden är textens första
        # rad, som `med_signatur` och `_foraldrat_start` känner igen blocket på.
        from .signatur_html import sanera, som_text

        ren_html = sanera(str(val["html"]))
        text = som_text(ren_html)
        if ren_html and text.strip():
            forsta = next(r for r in text.split("\n") if r.strip())
            rik = {"html": ren_html, "text": text, "namn": forsta[:200]}
            epost = " ".join(str(val.get("epost") or "").split())
            if epost:
                rik["epost"] = epost[:200]
            if galler:
                rik["galler"] = galler
            return rik
        return None
    ren: dict[str, str] = {}
    for falt in (*_TEXTFALT, *_PLATSFALT, "bolag", "logotyp_url"):
        text = str(val.get(falt) or "").strip()
        # En rad per fält: radbrytningar i ett fält hade förskjutit blocket
        # som bygg_html letar efter i brödtexten.
        text = " ".join(text.split())
        if text:
            ren[falt] = text[:200]
    if not ren.get("namn"):
        return None
    # Logotypen bäddas in i mejl hos mottagare — bara https duger. Ett http-
    # eller relativt värde tappas tyst hellre än att ge en trasig bild.
    url = ren.get("logotyp_url", "")
    if url and not url.startswith("https://"):
        ren.pop("logotyp_url", None)
    if galler:
        ren["galler"] = galler
    return ren


#: Vilka mejl signaturen läggs under (Inställningar › Mejl › Signatur):
#: alla, bara nya utskick (trådens första mejl) eller bara uppföljningar.
GALLER = ("alla", "nya", "uppfoljningar")


def galler_for(sig: dict[str, str] | None, *, uppfoljning: bool) -> bool:
    """Gäller signaturen ett nytt utskick (`uppfoljning=False`) eller en uppföljning?"""
    if not sig:
        return False
    galler = sig.get("galler") or "alla"
    if galler == "nya":
        return not uppfoljning
    if galler == "uppfoljningar":
        return uppfoljning
    return True


def lasad_till_foretaget(tenant_id: object) -> bool:
    """Snajps eget konto med en fast avsändare (`avsandare.plattformens_egen`):
    varje mejl bär då företagets signatur, avsändarens, vem som än är ansvarig
    för leadet (Anton 2026-12-10: alla mejl från sebastian@snajp.se med hans
    signatur, även de Anton skapar och godkänner)."""
    if tenant_id is None:
        return False
    from .avsandare import plattformens_egen

    return plattformens_egen(tenant_id) is not None


def valj(
    installningar: dict[str, Any] | None,
    *,
    anvandare: str | None = None,
    uppfoljning: bool | None = None,
    tenant_id: str | None = None,
) -> dict[str, str] | None:
    """Signaturen ett mejl ska bära, eller None.

    Leadets ansvariga användare (`prospects.ansvarig_anvandare`) går före:
    har hen en egen, påslagen signatur under `settings["signaturer"][id]`
    gäller den, annars arbetsytans (`settings["signatur"]`). Med
    `uppfoljning` satt prövas också signaturens val av nya utskick eller
    uppföljningar; utan det (visning, delning av ett utkast) väljs bara vems.
    """
    s = installningar if isinstance(installningar, dict) else {}
    sig = None
    if lasad_till_foretaget(tenant_id):
        anvandare = None
    egna = s.get("signaturer")
    if anvandare and isinstance(egna, dict):
        sig = normalisera(egna.get(str(anvandare)))
    if sig is None:
        sig = normalisera(s.get("signatur"))
    if sig is not None and uppfoljning is not None and not galler_for(sig, uppfoljning=uppfoljning):
        return None
    return sig


def for_trad(
    installningar: dict[str, Any] | None,
    *,
    prospekt: dict[str, Any] | None = None,
    trad: dict[str, Any] | None = None,
    uppfoljning: bool | None = None,
    tenant_id: str | None = None,
) -> dict[str, str] | None:
    """`valj` för ett mejl i en tråd: den ansvariga ur leadet, och om mejlet
    är en uppföljning ur tråden (ett mejl har redan gått ut) när inget anges.
    `tenant_id`: kunden, för Snajps eget konto (`lasad_till_foretaget`)."""
    if uppfoljning is None and trad is not None:
        uppfoljning = int(trad.get("outbound_sent_count") or 0) > 0
    anvandare = (prospekt or {}).get("ansvarig_anvandare")
    return valj(installningar, anvandare=str(anvandare) if anvandare else None, uppfoljning=uppfoljning, tenant_id=tenant_id)


def _persongrupp(sig: dict[str, str]) -> str:
    """Signaturens första grupp (namn, titel, telefon, e-post): det som känner
    igen en föråldrad signatur vars plats- eller bolagsrad ändrats. För den
    formaterade signaturen: textens första stycke."""
    if sig.get("html"):
        return sig.get("text", "").split("\n\n", 1)[0]
    return "\n".join(sig[f] for f in _TEXTFALT if sig.get(f))


def _foraldrat_start(text: str, sig: dict[str, str]) -> int:
    """Var ett FÖRÅLDRAT signaturblock börjar i texten, eller -1.

    Först persongruppen ordagrant (samma person, annan plats- eller
    bolagsrad). Sedan namnraden: när titeln, verksamhetsraden eller adressen
    bytts (2026-11-23: "Snajp Support | AI för leads och kundtjänst" blev
    "Grundare & VD") stämmer persongruppen inte längre, och blocket lämnades
    då som rå text medan `med_signatur` la en andra signatur efter det. En
    rad som är exakt avsändarens namn, följd av två till tolv korta rader fram
    till foten eller textens slut, är ett signaturblock och ingen brödtext."""
    pg = _persongrupp(sig)
    if pg and (i := text.find(pg)) >= 0:
        return i
    namn = sig.get("namn") or ""
    if not namn:
        return -1
    fot = text.find(_FOTSTART)
    slut = fot if fot >= 0 else len(text)
    traffar = list(re.finditer(rf"(?:^|\n){re.escape(namn)}[ \t]*(?=\n|$)", text[:slut]))
    if not traffar:
        return -1
    start = traffar[-1].start() + (1 if text[traffar[-1].start()] == "\n" else 0)
    kvar = text[start:slut]
    # En fot från före avgränsaren "--" (utkast köade i oktober 2026) börjar
    # med en lång rad direkt efter blocket. Blocket slutar där, men bara om
    # resten verkligen är en fot; annars är det brödtext och inget block.
    # Tre utkast i main bar BÅDE den gamla foten och en ny efter "--": då
    # byts blocket och den gamla foten försvinner med det, fram till "--".
    k = _prosastart(kvar)
    if k >= 0:
        if not _SER_UT_SOM_FOT.search(kvar[k:]):
            return -1
        kvar = kvar[:k]
    rader = [r for r in kvar.split("\n") if r.strip()]
    if 2 <= len(rader) <= 12 and all(len(r) <= 90 for r in rader):
        return start
    return -1


#: Längsta raden i ett signaturblock. Längre är löpande text.
_LANGSTA_SIGNATURRAD = 90

#: Det som känner igen en lagstadgad fot utan avgränsare.
_SER_UT_SOM_FOT = re.compile(
    # Koden skiftlägeskänslig, som guarden (granskningen 2026-12-06): `/a/OmOssOchVaraTjan`
    # är en vanlig länk, inte en fot.
    r"/avregistrera/|unsubscribe|personuppgift|/a/(?-i:[a-z2-7]{16})\b|/a/(?-i:[0-9a-f]{32})\b", re.IGNORECASE
)


def _prosastart(text: str) -> int:
    """Var den första raden som är för lång för ett signaturblock börjar, eller -1."""
    pos = 0
    for rad in text.split("\n"):
        if len(rad) > _LANGSTA_SIGNATURRAD:
            return pos
        pos += len(rad) + 1
    return -1


def _foraldrat_slut(text: str, start: int) -> int:
    """Var det föråldrade blocket som börjar på `start` slutar: vid fotens
    avgränsare, annars vid en fot utan avgränsare, annars vid textens slut."""
    j = text.find(_FOTSTART, start)
    if j >= 0:
        return j
    k = _prosastart(text[start:])
    return start + k if k >= 0 else len(text)


def bygg_signaturtext(sig: dict[str, str]) -> str:
    """Textversionen — den som köas, granskas och skickas som textdel.

    Tre grupper med blankrad emellan: person (namn/titel/telefon/epost),
    plats (ort/webb), bolag. Logotypen finns inte här; den hör HTML-delen
    till (se modulens docstring).
    """
    if sig.get("html"):
        # Den formaterade signaturen bär sin textversion färdig (signatur_html.som_text).
        return sig.get("text", "")
    grupper: list[str] = []
    person = [sig[f] for f in _TEXTFALT if sig.get(f)]
    if person:
        grupper.append("\n".join(person))
    plats = [sig[f] for f in _PLATSFALT if sig.get(f)]
    if plats:
        grupper.append("\n".join(plats))
    if sig.get("bolag"):
        grupper.append(sig["bolag"])
    return "\n\n".join(grupper)


def med_signatur(brodtext: str, sig: dict[str, str], *, halsning: str | None = None) -> str:
    """Lägger på signaturen om den saknas. Idempotent.

    En uppföljning kan vara byggd ur ett tidigare mejl som redan bär
    signaturen — kontrollen görs på namnraden följd av titel-/telefonraden,
    det minsta som är unikt för blocket (namnet ensamt kan modellen ha
    skrivit själv i hälsningsfrasen).

    Slutar brödtexten med en hängande hälsningsfras ("Med vänliga
    hälsningar,") fullbordar signaturens namnrad den direkt, utan blankrad —
    samma defekt som `leads_agent.sign_off` lagar, och signaturen ska inte
    återinföra den med ett namn två rader ned.
    """
    text = bygg_signaturtext(sig)
    if not text:
        return brodtext
    rader = text.split("\n")
    nyckel = "\n".join(rader[:2]) if len(rader) > 1 else rader[0]
    if nyckel in brodtext:
        return brodtext
    stripped = brodtext.rstrip()
    if _HANGANDE_HALSNING.search(stripped):
        return f"{stripped}\n{text}"
    # Slutar brödtexten redan med avsändarnamnet (sign_off satte dit det, eller
    # modellen skrev det) ersätter signaturens namnrad den raden — annars hade
    # mejlet slutat "…hälsningar,\nSebastian\n\nSebastian Bergman\n…".
    sista = stripped.rsplit("\n", 1)[-1].strip()
    if sista and (sista == sig["namn"] or sig["namn"].startswith(f"{sista} ")):
        stripped = stripped[: len(stripped) - len(stripped.rsplit("\n", 1)[-1])].rstrip()
        return f"{stripped}\n{text}"
    if _AVSLUTNING.search(stripped):
        return f"{stripped}\n{text}"
    # "Vänliga hälsningar,\nSnajp": sign_off satte arbetsytans namn efter
    # modellens hälsningsfras, och signaturen fick en hälsningsfras till
    # ovanför personens namn (4 av 6 utkast i development 2026-10-09). En
    # kort namnrad direkt efter hälsningsfrasen ersätts av signaturen.
    fore, _, namnrad = stripped.rpartition("\n")
    namnrad = namnrad.strip()
    if fore and _AVSLUTNING.search(fore.rstrip()) and 0 < len(namnrad) <= 40 and not namnrad.endswith((".", "?", "!", ":")):
        return f"{fore.rstrip()}\n{text}"
    # Ingen avslutning alls: mejlet gick rakt från uppmaningen till namnet
    # (uppmätt 2026-10-07 i 16 av 16 utkast i development). Hälsningsfrasen
    # läggs på i kod, på mejlets språk.
    if halsning:
        return f"{stripped}\n\n{halsning}\n{text}"
    return f"{stripped}\n\n{text}"


#: En avslutande hälsningsrad, med eller utan komma, svensk eller engelsk.
#: Lösare än _HANGANDE_HALSNING (som speglar leads_agent och måste hållas lik).
_AVSLUTNING = re.compile(
    r"\n[ \t]*(?:(?:med\s+)?(?:vänliga|bästa|varma)\s+hälsningar|hälsningar|mvh|vänligen|"
    # "[ \t]*(?:[,!.][ \t]*)?" och inte "[ \t]*[,!.]?[ \t]*": två blankstegsled
    # i rad gav kvadratisk tid på en lång rad (kodskanningen 2026-11-17).
    r"best\s+regards|kind\s+regards|regards|best\s+wishes|best|cheers)[ \t]*(?:[,!.][ \t]*)?$",
    re.IGNORECASE,
)

#: Hälsningsfrasen per språk när brödtexten saknar en (`med_signatur`).
HALSNING = {"sv": "Vänliga hälsningar,", "en": "Best regards,"}


#: Första raden i den lagstadgade foten (utskicksfot.bygg_fot). Duplicerad
#: hellre än importerad, av samma skäl som _HANGANDE_HALSNING ovan.
_FOTSTART = "\n--\n"


def dela_utkast(body: str, sig: dict[str, str] | None) -> tuple[str, str]:
    """(brödtext, svans) — svansen är kodens egen text sist i mejlet:
    signaturblocket och/eller den lagstadgade foten.

    Granskningsvyn låter människan och AI-knapparna (Förbättra, Kortare …)
    arbeta på brödtexten och bara den. Förut låg hela mejlet i textrutan, och
    en omskrivning kunde stryka eller skriva om signaturen — då hittade
    `bygg_html` inte blocket och mejlet gick ut utan logga — eller foten,
    som send_guard sedan stoppade utskicket på.
    """
    text = body or ""
    kandidater: list[int] = []
    sigtext = bygg_signaturtext(sig) if sig else ""
    if sigtext and (i := text.find(sigtext)) >= 0:
        kandidater.append(i)
    elif sig and (i := _foraldrat_start(text, sig)) >= 0:
        # En föråldrad signatur (samma person, annan bolagsrad, ort eller
        # titel): hör till svansen, så att sla_ihop kan byta den (Anton
        # 2026-10-12: "Snajp AB" → "Snajp Sverige" i 77 köade utkast).
        kandidater.append(i)
    if (i := text.find(_FOTSTART)) >= 0:
        kandidater.append(i + 1)
    if not kandidater:
        return text.rstrip(), ""
    start = min(kandidater)
    return text[:start].rstrip(), text[start:].strip("\n")


def sla_ihop(
    brodtext: str, svans: str, sig: dict[str, str] | None, *, halsning: str | None = None
) -> str:
    """Inversen av `dela_utkast`: den redigerade brödtexten plus den
    oförändrade svansen. Börjar svansen med signaturen går skarven genom
    `med_signatur`, som fullbordar en hängande hälsningsfras och stryker ett
    avsändarnamn som omskrivningen själv skrev sist."""
    brodtext = (brodtext or "").rstrip()
    if not svans:
        return brodtext
    sigtext = bygg_signaturtext(sig) if sig else ""
    if sig and sigtext and not svans.startswith(sigtext):
        if _foraldrat_start(svans, sig) == 0:
            # Föråldrad signatur: byt ut den mot den aktuella, fram till foten.
            j = svans.find(_FOTSTART)
            if j >= 0:
                svans = sigtext + svans[j:]
            else:
                # Fot utan avgränsare: den står kvar efter den nya signaturen
                # (förut hamnade signaturen efter foten, och den gamla stod kvar).
                rest = svans[_foraldrat_slut(svans, 0) :].strip("\n")
                svans = sigtext + (f"\n\n{rest}" if rest else "")
    if sigtext and svans.startswith(sigtext):
        resten = svans[len(sigtext) :]
        return med_signatur(brodtext, sig, halsning=halsning).rstrip() + resten  # type: ignore[arg-type]
    return f"{brodtext}\n\n{svans}"


def halsning_i(installningar: dict[str, Any] | None, trad: dict[str, Any] | None) -> str:
    """Hälsningsfrasen i trådens nästa mejl. I svar och uppföljningar kundens
    val (svarston, 2026-12-13), annars det första mejlets. Alla vägar som
    sätter signaturen läser den här, så att frasen inte byts på vägen ut."""
    from .svarston import halsning_for

    sprak = "en" if (trad or {}).get("language_state") == "en_confirmed" else "sv"
    return halsning_for(installningar, trad) or HALSNING[sprak]


def med_aktuell_signatur(body: str, sig: dict[str, str] | None, *, halsning: str | None = None) -> str:
    """Texten med den AKTUELLA signaturen: en föråldrad byts (samma byte som
    sla_ihop gör — Anton 2026-10-12, "Snajp AB" → "Snajp Sverige"), en saknad
    läggs på före foten. Idempotent, och utan signatur returneras texten
    oförändrad.

    Sändvägen (_fot_vid_godkannande) och provmejlet gick förut via
    med_signatur_fore_fot ensam, som känner igen blocket på namn- och
    titelraden och lät ett föråldrat block stå kvar — då hittade bygg_html
    inte blocket och mottagaren fick signaturen som rå text med loggan ensam
    längst ner (Sebbe 2026-10-12, skärmbilderna)."""
    if not sig:
        return body or ""
    brodtext, svans = dela_utkast(body or "", sig)
    ny = sla_ihop(brodtext, svans, sig, halsning=halsning)
    ny = med_signatur_fore_fot(ny, sig, halsning=halsning)
    # En tom rad mellan signaturen och foten: bytet lämnade "--" direkt under
    # sista signaturraden, och textklienter visade dem som ett block.
    i = ny.find(_FOTSTART)
    if i > 0 and not ny[:i].endswith("\n"):
        ny = f"{ny[:i]}\n{ny[i:]}"
    return ny


async def byt_i_utkast(storage: Any, tenant_id: str) -> int:
    """Den aktuella signaturen i varje osänt utkast hos kunden, granskade och
    köade (schemalagda) lika: Anton 2026-12-10, "om Henrik uppdaterar
    signaturen innan utkasten gått iväg, även om de är schemalagda, måste den
    bytas ut i alla. Det gäller alla kunder, även oss."

    Samma val som sändvägen (`for_trad`: ansvarig användares egen, annars
    företagets; Snajps konto alltid företagets) och samma byte
    (`med_aktuell_signatur`), så att det granskaren ser nu är det som skickas.
    Sändvägen gör bytet igen i sändögonblicket (scheduler._fot_vid_godkannande),
    så ett utkast som skrivs under svepet får också rätt signatur. Returnerar
    hur många utkast som ändrades."""
    installningar = await storage.get_agent_settings(tenant_id, agent_type="leads")
    andrade: list[tuple[str, str]] = []
    for utkast in await storage.osanda_utkast(tenant_id):
        sig = for_trad(
            installningar,
            prospekt={"ansvarig_anvandare": utkast.get("ansvarig_anvandare")},
            trad={"outbound_sent_count": utkast.get("outbound_sent_count")},
            tenant_id=tenant_id,
        )
        if not sig:
            continue
        fore = utkast.get("body") or ""
        ny = med_aktuell_signatur(fore, sig, halsning=halsning_i(installningar, utkast))
        if ny != fore:
            andrade.append((str(utkast["message_id"]), ny))
    await storage.skriv_utkasttexter(tenant_id, andrade)
    return len(andrade)


def med_signatur_fore_fot(body: str, sig: dict[str, str], *, halsning: str | None = None) -> str:
    """Signaturen på ett redan skrivet utkast, före en eventuell lagstadgad fot.

    Utkast köade innan tenanten satte sin signatur saknar blocket (Sebbe
    2026-10-09: "alla mail måste ha signaturen"). `med_signatur` lägger det
    sist i texten, vilket hade hamnat efter foten; här delas texten vid
    fotens början och signaturen går in före den. Idempotent."""
    text = body or ""
    i = text.find(_FOTSTART)
    if i < 0:
        return med_signatur(text, sig, halsning=halsning)
    huvud, fot = text[:i], text[i + 1 :]
    ny = med_signatur(huvud, sig, halsning=halsning)
    if ny == huvud:
        return text
    return f"{ny.rstrip()}\n\n{fot}"


def _radbryt_till_html(text: str) -> str:
    """Escapad text med <br> — stycken hålls ihop, inget tolkas som markup."""
    stycken = _html.escape(text).split("\n\n")
    return "".join(
        f'<p style="margin:0 0 1em 0;">{stycke.replace(chr(10), "<br>")}</p>'
        for stycke in stycken
        if stycke.strip()
    )


_FOTLANK = re.compile(r"^(?P<fore>.*?)(?::\s*)?(?P<url>https?://\S+)\s*$")

#: Avregistreringsraden (utskicksfot.AVREGISTRERA, P3). I HTML-delen är hela
#: frågan länken, utan frågetecken och utan "Klicka här" (Anton 2026-12-10:
#: "som det ser ut i mailet från oss"). Textdelen behåller raden ordagrant.
_LANKORD = re.compile(r"^(?P<fraga>.*?)\?\s+(?:Klicka här|Click here)$")
#: Bara Snajps egna rader förkortas så. En länktext kunden själv skrivit
#: (utskicksfot.FOT_EGEN) står ordagrant, också när den slutar på "Klicka här":
#: det kunden skrev är det mottagaren ska se (Anton 2026-12-11).
_STANDARDRADER = frozenset({AVREGISTRERA, AVREGISTRERA_EN, AVREGISTRERA_JAG, AVREGISTRERA_JAG_EN})

#: "org.nr" läses av mejlprogrammen som en webbadress (toppdomänen .nr) och
#: blir en blå länk (Buddy 2026-12-10). Ett nollbrett mellanslag efter punkten
#: bryter igenkänningen utan att synas. Bara i HTML-delen: textdelen är det
#: guarden läser, och den rörs inte.
_ORGNR = re.compile(r"\borg\.nr\b", re.IGNORECASE)


def _utan_autolank(html_text: str) -> str:
    return _ORGNR.sub(lambda m: m.group(0)[:4] + "&#8203;" + m.group(0)[4:], html_text)


def _fot_html(fot: str) -> str:
    """Den lagstadgade foten i HTML-delen: finstilt och grå, med länktext i
    stället för rå adress (Anton 2026-11-23: GDPR-blocket var lika långt som
    mejlet). Samma ord som textdelen; bara adresserna blir länkar, "…: URL"
    blir en länk på raden själv. Textdelen bär alltid hela adressen."""
    rader: list[str] = []
    for rad in fot.strip("\n").split("\n"):
        m = _FOTLANK.match(rad)
        if m and m.group("fore").strip() and m.group("fore").strip() != "--":
            url = _html.escape(m.group("url"), quote=True)
            fore = m.group("fore").strip()
            ord_ = _LANKORD.match(fore) if fore in _STANDARDRADER else None
            if ord_:
                rader.append(
                    f'<a href="{url}" style="color:#8a8a8a;">{_html.escape(ord_.group("fraga").strip())}</a>'
                )
            else:
                rader.append(f'<a href="{url}" style="color:#8a8a8a;">{_html.escape(fore)}</a>')
        elif rad.strip() == "--":
            continue
        else:
            rader.append(_utan_autolank(_html.escape(rad)))
    inre = "<br>".join(r for r in rader if r.strip())
    return (
        '<div style="margin-top:2em;color:#8a8a8a;font-size:11px;line-height:1.5;'
        f'font-family:Arial,Helvetica,sans-serif;">{inre}</div>'
    )


def _logotyp_img(sig: dict[str, str]) -> str:
    return (
        f'<img src="{_html.escape(sig["logotyp_url"], quote=True)}" alt="{_html.escape(sig.get("bolag") or sig["namn"])}"'
        ' width="120" style="display:block;width:120px;height:auto;border:0;margin:12px 0;">'
    )


def _logotyp_html(sig: dict[str, str]) -> str:
    """Bara loggan, för ett mejl där signaturblocket inte står ordagrant."""
    return f'<div style="margin:1.5em 0 0 0;">{_logotyp_img(sig)}</div>'


def _signatur_html(sig: dict[str, str]) -> str:
    """Signaturblocket med logotypen infogad mellan persongruppen och platsen
    — samma position som i tenantens egen Gmail-signatur. Inline-styles och
    en enkel div-struktur: mejlklienter stödjer varken <style>-block eller
    externa ark."""
    if sig.get("html"):
        # Den formaterade signaturen, redan sanerad i `normalisera`. Våra egna
        # bilder och filer får webbens absoluta adress först här.
        from ..config import get_settings
        from .signatur_html import absoluta_adresser

        inre_html = absoluta_adresser(sig["html"], get_settings().publik_bas_url)
        return (
            '<div style="font-family:Arial,Helvetica,sans-serif;font-size:13px;'
            f'line-height:1.5;color:#1a1a1a;margin:1.5em 0 0 0;">{inre_html}</div>'
        )
    rad = '<div style="margin:0;">{}</div>'
    fet = '<div style="margin:0;font-weight:bold;">{}</div>'
    lank = 'style="color:#1a1a1a;"'
    delar: list[str] = []
    person: list[str] = []
    for falt in _TEXTFALT:
        if not sig.get(falt):
            continue
        varde = _html.escape(sig[falt])
        if falt in ("namn", "titel"):
            # Namn och titel i fetstil, som i avsändarens egen signatur.
            person.append(fet.format(varde))
        elif falt == "epost" and "@" in sig[falt]:
            person.append(rad.format(f'<a href="mailto:{_html.escape(sig[falt], quote=True)}" {lank}>{varde}</a>'))
        else:
            person.append(rad.format(varde))
    if person:
        delar.append("".join(person))
    if sig.get("logotyp_url"):
        delar.append(_logotyp_img(sig))
    plats: list[str] = []
    if sig.get("ort"):
        plats.append(fet.format(_html.escape(sig["ort"])))
    if sig.get("webb"):
        webb = _html.escape(sig["webb"])
        href = sig["webb"] if sig["webb"].startswith("http") else f"https://{sig['webb']}"
        plats.append(
            f'<div style="margin:0;"><a href="{_html.escape(href, quote=True)}" style="color:#1a1a1a;">{webb}</a></div>'
        )
    if plats:
        delar.append("".join(plats))
    if sig.get("bolag"):
        delar.append(rad.format(_html.escape(sig["bolag"])))
    inre = '<div style="height:12px;line-height:12px;">&nbsp;</div>'.join(delar)
    return (
        '<div style="font-family:Arial,Helvetica,sans-serif;font-size:13px;'
        f'line-height:1.5;color:#1a1a1a;margin:1.5em 0 0 0;">{inre}</div>'
    )


def bygg_html(brodtext: str, sig: dict[str, str] | None) -> str:
    """HTML-delen av mejlet, renderad ur den GRANSKADE texten.

    Textblocket som `med_signatur` la dit byts mot HTML-signaturen (med
    logotyp); texten före och efter (brödtext respektive lagstadgad fot)
    escapas och radbryts, ingenting annat. Står ett FÖRÅLDRAT block i texten
    (samma person, annan bolags- eller platsrad — signaturen ändrad efter
    köningen) renderas den aktuella signaturen i dess ställe: samma byte som
    `sla_ihop` gör i texten (Anton 2026-10-12), så att mottagaren aldrig ser
    signaturen som rå text med loggan ensam längst ner (Sebbe 2026-10-12,
    skärmbilderna). Finns inte heller persongruppen renderas texten som den
    är och bara loggan läggs till, före en eventuell fot (Sebbe 2026-10-09:
    loggan ska med i varje mejl). Ingen annan text som inte granskats.

    Foten sätts ALLTID finstilt med länktext (`_fot_html`), också när mejlet
    saknar signatur eller blocket inte står i texten (Anton 2026-12-11: foten
    som rå text med nakna adresser såg stökig ut). `sig` får därför vara None.
    """
    sig = sig or {}
    text = bygg_signaturtext(sig) if sig else ""
    index = brodtext.find(text) if text else -1
    slut = index + len(text) if index >= 0 else -1
    if index < 0 and (i := _foraldrat_start(brodtext, sig)) >= 0:
        # Föråldrat block: från persongruppen (eller namnraden) fram till
        # foten (eller textens slut) ERSÄTTS av den aktuella signaturen.
        index = i
        slut = _foraldrat_slut(brodtext, i)
    if index < 0:
        # Blocket finns inte ordagrant (signaturen ändrades efter köningen,
        # texten skrevs före den, eller mejlet går utan signatur). Texten
        # renderas oförändrad; loggan läggs till när signaturen har en
        # (Sebbe 2026-10-09: loggan ska med i varje mejl), före foten. Foten
        # är mejlets sista block: därför den sista "--"-raden.
        fotstart = brodtext.rfind(_FOTSTART)
        fore = brodtext if fotstart < 0 else brodtext[:fotstart]
        efter = "" if fotstart < 0 else brodtext[fotstart + 1 :]
        kropp = _radbryt_till_html(fore.rstrip())
        if sig.get("logotyp_url"):
            kropp += _logotyp_html(sig)
        if efter.strip():
            kropp += _fot_html(efter)
    else:
        fore = brodtext[:index].rstrip()
        efter = brodtext[slut:].strip("\n")
        kropp = _radbryt_till_html(fore) + _signatur_html(sig)
        if efter.strip():
            kropp += _fot_html(efter)
    return (
        '<!doctype html><html><body style="margin:0;padding:0;background:#ffffff;">'
        '<div style="font-family:Arial,Helvetica,sans-serif;font-size:14px;'
        f'line-height:1.6;color:#1a1a1a;max-width:600px;padding:16px;">{kropp}</div>'
        "</body></html>"
    )


def editorhtml(varde: Any) -> str:
    """Signaturen som editorn (Inställningar › Mejl › Signatur) ska börja med.

    Det sparade värdet läses också när signaturen är avstängd, så att den
    kommer tillbaka när den slås på. En formaterad signatur ges som den är
    sparad (sanerad). En äldre fältsignatur (namn, titel, telefon …) görs om
    till samma rader som mejlet visade, så att ingen behöver skriva om sin.
    """
    if not isinstance(varde, dict):
        return ""
    if varde.get("html"):
        from .signatur_html import sanera

        return sanera(str(varde["html"]))
    sig = normalisera({**varde, "aktiv": True})
    if not sig:
        return ""
    rad = "<div>{}</div>"
    fet = "<div><b>{}</b></div>"
    delar: list[str] = []
    for falt in _TEXTFALT:
        if not sig.get(falt):
            continue
        v = _html.escape(sig[falt])
        if falt in ("namn", "titel"):
            delar.append(fet.format(v))
        elif falt == "epost" and "@" in sig[falt]:
            delar.append(rad.format(f'<a href="mailto:{_html.escape(sig[falt], quote=True)}">{v}</a>'))
        else:
            delar.append(rad.format(v))
    if sig.get("logotyp_url"):
        alt = _html.escape(sig.get("bolag") or sig["namn"], quote=True)
        delar.append(f'<div><img src="{_html.escape(sig["logotyp_url"], quote=True)}" alt="{alt}" width="120"></div>')
    plats: list[str] = []
    if sig.get("ort"):
        plats.append(fet.format(_html.escape(sig["ort"])))
    if sig.get("webb"):
        href = sig["webb"] if sig["webb"].startswith("http") else f"https://{sig['webb']}"
        plats.append(rad.format(f'<a href="{_html.escape(href, quote=True)}">{_html.escape(sig["webb"])}</a>'))
    if plats:
        delar.append("<div><br></div>" + "".join(plats))
    if sig.get("bolag"):
        delar.append("<div><br></div>" + rad.format(_html.escape(sig["bolag"])))
    from .signatur_html import sanera

    return sanera("".join(delar))


async def for_trad_id(
    storage: Any,
    tenant_id: str,
    thread_id: str | None,
    installningar: dict[str, Any] | None,
    *,
    trad: dict[str, Any] | None = None,
    prospekt: dict[str, Any] | None = None,
) -> dict[str, str] | None:
    """`for_trad` när bara trådens id finns. Läser tråden och leadet bara när
    svaret beror på dem: utan användarsignaturer och med arbetsytans signatur
    på alla mejl är svaret detsamma för varje tråd, och då läses ingenting."""
    s = installningar if isinstance(installningar, dict) else {}
    egna = s.get("signaturer") if isinstance(s.get("signaturer"), dict) else {}
    if lasad_till_foretaget(tenant_id):
        egna = {}
    standard = normalisera(s.get("signatur"))
    if not egna and (standard is None or (standard.get("galler") or "alla") == "alla"):
        return standard
    if trad is None and thread_id:
        trad = await storage.get_outreach_thread(tenant_id, str(thread_id)) or {}
    trad = trad or {}
    if prospekt is None and egna and trad.get("prospect_id"):
        prospekt = await storage.get_prospect(tenant_id, str(trad["prospect_id"])) or {}
    return for_trad(s, prospekt=prospekt, trad=trad, tenant_id=tenant_id)
