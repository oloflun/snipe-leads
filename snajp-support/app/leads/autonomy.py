"""Hur långt leads-agenten får gå utan en människa.

EN regel, TVÅ anropsplatser: `leads_tools.queue_outreach_draft` när utkastet
skrivs, och `scheduler.process_due_item` när det är dags att skicka. Att låta
båda resonera var för sig hade betytt två ställen som kan glida isär — och den
glidningen syns först när ett mejl gått iväg.

Nivåerna, i stigande ordning:

| Nivå            | Vad agenten får göra                                    |
|-----------------|---------------------------------------------------------|
| `draft`         | Researchar och skriver. Inget lämnar huset utan att en  |
|   **(default)** | människa tryckt skicka.                                  |
| `first_contact` | Skickar första mejlet självt. Uppföljning och möte      |
|                 | kräver människa.                                         |
| `meeting`       | Får driva tråden till bokat möte.                        |

Default är `draft` för varje ny kund. Ett fel blir då ett dåligt utkast, inte
ett skickat mejl till en riktig mottagare — och skillnaden mellan de två är
skillnaden mellan en intern miss och ett brev till någons vd.

`meeting` kräver att `handoff.py` kopplas in, vilket ännu inte skett i
produktion. Nivån går att välja, men se `MEETING_REQUIRES_HANDOFF` nedan.

Svaren i ett samtal har en egen regel bredvid `allowed_action`:
`motesutskick_action` (planen 2026-12-04, del G1). Den anropas från
`svar._skriv_svarsutkast`, där `force_review` avgörs, och från
`scheduler.process_due_item` före utskicket.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

Autonomy = Literal["draft", "first_contact", "meeting", "auto_send"]
Action = Literal["queue", "send", "hold"]

DEFAULT_AUTONOMY: Autonomy = "draft"
LEVELS: tuple[Autonomy, ...] = ("draft", "first_contact", "meeting", "auto_send")

#: Vad som gäller för svaren i ett samtal på `meeting` (planen 2026-12-04,
#: del G1):
#:
#: - Uppföljningarna (trådar utan svar) går ut självt på `meeting` sedan
#:   2026-12-04, med eller utan brytaren.
#: - Brytaren AV (standard, `MOTESBRYTARE` under `moten` i leads-
#:   inställningarna): varje svar i ett samtal granskas av en människa
#:   (`force_review`), som före del G.
#: - Brytaren PÅ men ingen kopplad kalender hos mötesvärden: samma sak, allt
#:   granskas. Nivån faller tillbaka på utkast.
#: - Brytaren PÅ och kopplad kalender: de fyra utkastslagen i `MOTESLOGISTIK`
#:   (två eller tre lediga tider, bekräftelsen med inbjudan, svaret vid en
#:   ombokning, bekräftelsen av en avbokning) går ut utan granskning när inget
#:   hinder finns (`motesutskick_action`, hindren i leads/motesautomatik.py).
#:   Allt annat granskas.
#:
#: Konstanten står kvar som True: svar på frågor och invändningar (del G2)
#: lämnas alltid till en människa, och route_handoff har fortfarande ingen
#: produktionsanropare.
MEETING_REQUIRES_HANDOFF = True

#: Brytaren per arbetsyta, under `moten` i leads-inställningarna. Avstängd som
#: standard och utan yta för kunden: plattformsadmin slår på den.
MOTESBRYTARE = "iris_bokar_sjalv"

#: Utkastslagen som får gå utan granskning på `meeting` med brytaren på och
#: kopplad kalender (del G1 punkt 1). Inget annat.
MOTESLOGISTIK: tuple[str, ...] = ("forslag", "bekraftelse", "ombokning", "avbokning")

#: Fler automatiska mejl än så i samma tråd, utan att en människa sett den,
#: går till en människa (del G1 punkt 5).
TAK_AUTOMATISKA_MEJL = 3


class UnknownAutonomyError(ValueError):
    pass


def normalize(value: object) -> Autonomy:
    """Okänt eller saknat värde blir `draft`.

    Fail-closed: en trasig konfiguration ska ge FÄRRE befogenheter, aldrig
    fler. Det motsatta valet gör ett skrivfel i en jsonb-nyckel till ett
    utskickat mejl.
    """
    if isinstance(value, str) and value in LEVELS:
        return value  # type: ignore[return-value]
    return DEFAULT_AUTONOMY


def allowed_action(autonomy: object, sequence_index: int) -> Action:
    """Vad som får hända med meddelande nr `sequence_index` i en tråd.

    `queue` = skriv utkastet och lämna det för granskning.
    `send`  = agenten får skicka självt.
    `hold`  = stanna, en människa måste ta över.

    sequence_index är nollindexerat: 0 är första kontakten.
    """
    level = normalize(autonomy)

    if sequence_index < 0:
        raise UnknownAutonomyError(f"sequence_index kan inte vara negativt: {sequence_index}")

    if level == "draft":
        # Inget lämnar huset. Även uppföljningar köas för granskning — en kund
        # som valt draft har inte valt "draft utom när det är tredje mejlet".
        return "queue"

    if level == "first_contact":
        return "send" if sequence_index == 0 else "queue"

    if level == "auto_send":
        # Enda nivån där även uppföljningar går ut självt. Den är omöjlig att
        # SÄTTA utan att `kan_aktivera_auto_send` godkänt — se den funktionen.
        # Att den ändå tolkas här, och inte antas vara giltig, är avsiktligt:
        # en rad som redan ligger i databasen har inte passerat någon grind.
        return "send"

    # meeting: Iris driver tråden mot ett bokat möte, och uppföljningarna går
    # ut självt (Anton 2026-12-04: "uppföljningarna sker automatisk som
    # tidigare"). Uppföljningar skrivs bara för trådar UTAN svar
    # (follow_up_generator), och ett utkast skrivet före ett svar stoppas i
    # scheduler (skrivet_fore_svaret). Svar i ett levande samtal köas alltid
    # med force_review (app/leads/svar.py) och når aldrig den här regeln som
    # ett ogranskat utskick, utom möteslogistiken som `motesutskick_action`
    # släpper (se MEETING_REQUIRES_HANDOFF).
    return "send"


# -- Möteslogistiken på `meeting` (del G1) ------------------------------------


@dataclass(frozen=True)
class Motesbeslut:
    """`send` = utkastet får gå utan granskning, `queue` = en människa
    granskar. `skal` är alla skäl till granskning, i ordning."""

    action: Action
    skal: tuple[str, ...]

    @property
    def skickas(self) -> bool:
        return self.action == "send"


def motesutskick_action(
    autonomy: object,
    *,
    brytare: object,
    kalender_kopplad: bool,
    slag: str | None,
    hinder: Iterable[str] = (),
) -> Motesbeslut:
    """Får ett svarsutkast i ett samtal gå utan granskning?

    Bara när ALLT stämmer: nivån är `meeting`, arbetsytans brytare är på
    (exakt True, fail-closed som `normalize`), mötesvärdens kalender är
    kopplad, utkastet är ett av de fyra slagen i `MOTESLOGISTIK`, och inget
    hinder finns (frågor, pris, extra deltagare, spärrarna, taket per tråd:
    de samlas i leads/motesautomatik.py). Annars granskas det, som före G1."""
    skal: list[str] = []
    if normalize(autonomy) != "meeting":
        skal.append("niva")
    if brytare is not True:
        skal.append("brytare_av")
    if not kalender_kopplad:
        skal.append("ingen_kalender")
    if slag not in MOTESLOGISTIK:
        skal.append("annat_utkast")
    skal.extend(h for h in hinder if h)
    unika = tuple(dict.fromkeys(skal))
    return Motesbeslut("queue" if unika else "send", unika)


# -- Grinden framför auto_send ----------------------------------------------


@dataclass(frozen=True)
class Aktiveringsbeslut:
    tillaten: bool
    hinder: tuple[str, ...]


def kan_aktivera_auto_send(
    *,
    icp_ar_ifyllt: bool,
    business_context_ar_ifyllt: bool,
    avsandare: str | None,
) -> Aktiveringsbeslut:
    """Får den här tenanten sättas till `auto_send`?

    Tre förutsättningar, och alla tre är samma fråga i olika form: vet vi
    tillräckligt för att ett mejl som går ut UTAN mänsklig granskning ska bli
    rätt?

    * **ICP** — utan urvalskriterier vet agenten inte vem som ska kontaktas,
      och "alla" är svaret som gör produkten till skräppost.
    * **Produktbeskrivning** — utan `business_contexts` skriver modellen
      generisk AI-text om ett erbjudande den gissat sig till. Se
      `MissingBusinessContextError` i leads_agent.
    * **Avsändare** — adressen kundens mejl går från (app/leads/avsandare.py,
      Inställningar › Mejl). Utan gjort mejlval eller utan en klar avsändare
      stoppas varje utskick ändå (INV-AVS-001), och ett läge som skickar av
      sig självt ska inte gå att slå på mot en spärr. Till 2026-12-05 lästes
      det oskrivna fältet `sender_domain`, så grinden släppte aldrig igenom.

    Returnerar HINDER, inte bara ett nej. En kund som får "det går inte" utan
    att veta vad som saknas hör av sig till oss i stället för att fylla i
    fältet.
    """
    hinder: list[str] = []
    if not icp_ar_ifyllt:
        hinder.append(
            "Målgruppen (ICP) är tom. Utan urvalskriterier finns ingen gräns för "
            "vilka bolag agenten kontaktar."
        )
    if not business_context_ar_ifyllt:
        hinder.append(
            "Produktbeskrivningen saknas. Ett utskick grundat på en tom "
            "produktbeskrivning blir generisk AI-text."
        )
    if not (avsandare or "").strip():
        hinder.append(
            "Ingen avsändare är klar. Välj hur ni skickar under Inställningar › Mejl."
        )
    return Aktiveringsbeslut(tillaten=not hinder, hinder=tuple(hinder))


def describe(autonomy: object, *, motesbrytare: object = False, kalender_kopplad: bool = False) -> str:
    """Raden som står bredvid valet i UI:t. Kunden ska kunna välja utan att
    fråga oss vad orden betyder.

    `meeting` säger vad som faktiskt gäller för svaren (del G1 punkt 7): med
    brytaren av är texten densamma som före G1; med brytaren på säger den
    rakt ut om mötets logistik går själv eller, utan kopplad kalender, väntar
    på kunden."""
    level = normalize(autonomy)
    if motesbrytare is not True:
        svarstext = " Svar i ett samtal väntar fortfarande på dig." if MEETING_REQUIRES_HANDOFF else ""
    elif kalender_kopplad:
        svarstext = (
            " Mötets logistik skickar agenten också själv från mötesvärdens kalender: lediga tider, "
            "bekräftelsen med inbjudan, ombokning och avbokning. Andra svar i ett samtal, och allt "
            "som tar upp frågor, pris, avtal eller fler deltagare, väntar på dig."
        )
    else:
        svarstext = (
            " Mötesvärdens kalender är inte kopplad, så också mötets logistik väntar på dig som "
            "utkast, liksom alla andra svar i ett samtal."
        )
    return {
        "draft": "Agenten researchar och skriver. Ingenting skickas förrän du tryckt skicka.",
        "first_contact": "Agenten skickar första mejlet självt. Uppföljningar väntar på dig.",
        "meeting": (
            "Agenten får driva samtalet till ett bokat möte och skickar "
            "uppföljningar självt."
            + svarstext
        ),
        "auto_send": (
            "Agenten skickar självt, även uppföljningar. Kräver ifylld målgrupp, "
            "produktbeskrivning och egen avsändardomän — och de tre första "
            "utskicken granskas ändå manuellt."
        ),
    }[level]
