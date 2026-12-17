"""Dirigenten: vanlig kod som driver ärendet mellan lägena (planen 2026-12-04, del L9).

Ingen modell fattar ett beslut här. Dirigenten läser motparternas utfall i fast form
(``motparter.py``), prövar ändringen med grinden (``grind.py``, med
ärendets råa text som bara dirigenten har), och flyttar varvet ett steg i
tillståndsmaskinen (``tillstand.py``). Ingen agents ord räcker för att släppa
något: grinden prövar ändringsfilen hos köraren, och ändringen publiceras först när
granskaren sagt ja till exakt den kontrollsumma grinden prövade, med bilder som täcker
vyerna dirigenten själv räknat ur filen (planen 2026-12-13, uppgift 1.4).
Kontrollsumman prövas igen när publiceringen startas. Ihopslagningen startas först när
huvudrepots kontroller är gröna och förhandsmiljön svarar.

Publiceringen och ihopslagningen är arbetsflöden i körar-repot, och dirigenten läser
körningen innan den startar något (`GitHub.publiceringens_lage`, `ihopslagningens_lage`): en
körning som pågår får vänta, en som slutat med fel eskaleras direkt (`publiceringen_foll`
respektive `mergen_foll`), och bara när ingen körning finns startas en. Ingen ny start varje
runda.

En ändring i backendens profil slås aldrig ihop här (uppgift 5.3). Efter förhandsvisningen
står varvet i `vantar_manniska`: kunden ser Rättning pågår, plattformsadmin får ett mejl och en
rad med länken i panelen Kodande agenten. Dirigenten läser ändringsbegäran varje runda. Slår en
människa ihop den går varvet vidare som efter en vanlig ihopslagning; stänger hon den tar en
människa ärendet med överlämningskortet. Grinden sparar profilen den prövade med, så att en
backendändring väntar också om brytaren slås av mitt i varvet.

Kunskapsfilen (uppgift 5.5, `kunskap.py`). Med `KA_KUNSKAP_PA` på prövas en kunskapsfil bredvid
rättningen i sin egen grind när rättningen gått igenom sin, och publiceras efter granskarens ja
som en egen ändringsbegäran som alltid väntar på en människa. Dess läge står för sig på varvet,
så att rättningen aldrig väntar på den, och den läses varje runda, också när ärendet stängts.

Skuggläget (uppgift 6.1, `KA_SKUGGA`). Med brytaren på skapas varje nytt varv i skuggläget
(`skugga` på varvet, satt när varvet skapas). Ett sådant varv går till och med granskarens utslag:
underlaget, kodningen, grinden och granskningen körs som vanligt. Granskarens ja leder till
slutläget `skuggad`, och ingenting publiceras (`_publicera` vägrar också ett skuggat varv).
Dirigenten skriver aldrig kundens status eller en händelse på ärendet för ett skuggat varv, och
ingen människa aviseras. Sorteringen skapar inget systemärende och ställer ingen kontrollfråga i
skuggläget. Kunskapsfilen prövas inte och publiceras aldrig. Det som skulle ha publicerats sparas
på varvet som koder och tal (`skuggans_utfall`): utfallet, profilen, antal filer och rader, vyerna,
bilderna och om en människa hade behövt slå ihop. Ett skuggat varv räknas inte mot kundens tak
för dygnet och aldrig av räknaren (uppgift 5.4). Kostnaden är verklig och räknas mot månadens
tak, och en körning som dör räknas mot säkringen som annars.

Slutkontrollen i kundens vy (uppgift 8.1b, `granskare/slutkontroll.py`). Med `GRANSKARE_PA` på
går en rättning som slagits ihop med development (automatiskt eller av en människa) till läget
`slutkontroll` i stället för direkt till kunden. Där öppnar granskaren ärendets sida i
förhandsmiljön (`KA_SLUTKONTROLL_URSPRUNG`, tills förhandsmiljön i uppgift 8.1 finns), med
rättningen och kundens data, och jämför med det kunden väntade sig och det som hände. Stämmer det
får kunden "Redo att testa" med förhandsvisningen. Stämmer det inte går ärendet tillbaka: ett nytt
varv inom varvtaket, och skälet följer med till den kodande agenten som en kod ur kontraktet. Gick
det inte att pröva (fångsten föll, ingen adress, granskaren kunde inte avgöra, tiden gick ut) tar
en människa ärendet. Kunden ser Rättning pågår under hela kontrollen. Pausen håller den.

Kontrollen i main (uppgift 8.2b, `KA_MAIN_PA`, `kontroll_main.py`). Med brytaren på går kundens
ja till `vantar_main` i stället för `lost`: förhandsmiljön rivs och kunden ser `i_development`.
Dirigenten läser ändringsbegäran mot main (`main_andringsbegaran`, som uppgift 8.2 öppnar) varje
runda och slår aldrig ihop den själv: det är en människas tryck. Stängd utan merge, eller ingen
merge på sju dagar, tar en människa ärendet med kortet. Ihopslagen går varvet till
`kontroll_main`. Där väntar dirigenten tills versionen som körs i miljön (Railways
`RAILWAY_GIT_BRANCH` och `RAILWAY_GIT_COMMIT_SHA`) är byggd ur main och innehåller ihopslagningen,
låter sedan granskaren se kundens sida (samma granskning som i K3, i kundens vy och läge), läser
miljöns läge och klassen igen och prövar de fem villkoren. Utfallet sparas på varvet
(`main_kontroll`). Håller alla blir kundens status `i_main`; annars tar en människa ärendet, och
kunden står kvar i `i_development`. Pausen håller kontrollen: med den på startas ingen granskning.

Vägen till produktion (uppgift 8.2, förvalet i fråga 1 under Att bolla, `main_vagen.py`). Med
`KA_MAIN_PA` på går bara en rättning i gränssnittet till `vantar_main`: en ändring i backenden, en
med en migration, en som rör något utanför gränssnittets filer och en vars lås inte är på i main går
dagens väg (`lost`, main med nästa release). I `vantar_main` startar dirigenten körar-repots
publicering i main-läget en gång, med indata ur varvets egna fält och aldrig ur kundens svar, och
läser sedan ändringsbegäran mot main på grenen `ka/<ärende>-v<varv>-main`. Numret skrivs på varvet
(`main_andringsbegaran`) och plattformsadmin får ett mejl. Ingen merge mot main görs härifrån: kundens
ja är information och släpper ingenting av sig självt. Fanns commiten redan i main (en release hann
före) går varvet direkt till kontrollen i main. Föll publiceringen, eller var ändringsbegäran mot
main inte rättningen som slogs ihop i development, tar en människa ärendet
(`main_publicering_foll`). Med pausen på startas ingen publicering.

**Avstängd som standard.** ``kor`` gör ingenting utan ``Settings.ka_pa`` (``KA_PA``)
OCH motparter. Testerna kör de påhittade (``pahittade.py``). Jobbet
(``app/jobs/ka_dirigent.py``) startas i backendens uppstart bara när ``KA_PA`` är sann,
``KA_POLL_SEKUNDER`` är över noll och alla riktiga motparter är inställda.

Bara ärenden som en kund skapat (``kalla = 'kund'``) tas, aldrig systemets egna,
aldrig en demoförfrågan (``demoforfragan.far_lamnas_till_agent``), aldrig ett
adminbesök och aldrig ett ärende som en människa stoppat. Högst
``TAK_PER_KUND_DYGN`` nya ärenden per kund och dygn.

Undantaget är appens egna kraschrapporter (uppgift 8.4, `kraschrapporter.py`), bakom
`KA_KRASCHRAPPORTER_PA`: de tas efter kundens ärenden, den som kommit flest gånger först, med
plattformen som en kund för taket. De sorteras inte (ingen kundsida att granska), underlaget
skrivs av kod utan modell, de går aldrig till slutkontrollen, och löst är när kraschen inte kommit
igen på sju dagar. Demoförfrågningar, stoppade utskick och övriga systemärenden tas aldrig.
Med `KA_BARA_KRASCHRAPPORTER` på (planens första steg) tas inga nya kundärenden. En brytare som
slås av tar inga nya, men ett ärende som redan har ett varv drivs vidare till slutet.

Sorteringen (planen 2026-12-13, uppgift 2.4, `granskare/spar.py`). Med `GRANSKARE_PA` på
tas ett nytt ärende först när granskaren skrivit sin rapport, och bara en rättning i
gränssnittet går vidare till underlaget och den kodande agenten. Ett ärende i spåren miljö,
data, beslut eller säkerhet, ett oklart ärende, backend och ett som bara är ett svar
eskaleras direkt med sorteringens skäl och räknas inte mot kundens tak. Går kundens bild och
det granskaren såg isär sätts läget `behover_mer` med kontrollfrågan, en gång per ärende.
Dirigenten läser sorteringens `arende_till_snajp`: ett besked utan nästa steg blir ett
systemärende per sida, och kunden ser dess nummer som en händelse (byggloggens K5). När
sorteringen lämnar över säger händelsen och aviseringen att sorteringen lämnade över, och ett
ärende som bara är ett svar aviseras inte per mejl. Med brytaren av tas ärendet som förut.

Granskningens start (K3, `granskare/granskning.py`). Med `GRANSKARE_PA` på startar
dirigenten själv granskningen av ett ärende i `mottagen` som saknar en: biljetten, fångsten
(`Motparter.fangst`) för ärendets sida och rapporten, i samma runda som sorteringen. Faller
något sparas en överlämning med sitt skäl, och sorteringen lämnar ärendet till en människa:
dirigenten väntar aldrig på en granskning som inte kommer. En granskning per ärende. Pausen
och spärren gäller som för allt annat dirigenten startar: med någon av dem startas ingen.
Hur många rader vyn visade (rapportens `vyns_antal`) når jämförelsen databasen mot appen
(`miljolage.las`), så att en tom lista i vyn där raderna finns blir en behörighet.

Svarspaketet (uppgift 3.4). Med `GRANSKARE_PA` och `KA_MASKNING_PA` på bär uppdraget till den
kodande agenten ärendets svarspaket (`svarspaket` i `uppdrag.json`): paketet som byggdes ur
fångsten i granskningens steg, med påhittade värden, läst ur ärendets senaste granskning.
Utan någon av brytarna, eller utan paket, är fältet `null` som förut.

Miljöns läge och klassen (uppgift 2.5, `granskare/miljolage.py` och `klass.py`). Med
`GRANSKARE_PA` på läses kundens läge i den här miljön innan sorteringen, och hur många kunder
som delar det (`delas_av`). Delar två kunder samma läge blir det ett systemärende, och
kundernas ärenden eskaleras med sorteringens skäl eller `samma_lage` i stället för att gå
till den kodande agenten var för sig. Varje kund ser systemärendets nummer, som för
beskedet. Underlaget bär läget och tidigare ärenden på samma
sida (`lage`, `tidigare`).

En eskalering går till plattformsadmin: läget i listan Felrapporter (en intern
händelse med koden) och ett prioriterat mejl med ärendenumret, koden och länken,
aldrig kundens text.

Starten går att göra om (planen 2026-12-13, uppgift 1.3): dirigenten skapar varje
körnings id själv och skriver det på varvet (`kodkorning`, `granskorning`) innan
startanropet görs. Faller anropet, eller känner köraren inte id:t
(`motparter.KorningSaknas`), görs samma start om nästa runda med samma id, så att
samma start två gånger blir en körning. En kodning som dog utan kod får ett försök
till med en ny körning (`forsok`); en kod från agenten går direkt till en människa.

Taken, säkringen och pausen (planen 2026-12-13, uppgift 1.9). Varje runda läser
dirigentens inställningar ur databasen (migration 212). Kan de inte läsas görs
ingenting den rundan. Inga nya ärenden tas när säkringen gått (`ka_sakring_fel_i_rad`
varv i rad som slutat i `kodningen_foll` eller `tidsgransen`, räknat efter senaste
återupptagandet) eller när månadens kostnad nått `ka_tak_ore_manad`. Spärren skrivs i
inställningarna och plattformsadmin aviseras en gång per ny spärr. Med pausen på tas
inga nya ärenden och inga nya körningar startas (underlaget skrivs inte, kodning och
granskning startas inte), men det som pågår läses färdigt. Ett varv vars start pausen
hoppade över eskaleras inte av sin tidsgräns medan pausen gäller, och efter
återupptagandet räknas gränsen därifrån: körningen startas då med samma id. En körning
som startat före pausen står kvar under lägets tidsgräns och eskaleras som vanligt.
Månadstaket räknar varv som skapats eller ändrats i månaden, så att det aldrig räknar
för lågt. En körning som dog utan `resultat.json` (fel utan kod och
utan kostnad, eller en kodning som aldrig svarade före tidsgränsen) räknas med
körningens hela tak, så att taken och säkringen aldrig räknar för lågt.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Awaitable, Callable
from zoneinfo import ZoneInfo

from ..granskare import granskning, klass, miljolage, slutkontroll, spar
from . import kontroll_main, kraschrapporter, kunskap, main_vagen, manniskans_vag, ordlista, overlamning, tillstand
from . import underlag
from . import grind as grindens_regler
from .motparter import (
    BACKENDENS_PYTHON,
    Andringspaket,
    ArtefaktenHarLoptUt,
    KorningSaknas,
    Motparter,
    StartenAvvisad,
    filer_i_diff,
    kontrollsumma,
    mains_namn,
    publiceringens_namn,
    utan_bilder,
    vyer_for_filer,
)

log = logging.getLogger(__name__)

#: Nya ärenden som tas per kund (arbetsyta) och svensk kalenderdag.
TAK_PER_KUND_DYGN = 3
#: Granskningar en runda högst startar (K3), förvalet för `GRANSKARE_PER_RUNDA`. Fångstens
#: anrop går i följd och får ta upp till 120 s vardera: tre håller rundan under sju minuter.
#: Resten tas nästa runda, äldst först.
GRANSKNINGAR_PER_RUNDA = 3
#: Ingångarna dirigenten tar ärenden från (uppgift 4.6, migration 221): kundens tre.
KUNDINGANGAR = frozenset({"hjalpruta", "mejl", "chatt"})
_SVERIGE = ZoneInfo("Europe/Stockholm")

Avisera = Callable[[dict[str, Any], str], Awaitable[None]]
AviseraSparr = Callable[[str], Awaitable[None]]
Grind = Callable[..., list[Any]]

#: Standardtaken när inställningarna inte bär dem (config.py, uppgift 1.9).
TAK_ORE_KORNING = 15000
TAK_ORE_MANAD = 150000
SAKRING_FEL_I_RAD = 3
#: Skälen som räknas mot säkringen: en körning dog (kodningen eller granskningen), GitHub avvisade
#: en start, eller ett läge stod för länge.
SAKRINGENS_SKAL: tuple[str, ...] = ("kodningen_foll", "tidsgransen", "granskningen_foll", "starten_avvisad")
#: Lägena där pausen kan hålla ett varv: där startas nästa körning (eller skrivs underlaget
#: som leder till den). Pausen håller bara ett varv vars start den hoppade över
#: (`Dirigent._pausen_hoppade_over_starten`); en körning som startat före pausen står kvar
#: under lägets tidsgräns och eskaleras som vanligt (Review Focus 1).
PAUSHALLNA: tuple[str, ...] = ("underlag", "kodar", "granskas", "kontroll_main", "slutkontroll")
#: Hur långt bakåt varven läses för säkringen, utöver månadens början.
SAKRINGENS_FONSTER = timedelta(days=30)


def manadens_start(nu: datetime) -> datetime:
    """Den svenska kalendermånadens början, som tid i UTC."""
    lokal = nu.astimezone(_SVERIGE)
    return lokal.replace(day=1, hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)


def manadens_kostnad(varv: list[dict[str, Any]], *, nu: datetime) -> int:
    """Summan av `kostnad_ore` över varv som skapats ELLER ändrats i den svenska
    kalendermånaden. Ett varv som skapades sista dagen i förra månaden och fick sin kostnad
    efter skiftet räknas alltså med hela sin kostnad: taket får aldrig räkna för lågt,
    hellre för högt. Ett varv utan tider räknas av samma skäl."""
    start = manadens_start(nu)

    def i_manaden(v: dict[str, Any]) -> bool:
        tider = [t for t in (tillstand._tid(v.get("created_at")), tillstand._tid(v.get("updated_at"))) if t]
        return not tider or max(tider) >= start

    return sum(int(v.get("kostnad_ore") or 0) for v in varv if i_manaden(v))


def sakringen_har_gatt(varv: list[dict[str, Any]], *, fel_i_rad: int, sedan: Any = None) -> bool:
    """Har de `fel_i_rad` senast avslutade varven alla eskalerats med ett av
    `SAKRINGENS_SKAL`? Ett stoppat varv är en människas beslut och räknas inte; varv som
    slutade före `sedan` (senaste återupptagandet) räknas inte. Noll eller mindre: av."""
    if fel_i_rad <= 0:
        return False
    grans = tillstand._tid(sedan)
    forst = datetime.min.replace(tzinfo=timezone.utc)
    avslutade = sorted(
        (v for v in varv if v.get("lage") in tillstand.SLUTLAGEN and v.get("lage") != "stoppad"
         and (grans is None or (tillstand._tid(v.get("updated_at")) or forst) >= grans)),
        key=lambda v: tillstand._tid(v.get("updated_at")) or forst,
    )
    sista = avslutade[-fel_i_rad:]
    return len(sista) == fel_i_rad and all(
        v.get("lage") == "eskalerad" and v.get("eskalering") in SAKRINGENS_SKAL for v in sista
    )


def sparr_for(varv: list[dict[str, Any]], *, nu: datetime, installningar: dict[str, Any], settings: Any) -> str | None:
    """Spärren som gäller nu: `sakringen`, `manadstaket` eller None."""
    fel_i_rad = int(getattr(settings, "ka_sakring_fel_i_rad", SAKRING_FEL_I_RAD))
    if sakringen_har_gatt(varv, fel_i_rad=fel_i_rad, sedan=installningar.get("aterupptagen_at")):
        return "sakringen"
    if manadens_kostnad(varv, nu=nu) >= int(getattr(settings, "ka_tak_ore_manad", TAK_ORE_MANAD)):
        return "manadstaket"
    return None


def pausens_falt(installningar: dict[str, Any], *, pausad: bool, nu: datetime, av: str = "plattformsadmin") -> dict[str, Any]:
    """Fälten som ett tryck på Pausa eller Återuppta skriver i `ka_installningar`.

    Dirigenten minns en paus som dess början (`pausad_at`) och det senaste återupptagandet
    (`aterupptagen_at`), och räknar ur dem vilka varv pausen höll. Två tryck får därför inte
    flytta en paus som de inte hör till:

    - Pausa medan pausen redan gäller flyttar inte pausens början. Annars räknas varv som
      pausen höll som startade före den, och eskaleras av tidsgränsen fast deras start
      hoppades över.
    - Återuppta utan paus (agenten stod på säkringen) avslutar ingen paus. Pausens början
      nollas, så att en körning som startat efter en tidigare paus inte räknas som hållen
      och får ny tid från återupptagandet.

    Återupptagandet tar bort säkringens spärr direkt och stämplar tiden: säkringen räknar
    bara varv som slutat därefter. Månadstaket står kvar: dirigenten släpper det."""
    if pausad:
        falt: dict[str, Any] = {"pausad": True, "pausad_av": av}
        if not installningar.get("pausad"):
            falt["pausad_at"] = nu
        return falt
    falt = {"pausad": False, "aterupptagen_at": nu}
    if not installningar.get("pausad"):
        falt["pausad_at"] = None
    if installningar.get("sparr") == "sakringen":
        falt.update({"sparr": None, "sparr_at": None})
    return falt


def gren_for(nummer: str, varv: int) -> str:
    """Grenen bär bara ärendenumret och varvet: repot är publikt. Den heter som publiceringens
    arbetsflöde pushar den, `ka/<ärende>-v<varv>` med ärendenumret som det är (kontraktet med
    körar-repot: samma namn som publiceringens körning)."""
    return publiceringens_namn(nummer, varv)


def aterstallningens_text(nummer: str, forra_varv: int) -> str:
    """Återställningens fasta text, utan kundens ord. Den bär avsnitten som huvudrepots kontroll av
    säkerhets- och AI-frågan kräver (INV-PROC-001), med den rad ikryssad som alltid är sann för en
    återställning: den tar bara bort en ändring som redan prövats, och lägger ingen ny kod."""
    return (
        f"Återställer ändringen från varv {forra_varv} i ärende {nummer}. Ingen ny kod.\n\n"
        "## Säkerhet och dataskydd\n\n"
        f"- [x] Återställningen tar bara bort ändringen från varv {forra_varv}, som redan prövats av grinden "
        "och huvudrepots kontroller. Ingen ny kod.\n\n"
        "## AI-påverkan\n\n"
        f"- [x] Ingen ny kod: ändringen från varv {forra_varv} läggs baklänges och inget annat ändras.\n"
    )


def ny_korning() -> str:
    """Ett nytt id för en körning hos köraren. Skapas av dirigenten, aldrig av köraren."""
    return uuid.uuid4().hex


def skugga_pa(settings: Any) -> bool:
    """Är skuggläget på (`KA_SKUGGA`, uppgift 6.1)? Bara ett uttryckligt ja räknas."""
    return getattr(settings, "ka_skugga", False) is True


def _rader_i_diff(diff: str) -> tuple[int, int]:
    """Tillagda och borttagna rader i en enhetlig diff, utan filhuvudena."""
    tillagda = borttagna = 0
    for rad in diff.splitlines():
        if rad.startswith("+") and not rad.startswith("+++"):
            tillagda += 1
        elif rad.startswith("-") and not rad.startswith("---"):
            borttagna += 1
    return tillagda, borttagna


def _skuggans_tal(v: dict[str, Any], skriv: dict[str, Any]) -> dict[str, int]:
    """Varvets tal efter skrivningen: granskarvarv, kostnad och nya starter."""
    def tal(namn: str) -> int:
        varde = skriv.get(namn, v.get(namn))
        return max(0, int(varde or 0))

    return {"granskarvarv": tal("granskarvarv"), "kostnad_ore": tal("kostnad_ore"), "forsok": tal("forsok")}


def las_grind() -> Grind | None:
    """`prova` ur grinden (`app/ka/grind.py`), samma regler som i CI och i api-tjänstens avbild.
    Typen tillåter None: en dirigent utan grind fäller varje ändring."""
    return grindens_regler.prova


def las_kunskapens_grind() -> Grind | None:
    """`prova_kunskap` ur grinden (`app/ka/grind.py`, uppgift 5.5). En dirigent utan den fäller
    varje kunskapsfil."""
    return grindens_regler.prova_kunskap


def _arendetext(arende: dict[str, Any]) -> str:
    """Ärendets råa text för grindens prövning. Lämnar aldrig dirigenten. För en kraschrapport
    (uppgift 8.4) bara det som pekar ut en kund: `kraschrapporter.grindens_text`."""
    if kraschrapporter.ar_kraschrapport(arende):
        return kraschrapporter.grindens_text(arende)
    delar = [arende.get(f) for f in ("gjorde", "hande", "vantade", "rapportor_namn", "kund_tenant_slug")]
    delar += [h.get("meddelande") for h in arende.get("handelser") or [] if h.get("aktor") == "kund"]
    return "\n".join(str(d) for d in delar if d)


async def _avisera_admin(arende: dict[str, Any], kod: str) -> None:
    """Prioriterat mejl till plattformsadmin: numret, koden och länken. Aldrig kundens text."""
    from ..config import get_settings
    from ..notifications.prioriterat_mejl import felrapportlank, skicka_prioriterat

    await skicka_prioriterat(
        "Den kodande agenten eskalerade",
        tenant_id="",
        vad=f"Felrapport {arende['nummer']} gick inte vidare i den kodande agentens flöde.",
        varfor=f"Kod: {kod}. Läs spåret i listan Felrapporter.",
        lank=felrapportlank(get_settings().publik_bas_url, arende["id"]),
        nyckel=f"ka-eskalering:{arende['id']}:{kod}",
    )


async def _avisera_vantar(arende: dict[str, Any], kod: str) -> None:
    """Prioriterat mejl när en ändring i backendens profil väntar på en människas merge
    (uppgift 5.3): numret och länken till ärendet, där raden med ändringsbegäran står. Aldrig
    kundens text."""
    from ..config import get_settings
    from ..notifications.prioriterat_mejl import felrapportlank, skicka_prioriterat

    if kod == "vantar_main":
        # Vägen till produktion (uppgift 8.2): kunden har sagt ja, och rättningen väntar på main.
        vad = (f"Felrapport {arende['nummer']} har en rättning som kunden godkänt. Ändringsbegäran "
               f"\"{arende['nummer']}: rättningen till main\" väntar på att du slår ihop den.")
        varfor = ("Ändringsbegäran mot main bär bara commiten som redan slogs ihop i development, och agenten "
                  "slår aldrig ihop den. Slår du ihop den kontrolleras rättningen i main innan kunden får "
                  "beskedet Ute i Snajp. Stänger du den tar en människa över ärendet.")
    elif kod == kunskap.VANTAR:
        # Kunskapsfilen (uppgift 5.5): hjälpartiklarna väntar alltid på en människa.
        vad = f"Felrapport {arende['nummer']} har en ändring i hjälpartiklarna som väntar på att en människa slår ihop den."
        varfor = ("Hjälpartiklarna slås aldrig ihop av agenten. Läs artikeln mot rättningen och slå ihop "
                  "ändringsbegäran med tillägget (hjälpartikeln), eller stäng den. Rättningen går sin egen väg.")
    else:
        vad = f"Felrapport {arende['nummer']} har en ändring i backenden som väntar på att en människa slår ihop den."
        varfor = ("Ändringar i backenden slås aldrig ihop av agenten. Slå ihop ändringsbegäran när den är granskad, "
                  "eller stäng den, så tar en människa över ärendet. Länken står i panelen Kodande agenten.")
    await skicka_prioriterat(
        "Den kodande agenten väntar på dig",
        tenant_id="",
        vad=vad,
        varfor=varfor,
        lank=felrapportlank(get_settings().publik_bas_url, arende["id"]),
        nyckel=f"ka-vantar:{arende['id']}:{kod}",
    )


async def _avisera_sortering(arende: dict[str, Any], kod: str) -> None:
    """Prioriterat mejl när sorteringen lämnar ärendet till en människa innan den kodande
    agenten börjat (byggloggens K5): numret, koden och länken. Aldrig kundens text."""
    from ..config import get_settings
    from ..notifications.prioriterat_mejl import felrapportlank, skicka_prioriterat

    await skicka_prioriterat(
        "Sorteringen lämnade över en felrapport",
        tenant_id="",
        vad=f"Felrapport {arende['nummer']} gick till en människa i sorteringen, innan den kodande agenten började.",
        varfor=f"Kod: {kod}. Läs bedömningen i listan Felrapporter.",
        lank=felrapportlank(get_settings().publik_bas_url, arende["id"]),
        nyckel=f"ka-sortering:{arende['id']}:{kod}",
    )


#: Spärrens förklaring i aviseringen. Fasta texter, inga ärenden och inga kunders ord.
_SPARRENS_SKAL = {
    "sakringen": "För många varv i rad slutade i kodningen_foll eller tidsgransen.",
    "manadstaket": "Månadens kostnad har nått taket (KA_TAK_ORE_MANAD).",
}


async def _avisera_sparr(kod: str) -> None:
    """Prioriterat mejl till plattformsadmin när dirigenten slutar ta nya ärenden."""
    from ..config import get_settings
    from ..notifications.prioriterat_mejl import skicka_prioriterat

    bas = (get_settings().publik_bas_url or "").strip().rstrip("/")
    await skicka_prioriterat(
        "Den kodande agenten tar inga nya ärenden",
        tenant_id="",
        vad="Dirigenten tar inga nya felrapporter förrän spärren släpper. Pågående varv drivs vidare.",
        varfor=f"Kod: {kod}. {_SPARRENS_SKAL.get(kod, '')} Pausa eller återuppta agenten i Felrapporter.",
        lank=f"{bas}/admin" if bas else "",
        nyckel=f"ka-sparr:{kod}",
    )


def _sorterad_till_manniska(v: dict[str, Any]) -> bool:
    """Lämnade sorteringen ärendet till en människa? Ett sådant varv har inget underlag och
    räknas inte mot kundens tak för dygnet: taket gäller det som når den kodande agenten."""
    return v.get("lage") == "eskalerad" and v.get("eskalering") in spar.SKAL and not v.get("underlag")


def _har_fragat(arende: dict[str, Any]) -> bool:
    """Har ärendet redan stått i `behover_mer`? Kontrollfrågan ställs en gång per ärende."""
    return any(h.get("status") == "behover_mer" for h in arende.get("handelser") or [])


def _dag(varde: Any) -> str | None:
    t = tillstand._tid(varde)
    return t.astimezone(_SVERIGE).date().isoformat() if t else None


class Dirigent:
    def __init__(
        self,
        storage: Any,
        motparter: Motparter,
        *,
        nu: datetime,
        avisera: Avisera,
        grind: Grind | None,
        modell: underlag.Modell | None,
        pausad: bool = False,
        pausad_at: Any = None,
        aterupptagen: Any = None,
        sparr: str | None = None,
        tak_ore_korning: int = TAK_ORE_KORNING,
        granskare: bool = False,
        settings: Any = None,
        granskningsmodell: Any = None,
        avisera_sortering: Avisera | None = None,
        avisera_vantar: Avisera | None = None,
        kunskapens_grind: Grind | None = None,
        slutkontrollmodell: Any = None,
    ) -> None:
        self.s = storage
        self.m = motparter
        self.nu = nu
        self.avisera = avisera
        #: Aviseringen när sorteringen lämnar över. Utan egen: samma som `avisera`.
        self.avisera_sortering = avisera_sortering or avisera
        #: Aviseringen när en ändring väntar på en människas merge (uppgift 5.3). Utan egen: `avisera`.
        self.avisera_vantar = avisera_vantar or avisera
        self.grind = grind
        #: Kunskapsfilens grind (uppgift 5.5, `grind.py:prova_kunskap`). None fäller varje.
        self.kunskapens_grind = kunskapens_grind
        self.modell = modell
        #: Pausen ur inställningarna: inga nya ärenden, inga nya körningar.
        self.pausad = pausad
        #: När pausen senast slogs på: ett varv som hamnat i sitt läge därefter fick sin start
        #: överhoppad. Står kvar efter återupptagandet.
        self.pausad_at = tillstand._tid(pausad_at)
        #: När pausen senast togs bort: de varv pausen höll räknar sin tidsgräns därifrån.
        self.aterupptagen = tillstand._tid(aterupptagen)
        #: Säkringen eller månadstaket: inga nya ärenden.
        self.sparr = sparr
        self.tak_ore_korning = int(tak_ore_korning)
        #: `GRANSKARE_PA`: sorteringen (uppgift 2.4) avgör om ett nytt ärende når agenten.
        self.granskare = granskare
        #: Tjänstens inställningar: miljöns läge (uppgift 2.5) läser låsen ur dem.
        self.settings = settings
        #: `KA_SKUGGA` (uppgift 6.1): nya varv skapas i skuggläget. Ett varv som redan finns
        #: behåller sitt läge (`tillstand.ar_skugga`).
        self.skugga = skugga_pa(settings)
        #: Rapportens modell (uppgift 2.3). None: repots klient för bilder, Vertex i EU.
        self.granskningsmodell = granskningsmodell
        #: Slutkontrollens modell (uppgift 8.1b). None: repots klient för bilder, Vertex i EU, med
        #: slutkontrollens form.
        self.slutkontrollmodell = slutkontrollmodell
        #: Granskningar rundan får starta än (K3, `GRANSKARE_PER_RUNDA`). Aldrig under en, så
        #: att ett ärende aldrig väntar för evigt.
        tak = getattr(settings, "granskare_per_runda", GRANSKNINGAR_PER_RUNDA)
        self.granskningar_kvar = max(1, int(tak)) if isinstance(tak, int) else GRANSKNINGAR_PER_RUNDA
        #: Rundans öppna kundärenden, för klassen (uppgift 2.5). Sätts av `kor`.
        self.oppna: list[dict[str, Any]] | None = None
        #: Miljöns läge per ärende i rundan: klassen läser andra kunders läge en gång.
        self._lagen: dict[str, dict[str, Any]] = {}
        #: Sorteringens bedömning per ärende i rundan, för varvet `_ta` skapar (uppgift 6.2).
        self._forsta_bedomning: dict[str, dict[str, Any]] = {}
        self.logg: list[str] = []

    # -- Övergången ---------------------------------------------------------------

    async def overga(
        self, arende: dict[str, Any], varv: dict[str, Any], handelse: str, *,
        falt: dict[str, Any] | None = None, eskalering: str | None = None, sorteringen: bool = False,
    ) -> dict[str, Any] | None:
        """Varvet ett steg i tillståndsmaskinen. `sorteringen`: sorteringen lämnar ärendet
        till en människa innan agenten börjat, och händelsen och aviseringen säger det."""
        o = tillstand.overgang(varv, handelse)
        kod = eskalering or o.eskalera
        skriv = {"lage": o.lage, **o.falt, **(falt or {})}
        if kod:
            skriv["eskalering"] = kod
        skugga = tillstand.ar_skugga(varv)
        if skugga and o.lage in tillstand.SLUTLAGEN and "skuggans_utfall" not in skriv:
            # Skuggläget (uppgift 6.1): hur varvet slutade, som koder och tal.
            skriv["skuggans_utfall"] = {"utfall": o.lage, **({"skal": kod} if kod else {}),
                                        **_skuggans_tal(varv, skriv)}
        nytt = await self.s.andra_ka_varv(varv["id"], falt=skriv, kraver_lage=(varv["lage"],))
        if nytt is None:
            return None  # någon annan hann före: inget mer i den här rundan
        self.logg.append(f"{arende['nummer']} v{varv['varv']}: {varv['lage']} --{handelse}--> {o.lage}"
                         + (" (skuggläget)" if skugga else ""))
        if skugga:
            # Ett skuggat varv rör aldrig ärendet: ingen status, ingen händelse, inget nytt varv och
            # ingen avisering. Det som skulle ha hänt står på varvet.
            if o.lage in tillstand.SLUTLAGEN:
                log.info("Skuggläget: %s v%s slutade i %s (%s).", arende.get("nummer"), varv.get("varv"), o.lage,
                         (nytt.get("skuggans_utfall") or {}).get("utfall"))
            return nytt
        if o.nytt_varv:
            nummer, slag = o.nytt_varv
            await self.s.skapa_ka_varv(arende["id"], varv=nummer, slag=slag, lage=tillstand.startlage(slag))
        # Kundens status beror på läget, och för `i_main` på att varvet kom ur kontrollen i main
        # (uppgift 8.2b): det är enda vägen dit.
        status = tillstand.kundstatus(varv["lage"], o.lage)
        if status:
            testversion: dict[str, Any] = {}
            if o.lage == "hos_kunden":
                testversion = {"testversion_url": nytt.get("forhandsvisning_url"), "satt_testversion": True}
            elif o.lage in ("utgangen", "lost", "eskalerad", "aterstalld", "vantar_main"):
                testversion = {"testversion_url": None, "satt_testversion": True}
            vem = "Sorteringen lämnade över" if sorteringen else "Den kodande agenten eskalerade"
            await self.s.andra_plattformsarende(
                arende["id"],
                status=status,
                # Kunden ser steget (statusen) på sitt språk ur gränssnittets tabell, utan
                # text härifrån. En eskalering blir en intern händelse med koden.
                handelse={
                    "typ": "status",
                    "meddelande": f"{vem} ({kod})." if kod else None,
                    # Kunden ser en rad per steg: står ärendet redan i samma status blir
                    # händelsen intern, så att förloppet inte visar samma steg flera gånger.
                    "synlig_for_kund": not kod and status != arende.get("status"),
                    "aktor": "system",
                },
                **testversion,
            )
        # Ett ärende som bara är ett svar aviseras inte per mejl: det står i listan
        # Felrapporter, och den interna agenten tar det i fas 7. Det är inget fel att larma om.
        if kod and not (sorteringen and kod == spar.SPAR_SVAR):
            try:
                await (self.avisera_sortering if sorteringen else self.avisera)(arende, kod)
            except Exception:  # noqa: BLE001 - aviseringen får aldrig fälla flödet
                log.warning("Aviseringen om %s kunde inte skickas.", arende["nummer"], exc_info=True)
        return nytt

    # -- Ett ärende ---------------------------------------------------------------

    async def ett_arende(self, arende: dict[str, Any], varven: list[dict[str, Any]], tagna_idag: dict[str, int]) -> None:
        stoppat = tillstand.ar_stoppat(varven)
        # Kunskapsfilerna först, och för sig (uppgift 5.5): de rör aldrig varvets läge.
        for x in varven:
            await self._kunskapen(arende, x, far_starta=not stoppat)
        if stoppat:
            return
        v = tillstand.aktuellt(varven)
        if v is None:
            await self._ta(arende, tagna_idag)
            return
        if v["lage"] in tillstand.SLUTLAGEN:
            return
        # Tidsgränsen prövas före lägets hanterare: en körning som aldrig svarar (eller ett
        # läge vars hanterare fäller rundan) lämnar aldrig ärendet stående. Pausen håller bara
        # ett varv vars start den hoppade över: där är det en människas paus, inte ett fel.
        # En körning som startat före pausen eskaleras av sin tidsgräns som vanligt.
        hallen = self.pausad and self._pausen_hoppade_over_starten(v)
        if not hallen and tillstand.har_passerat_tidsgrans(self._tidsgransens_varv(v), self.nu):
            falt: dict[str, Any] | None = None
            if v["lage"] == "kodar" and v.get("kodkorning"):
                # Kodningen svarade aldrig: den räknas med körningens hela tak.
                falt = {"kostnad_ore": int(v.get("kostnad_ore") or 0) + self.tak_ore_korning}
            await self.overga(arende, v, "lagets_tidsgrans", falt=falt)
            return
        hanterare = getattr(self, f"_i_{v['lage']}")
        try:
            await hanterare(arende, v, varven)
        except StartenAvvisad as fel:
            await self._starten_avvisad(arende, fel)

    async def _starten_avvisad(self, arende: dict[str, Any], fel: StartenAvvisad) -> None:
        """GitHub avvisade ett startanrop (fel nyckel, ingen rätt, arbetsflödet saknas, indata som
        avvisas). Ingen körning startades och ingen kommer: varvet eskaleras direkt med
        `starten_avvisad`, utan körningens tak i kostnad. Varvet läses om, eftersom hanteraren kan ha
        flyttat det innan starten (granskarens ja före publiceringen)."""
        log.warning("Dirigenten: GitHub avvisade starten för %s med %s.", arende.get("nummer"), fel.status)
        self.logg.append(f"{arende['nummer']}: starten avvisades ({fel.status})")
        v = tillstand.aktuellt(await self.s.list_ka_varv(arende_ids=[arende["id"]]))
        if v is None or v["lage"] in tillstand.SLUTLAGEN:
            return
        await self.overga(arende, v, "starten_avvisad")

    async def _kunskapen(self, arende: dict[str, Any], v: dict[str, Any], *, far_starta: bool) -> None:
        """Ett steg för varvets kunskapsfil, om den väntar (uppgift 5.5). Med pausen startas ingen
        publicering. Ett fel här fäller aldrig rättningen. Ett skuggat varv har ingen kunskapsfil att
        driva (uppgift 6.1): den publiceras aldrig."""
        if tillstand.ar_skugga(v):
            return
        if not kunskap.kunskap_pa(self.settings) or (v.get("kunskap") or {}).get("lage") not in kunskap.VANTANDE:
            return
        try:
            await kunskap.driv(self, arende, v, far_starta=far_starta and not self.pausad)
        except Exception:  # noqa: BLE001 - kunskapsfilen får aldrig fälla rättningen
            log.warning("Dirigenten: kunskapsfilen för %s kunde inte drivas vidare.", arende.get("nummer"),
                        exc_info=True)

    def _pausen_hoppade_over_starten(self, v: dict[str, Any]) -> bool:
        """Hoppade pausen över varvets start? I `underlag` går ingen körning: underlaget
        skrivs av dirigenten själv, och med pausen på skrivs det inte, så där håller pausen
        alltid. I `kodar` och `granskas` startas körningen i samma runda som varvet hamnar i
        läget eller får ett nytt körnings-id (och varvet stämplas då). Ett varv som ändrats
        sedan pausen slogs på fick alltså sin start överhoppad; ett som ändrats före har en
        körning som startat före pausen. Utan pausens tid hålls inget sådant varv: hellre en
        eskalering för mycket än ett ärende som står kvar."""
        if v["lage"] not in PAUSHALLNA:
            return False
        if v["lage"] in ("underlag", "kontroll_main", "slutkontroll"):
            # Kontrollen i main (uppgift 8.2b) och slutkontrollen (uppgift 8.1b) startar granskningen
            # i samma runda och stämplar inget före: med pausen på startas den aldrig, så pausen
            # håller alltid där.
            return True
        sedan = tillstand._tid(v.get("updated_at"))
        return self.pausad_at is not None and sedan is not None and sedan >= self.pausad_at

    def _tidsgransens_varv(self, v: dict[str, Any]) -> dict[str, Any]:
        """Varvet som tidsgränsen prövas mot. Ett varv som pausen höll räknar sin gräns från
        återupptagandet, inte från när varvet hamnade i läget. En körning som startat före
        pausen får ingen ny tid av att pausen togs bort."""
        sedan = tillstand._tid(v.get("updated_at"))
        if self.aterupptagen is None or (sedan and sedan >= self.aterupptagen) \
                or not self._pausen_hoppade_over_starten(v):
            return v
        return {**v, "updated_at": self.aterupptagen}

    async def _ta(self, arende: dict[str, Any], tagna_idag: dict[str, int]) -> None:
        # Bara ett nytt ärende (`mottagen`) går genom sorteringen. Ett ärende där kunden svarat
        # på kontrollfrågan står i `undersoks` (vägen /svar) och tas aldrig här: det går till en
        # människa och inte tillbaka genom sorteringen. Svaret är kundens fria ord, och
        # sorteringen läser bara rapportens fasta fält. Rapporten skrevs ur den bild som INTE
        # stämde med kundens, så samma sortering hade gett samma utslag, och kontrollfrågan
        # ställs bara en gång (`_har_fragat`). Att väga kundens svar mot granskarens bild är
        # just det steg arbetssättet lämnar till en människa när de två gått isär.
        if arende.get("status") != "mottagen" or arende.get("besok_av_admin"):
            return
        if self.pausad or self.sparr:
            self.logg.append(f"{arende['nummer']}: tas inte ({'pausad' if self.pausad else self.sparr})")
            return
        krasch = kraschrapporter.ar_kraschrapport(arende)
        if krasch and not kraschrapporter.pa(self.settings):
            return  # brytaren slogs av: en påbörjad drivs vidare, ingen ny tas (uppgift 8.4)
        # En kraschrapport sorteras inte (uppgift 8.4): ingen kundsida att granska, spåret är beviset.
        if not krasch and self.granskare and not await self._sortera(arende):
            return
        # Agentens första bedömning (uppgift 6.2): sorteringens utslag när den gav ärendet till den
        # kodande agenten. Sparas i samma skrivning som skapar varvet och är låst därefter.
        bed = kraschrapporter.bedomning(arende) if krasch else self._forsta_bedomning.pop(str(arende.get("id")), None)
        kund = str(arende.get("kund_workspace_id"))
        # Skuggläget (uppgift 6.1) räknas inte mot kundens tak: taket gäller rättningar kunden får.
        if not self.skugga and tagna_idag.get(kund, 0) >= TAK_PER_KUND_DYGN:
            self.logg.append(f"{arende['nummer']}: kundens tak för dygnet är nått")
            return
        if await self.s.skapa_ka_varv(arende["id"], varv=1, skugga=self.skugga, bedomning=bed):
            if not self.skugga:
                tagna_idag[kund] = tagna_idag.get(kund, 0) + 1
            self.logg.append(f"{arende['nummer']} v1: tagen" + (" i skuggläget" if self.skugga else ""))

    async def _sortera(self, arende: dict[str, Any]) -> bool:
        """Sorteringen (uppgift 2.4) ur ärendets senaste granskning och läget. Sant när
        ärendet får tas som förut, för en rättning till den kodande agenten. Annars har
        sorteringen redan gjort sitt: ingen granskning än (ärendet väntar), en människa
        (ett varv som eskaleras direkt med sorteringens skäl, så att ärendet står hos
        adminen och aldrig når agenten), eller kontrollfrågan (läget `behover_mer` med
        frågan till kunden, en gång per ärende). Ett ärende som bara är svar eller kundens
        åtgärd går till en människa tills den interna agenten finns (fas 7)."""
        granskningar = await self.s.list_granskningar(arende["id"])
        if not granskningar:
            # Ingen granskning än: dirigenten startar den själv (K3). `_ta` har redan prövat
            # pausen och spärren, och ärendet står i `mottagen`. Högst rundans tak: `kor` tar
            # ärendena äldst först, och resten väntar till nästa runda utan biljett och varv.
            if self.granskningar_kvar <= 0:
                self.logg.append(f"{arende['nummer']}: väntar på granskningen (rundans tak)")
                return False
            self.granskningar_kvar -= 1
            await granskning.granska(self.s, arende, self.m.fangst, settings=self.settings, nu=self.nu,
                                     modell=self.granskningsmodell)
            # Klassen kan redan ha läst ärendets läge i rundan, innan granskningen fanns (ett
            # annat ärende på samma sida sorterades först). Läget läses om, så att vyns antal
            # ur den nya granskningen når jämförelsen.
            self._lagen.pop(str(arende.get("id")), None)
            self.logg.append(f"{arende['nummer']}: granskad")
            granskningar = await self.s.list_granskningar(arende["id"])
        if not granskningar:
            self.logg.append(f"{arende['nummer']}: väntar på granskningen")
            return False
        senaste = granskningar[0]
        # Miljöns läge och klassen (uppgift 2.5): läget läses i den här miljön, och hur många
        # kunder som delar det följer med till sorteringen.
        lage = await self._lage(arende)
        lage["delas_av"] = await klass.delas_av(self.s, arende, lage, las_lage=self._lage, oppna=self.oppna)
        s = spar.sortera(senaste.get("rapport") if senaste.get("utfall") == "rapport" else None, lage,
                         backend_pa=underlag.backend_pa(self.settings))
        self.logg.append(f"{arende['nummer']}: sorterad i {', '.join(s.spar) or 'inget spår'}")
        # Bedömningen när sorteringen ger ärendet till den kodande agenten: `_ta` sparar den på
        # varvet (uppgift 6.2). Överlämningarna nedan sparar sin egen, med systemärendets nummer.
        self._forsta_bedomning[str(arende.get("id"))] = overlamning.bedomning(s, lage)
        besked: dict[str, Any] | None = None
        if self.skugga:
            # Skuggläget (uppgift 6.1): inget systemärende, ingen händelse till kunden och ingen
            # kontrollfråga. Det sorteringen hade gjort står på varvet som koder och tal.
            return await self._sortera_i_skuggan(arende, s, lage)
        if s.arende_till_snajp and s.besked_utan_nasta_steg:
            # Ett besked utan nästa steg är ett fel i produkten (byggloggens K5): ett
            # systemärende per sida, och kunden ser dess nummer. Kundens eget ärende går
            # vidare som sorteringen säger.
            besked = await klass.beskedets_arende(self.s, arende)
            if besked:
                await klass.koppla_synligt(self.s, arende, besked)
                self.logg.append(f"{arende['nummer']}: beskedet är systemärende {besked.get('nummer')}")
        # Vad sorteringen leder till (uppgift 6.5): en regel, `spar.atgard`, som kedjans facit
        # också läser.
        atgard, kod = spar.atgard(s, lage["delas_av"], har_fragat=_har_fragat(arende))
        if atgard == "systemarende":
            # Samma läge hos flera kunder: ett systemärende, inte ett kundärende per kund.
            # Läget avgör, inte rapporten: sorteringens flagga är sann här när rapporten finns,
            # och en granskning som blev en överlämning (sorteringen oklar) delar ändå läget.
            # Systemärendet går till en människa och aldrig genom sorteringen (se `klass.py`,
            # "Varför systemärendena går till en människa"): dirigenten tar bara kundens ärenden.
            system = await klass.systemarende(self.s, arende, lage, lage["delas_av"])
            if system:
                await klass.koppla(self.s, arende, system)
                # Kunden får numret som för beskedet: samma händelse, bara numret
                # (dirigentens beslut 2026-12-14, planens rad om överlämningen).
                await klass.koppla_synligt(self.s, arende, system)
                self.logg.append(f"{arende['nummer']}: samma läge som systemärende {system.get('nummer')}")
            v = await self.s.skapa_ka_varv(arende["id"], varv=1)
            if v:
                # Bedömningen sparas på varvet (uppgift 2.9): överlämningskortet visar vad
                # sorteringen såg, också när läget ändrats sedan.
                bed = overlamning.bedomning(s, lage, systemarende=(system or {}).get("nummer"))
                await self.overga(arende, v, "underlag_traff", falt={"bedomning": bed},
                                  eskalering=kod, sorteringen=True)
            return False
        if atgard == "kodande_agent":
            return True
        if atgard == "kontrollfraga":
            await self.s.andra_plattformsarende(
                arende["id"], status="behover_mer", kraver_status=("mottagen",),
                handelse={"typ": "status", "meddelande": s.kontrollfraga, "synlig_for_kund": True,
                          "aktor": "system"},
            )
            self.logg.append(f"{arende['nummer']}: kontrollfrågan ställd")
            return False
        v = await self.s.skapa_ka_varv(arende["id"], varv=1)
        if v:
            bed = overlamning.bedomning(s, lage, systemarende=(besked or {}).get("nummer"))
            await self.overga(arende, v, "underlag_traff", falt={"bedomning": bed},
                              eskalering=kod, sorteringen=True)
        return False

    async def _sortera_i_skuggan(self, arende: dict[str, Any], s: Any, lage: dict[str, Any]) -> bool:
        """Sorteringens utslag i skuggläget (uppgift 6.1). Sant när ärendet hade nått den kodande
        agenten: då tas det, i skuggläget. Annars skapas ett skuggat varv som slutar direkt, så att
        ärendet inte sorteras om varje runda (dess status står kvar i `mottagen`):

        - samma läge hos flera kunder, eller sorteringen lämnar till en människa: `eskalerad` med
          sorteringens skäl, utan systemärende, händelse eller avisering;
        - kontrollfrågan: `skuggad` med utfallet `kontrollfraga`. Frågans text sparas inte."""
        delas_av = int(lage.get("delas_av") or 0)
        besked = bool(s.arende_till_snajp and s.besked_utan_nasta_steg)
        extra = {"delas_av": delas_av, "besked_utan_nasta_steg": besked}
        atgard, kod = spar.atgard(s, delas_av, har_fragat=_har_fragat(arende))
        if atgard == "kodande_agent":
            return True
        if atgard == "kontrollfraga":
            v = await self.s.skapa_ka_varv(arende["id"], varv=1, lage="skuggad", skugga=True)
            if v:
                await self.s.andra_ka_varv(v["id"], falt={"skuggans_utfall": {"utfall": "kontrollfraga"}},
                                           kraver_lage=("skuggad",))
                self.logg.append(f"{arende['nummer']}: kontrollfrågan hade ställts (skuggläget)")
            return False
        v = await self.s.skapa_ka_varv(arende["id"], varv=1, skugga=True)
        if v:
            bed = overlamning.bedomning(s, lage)
            skriv = {"utfall": "eskalerad", "skal": kod, **_skuggans_tal(v, {}), **extra}
            await self.overga(arende, v, "underlag_traff", falt={"bedomning": bed, "skuggans_utfall": skriv},
                              eskalering=kod, sorteringen=True)
        return False

    async def _lage(self, arende: dict[str, Any]) -> dict[str, Any]:
        """Ärendets lägesbild med miljöns läge ovanpå (uppgift 2.5), en gång per ärende och runda."""
        nyckel = str(arende.get("id"))
        if nyckel not in self._lagen:
            miljons = await miljolage.las(self.s, arende, settings=self.settings, nu=self.nu,
                                          vyns_antal=await self._vyns_antal(arende))
            self._lagen[nyckel] = miljolage.sammanfoga(arende.get("lage"), miljons)
        return dict(self._lagen[nyckel])

    async def _vyns_antal(self, arende: dict[str, Any]) -> int | None:
        """Hur många rader vyn visade, ur ärendets senaste granskning (rapportens `vyns_antal`,
        K3). None när ingen granskning finns, talet saknas eller granskningarna inte går att läsa:
        då jämförs ingenting, och ingen behörighet påstås."""
        try:
            granskningar = await self.s.list_granskningar(arende["id"])
        except Exception:  # noqa: BLE001 - en läsning som föll är inget fynd
            return None
        rad = (granskningar[0].get("rapport") if granskningar else None) or {}
        antal = rad.get("vyns_antal") if isinstance(rad, dict) else None
        return antal if isinstance(antal, int) and not isinstance(antal, bool) and antal >= 0 else None

    async def _i_underlag(self, arende: dict[str, Any], v: dict[str, Any], varven: list[dict[str, Any]]) -> None:
        if self.pausad:
            return  # underlaget leder till en ny körning: det skrivs när pausen tagits bort
        if kraschrapporter.ar_kraschrapport(arende):
            # Uppgift 8.4: kod skriver underlaget ur felrapporteringens fasta rader, utan modell.
            res = kraschrapporter.underlag_for(arende, varv=int(v["varv"]),
                                               backend_pa=underlag.backend_pa(self.settings))
        else:
            res = await self._kundens_underlag(arende, v)
        if res.underlag is None:
            await self.overga(arende, v, "underlag_traff", eskalering=res.eskalera)
            return
        if res.eskalera:
            await self.overga(arende, v, "underlag_traff", falt={"underlag": res.underlag}, eskalering=res.eskalera)
            return
        # Körningens id och basen skrivs med läget, och starten görs därefter: faller den
        # görs samma start om nästa runda (`_i_kodar`).
        nytt = await self.overga(arende, v, "underlag_klart", falt={
            "underlag": res.underlag, "gren": gren_for(arende["nummer"], v["varv"]), "kodkorning": ny_korning(),
            "bas": await self._bas(v), "forsok": 0,
        })
        if nytt:
            await self._skicka_kodning(arende, nytt, varven)

    async def _kundens_underlag(self, arende: dict[str, Any], v: dict[str, Any]) -> underlag.Resultat:
        """Kundens underlag: modellsteget, maskningen och kontrollen (`underlag.skriv_underlag`)."""
        indata = dict(arende)
        if int(v["varv"]) > 1:
            kommentarer = [h.get("meddelande") for h in arende.get("handelser") or []
                           if h.get("typ") == "utslag" and h.get("meddelande")]
            if kommentarer:
                indata["aterkoppling"] = kommentarer[-1]
        if self.granskare:
            # Kontraktets `lage` och `tidigare` (uppgift 2.5): koder och antal, aldrig kundens värden.
            indata["lage"] = await self._lage(arende)
            indata["lage"]["delas_av"] = await klass.delas_av(
                self.s, arende, indata["lage"], las_lage=self._lage, oppna=self.oppna)
            tidigare = await miljolage.tidigare(self.s, arende)
            if tidigare is None:
                indata["lage"]["kunde_inte_lasas"] = [*indata["lage"].get("kunde_inte_lasas", []), "tidigare"]
            else:
                indata["tidigare"] = tidigare
        # Maskningen (uppgift 3.1 till 3.3, `KA_MASKNING_PA`): kundens ordlista, bara med brytaren på.
        lista = await ordlista.las(self.s, arende) if getattr(self.settings, "ka_maskning_pa", False) is True else None
        return await underlag.skriv_underlag(indata, modell=self.modell, ordlista=lista,
                                             backend_pa=underlag.backend_pa(self.settings))

    async def _bas(self, v: dict[str, Any]) -> str:
        """Varvets bas: commiten på main som kodningen utgår från. Samma i varvets alla körningar."""
        return v.get("bas") or await self.m.github.grenens_topp("main")

    async def _skicka_kodning(self, arende: dict[str, Any], v: dict[str, Any],
                              varven: list[dict[str, Any]] | None = None) -> None:
        """Startar varvets kodning, allt ur varvet. Samma anrop görs om när starten föll. Med
        pausen på startas ingenting: körningens id står på varvet, och köraren känner det inte,
        så samma start görs efter återupptagandet. Gick förra varvet tillbaka från slutkontrollen
        (uppgift 8.1b) följer skälet med som en kod ur kontraktet (`slutkontroll.skal_till_agenten`)."""
        if self.pausad:
            self.logg.append(f"{arende['nummer']} v{v['varv']}: kodningen startas inte, agenten är pausad")
            return
        # Svarspaketet (uppgift 3.4): bara med båda brytarna på, ur ärendets senaste granskning.
        paket = await self.s.hamta_svarspaket(arende["id"]) if granskning.svarspaket_pa(self.settings) else None
        # Profilen (uppgift 5.1) följer med bara när den är backend: kontraktet läser ett uppdrag
        # utan profil som gränssnitt, så att dagens uppdrag inte ändras.
        extra = {"profil": "backend"} if self._profil(v) == "backend" else {}
        await self.m.claude.starta_kodning(
            korning=v["kodkorning"], arendenummer=arende["nummer"], varv=int(v["varv"]), bas=v["bas"],
            underlag=v.get("underlag") or {},
            granskarens_skal=tuple(dict.fromkeys(
                [*((v.get("granskare_utslag") or {}).get("skal") or ()),
                 *slutkontroll.skal_till_agenten(varven, v)])),
            svarspaket=paket, **extra,
        )

    def _profil(self, v: dict[str, Any]) -> str:
        """Varvets profil, räknad ur underlaget och brytaren varje gång den behövs (uppgift 5.1)."""
        return underlag.profil(v.get("underlag"), backend_pa=underlag.backend_pa(self.settings))

    async def _skicka_granskning(self, v: dict[str, Any]) -> None:
        """Startar varvets granskning, allt ur varvet. Samma anrop görs om när starten föll.
        Med pausen på startas ingenting, som för kodningen."""
        if self.pausad:
            self.logg.append(f"v{v['varv']}: granskningen startas inte, agenten är pausad")
            return
        await self.m.claude.starta_granskning(
            korning=v["granskorning"], bas=v["bas"], kodkorning=v["kodkorning"], andring_sha256=v["andring_sha256"],
        )

    async def _i_kodar(self, arende: dict[str, Any], v: dict[str, Any], varven: list[dict[str, Any]]) -> None:
        korning = v.get("kodkorning")
        if not korning:
            # Ett varv i kodar utan körning (skrivet före uppgift 1.3) får sin körning här. Ett
            # återställningsvarv hamnar aldrig här: det börjar i publiceras (uppgift 1.4).
            falt: dict[str, Any] = {"kodkorning": ny_korning(), "bas": await self._bas(v),
                                    "gren": v.get("gren") or gren_for(arende["nummer"], v["varv"])}
            nytt = await self.s.andra_ka_varv(v["id"], falt=falt, kraver_lage=("kodar",))
            if nytt:
                await self._skicka_kodning(arende, nytt, varven)
            return
        try:
            kodning = await self.m.claude.kodningens_lage(korning=korning)
        except KorningSaknas:
            # Starten nådde aldrig köraren: samma id igen, så att det aldrig blir två körningar.
            self.logg.append(f"{arende['nummer']} v{v['varv']}: kodningens start görs om")
            await self._skicka_kodning(arende, v, varven)
            return
        kostnad: dict[str, Any] = {}
        ore = int(kodning.kostnad_ore) if kodning.lage != "pagar" else 0
        if kodning.lage == "fel" and kodning.kod is None and ore <= 0:
            # Körningen dog utan resultat.json: den räknas med körningens hela tak.
            ore = self.tak_ore_korning
        if ore > 0:
            kostnad = {"kostnad_ore": int(v.get("kostnad_ore") or 0) + ore}
        if kodning.lage == "fel":
            skal = tillstand.skal_for_fallen_kodning(v, kodning.kod)
            if skal is not None:
                await self.overga(arende, v, "kodning_fel", falt=kostnad, eskalering=skal)
                return
            # Körningen dog utan kod: ett försök till med en ny körning, i samma läge.
            nytt = await self.s.andra_ka_varv(v["id"], falt={
                "kodkorning": ny_korning(), "forsok": int(v.get("forsok") or 0) + 1, **kostnad,
            }, kraver_lage=("kodar",))
            if nytt:
                self.logg.append(f"{arende['nummer']} v{v['varv']}: kodningen föll, försök {nytt['forsok']}")
                await self._skicka_kodning(arende, nytt, varven)
        elif kodning.lage == "klar" and kodning.andring_sha256:
            # Ändringen ligger som fil hos köraren; ingenting är publicerat. Kontrollsumman som
            # köraren uppger är den som grinden, granskaren och publiceringen prövar mot.
            await self.overga(arende, v, "andring_klar", falt={"andring_sha256": kodning.andring_sha256, **kostnad})

    # -- Ändringsfilen ------------------------------------------------------------

    @staticmethod
    def _summan_stammer(paket: Andringspaket, summa: Any) -> bool:
        """Är paketet exakt den ändring som kontrollsumman gäller? Både körarens uppgift och
        summan dirigenten själv räknar över filen ska stämma (Review Focus 3)."""
        return bool(summa) and paket.sha256 == summa and kontrollsumma(paket.diff) == summa

    async def _prova(self, arende: dict[str, Any], v: dict[str, Any], paket: Andringspaket) -> list[dict[str, str]]:
        """Grindens brister i ändringsfilen och de tre fria texterna, mot ärendets råa text.

        Med varvets profil `backend` (uppgift 5.1) prövar grinden med backendprofilen, och de
        ändrade Python-filerna i backenden läses på varvets bas, så att grinden kan läsa varje
        fil hel. En fil som inte går att läsa saknas, och då fäller grinden ändringen."""
        if self.grind is None:
            return [{"regel": "grinden saknas", "var": "-"}]
        extra: dict[str, Any] = {}
        if self._profil(v) == "backend":
            extra = {"profil": "backend", "bas_filer": await self._bas_filer(paket.diff, v.get("bas") or "")}
        fynd = self.grind(paket.diff, _arendetext(arende), commits=paket.commitrad,
                          text=f"{paket.rubrik}\n\n{paket.text}", **extra)
        # Huvudrepots kontroll av säkerhets- och AI-frågan (INV-PROC-001) undantar aldrig agentens
        # grenar: en text utan avsnitten fälls här, innan något publiceras.
        fynd = [*fynd, *grindens_regler.pr_textens_brister(paket.text)]
        return [{"regel": b.regel, "var": b.var} for b in fynd]

    async def _bas_filer(self, diff: str, bas: str) -> dict[str, str]:
        """De Python-filer i backenden som ändringsfilen rör, som de står på bas. Högst en fil
        mer än grindens tak (fler fäller grinden ändå). En ny fil finns inte på bas och saknas."""
        ut: dict[str, str] = {}
        sokvagar = list(dict.fromkeys(f for f in filer_i_diff(diff) if BACKENDENS_PYTHON.fullmatch(f)))
        for sokvag in sokvagar[:16]:
            try:
                text = await self.m.github.filens_innehall(sokvag, ref=bas)
            except Exception:  # noqa: BLE001 - en fil som inte gick att läsa saknas: grinden fäller
                self.logg.append(f"filen {sokvag} gick inte att läsa på bas")
                continue
            if text is not None:
                ut[sokvag] = text
        return ut

    async def _i_grind(self, arende: dict[str, Any], v: dict[str, Any], varven: list[dict[str, Any]]) -> None:
        # Grinden prövar ändringsfilen hos köraren, inte en ändringsbegäran: ingenting når det
        # publika repot förrän granskaren sagt ja (planen 2026-12-13, uppgift 1.4).
        try:
            paket = await self.m.claude.andringen(korning=v["kodkorning"])
        except KorningSaknas:
            return  # filen har inte nått fram; lägets tidsgräns tar över om den aldrig gör det
        summa = v.get("andring_sha256")
        # Vyerna räknas här, ur filens egna filer: aldrig ur körarens eller agentens uppgift.
        filer = filer_i_diff(paket.diff)
        vyer = vyer_for_filer(filer)
        if not self._summan_stammer(paket, summa):
            brister = [{"regel": "kontrollsumman", "var": "-"}]
        else:
            brister = await self._prova(arende, v, paket)
        # Bildkravet (kontraktets bildkrav.utan_bilder, uppgift 5.2), räknat ur samma filer och
        # varvets profil. Granskningen läser det tillsammans med profilen när utslaget kommer.
        # Profilen grinden prövade med sparas (uppgift 5.3): en ändring som gick igenom backendens
        # profil väntar alltid på en människas merge, också om brytaren slås av efteråt.
        profil = self._profil(v)
        utslag = {"godkand": not brister, "andring_sha256": summa, "vyer": list(vyer), "brister": brister[:50],
                  "utan_bilder": utan_bilder(filer, profil=profil), "profil": profil}
        if brister:
            await self.overga(arende, v, "grind_falld", falt={"grind_utslag": utslag})
            return
        # Kunskapsfilen prövas i sin egen grind (uppgift 5.5). Dess utfall flyttar aldrig varvet. I
        # skuggläget (uppgift 6.1) prövas den inte: den kan aldrig publiceras därifrån.
        try:
            if not tillstand.ar_skugga(v):
                await kunskap.vid_grinden(self, arende, v, paket)
        except Exception:  # noqa: BLE001 - kunskapsfilen får aldrig fälla rättningen
            log.warning("Dirigenten: kunskapsfilen för %s kunde inte prövas.", arende.get("nummer"), exc_info=True)
        nytt = await self.overga(arende, v, "grind_godkand", falt={"grind_utslag": utslag, "granskorning": ny_korning()})
        if nytt:
            await self._skicka_granskning(nytt)

    async def _i_granskas(self, arende: dict[str, Any], v: dict[str, Any], varven: list[dict[str, Any]]) -> None:
        if not v.get("granskorning"):
            nytt = await self.s.andra_ka_varv(v["id"], falt={"granskorning": ny_korning()}, kraver_lage=("granskas",))
            if nytt:
                await self._skicka_granskning(nytt)
            return
        try:
            g = await self.m.claude.granskningens_utslag(korning=v["granskorning"])
        except KorningSaknas:
            self.logg.append(f"{arende['nummer']} v{v['varv']}: granskningens start görs om")
            await self._skicka_granskning(v)
            return
        if g.beslut == "vantar":
            return
        if g.beslut == "fel":
            # Körningen föll, eller lyckades utan ett utslag i fast form: en människa, direkt och inte
            # först av lägets gräns.
            await self.overga(arende, v, "granskning_fel")
            return
        grind = v.get("grind_utslag") or {}
        utslag = {"beslut": g.beslut, "andring_sha256": g.andring_sha256, "vyer": list(g.vyer), "skal": list(g.skal),
                  "prov_forst": g.prov_forst}
        skal: tuple[str, ...] = g.skal
        godkand = g.beslut == "ja"
        backend = self._profil(v) == "backend"
        # Godkännandet gäller exakt den ändringsfil grinden prövade.
        if not v.get("andring_sha256") or g.andring_sha256 != v.get("andring_sha256") \
                or grind.get("andring_sha256") != v.get("andring_sha256"):
            godkand, skal = False, (*skal, "ny_version")
        # Provet som fäller först (uppgift 5.2): en backendändring går vidare bara när ett nytt prov
        # föll mot basen och alla gick mot ändringen. Dirigenten läser utfallet själv, också när
        # granskningen sagt ja, och ett utslag utan utfallet släpper ingenting.
        if backend and g.prov_forst != "faller_forst":
            godkand = False
            if "prov_faller_inte_forst" not in skal:
                skal = (*skal, "prov_faller_inte_forst")
        # Granskaren ska ha sett ändringen: bilder som täcker varje vy som grinden räknade ur filen.
        # Vyn "okand" (en fil utanför tabellen) kan ingen granskning täcka. Undantaget är
        # kontraktets bildkrav: en backendändring som bara rör snajp-support/ kräver inga bilder.
        bildfri = backend and grind.get("utan_bilder") is True
        tackta = set(g.vyer) - {"okand"}
        if godkand and not bildfri and (not g.bilder or not set(grind.get("vyer") or ()) <= tackta):
            godkand, skal = False, (*skal, "bilder_saknas")
        if godkand and tillstand.ar_skugga(v):
            # Skuggläget (uppgift 6.1): flödet slutar här. Det som skulle ha publicerats sparas som
            # koder och tal, och ingenting startas.
            utfall = await self._det_som_hade_publicerats(arende, v, varven, bilder=len(g.bilder))
            await self.overga(arende, v, "granskare_ja", falt={
                "granskare_utslag": utslag, "bilder": list(g.bilder), "skuggans_utfall": utfall})
            return
        if godkand:
            nytt = await self.overga(arende, v, "granskare_ja", falt={"granskare_utslag": utslag, "bilder": list(g.bilder)})
            if nytt:
                await self._publicera(arende, nytt, varven)
                # Kunskapsfilen publiceras bredvid, som en egen ändringsbegäran (uppgift 5.5).
                await self._kunskapen(arende, nytt, far_starta=True)
            return
        utslag["skal"] = list(skal)
        falt: dict[str, Any] = {"granskare_utslag": utslag}
        if tillstand.overgang(v, "granskare_nej").lage == "kodar":
            # Den nya kodningen är en ny körning, skriven med läget före starten.
            falt["kodkorning"] = ny_korning()
        nytt = await self.overga(arende, v, "granskare_nej", falt=falt)
        if nytt and nytt["lage"] == "kodar":
            await self._skicka_kodning(arende, nytt, varven)

    async def _det_som_hade_publicerats(
        self, arende: dict[str, Any], v: dict[str, Any], varven: list[dict[str, Any]], *, bilder: int,
    ) -> dict[str, Any]:
        """Skuggans utfall efter granskarens ja (uppgift 6.1): samma prövning som publiceringen gör
        (kontrollsumman och grinden en gång till), och ändringens form som tal. Bara koder och tal:
        aldrig rubrik, text, commitrad, diffens rader eller grindens brister i klartext.

        `hade_publicerats`: publiceringen hade startats. `publiceringen_hade_fallit`: kontrollsumman
        eller grinden hade fällt den (antalet brister står i `brister`). `andringen_kunde_inte_lasas`:
        ändringsfilen fanns inte längre hos köraren."""
        grind = v.get("grind_utslag") or {}
        utfall: dict[str, Any] = {
            "profil": self._profil(v),
            "vyer": [str(x) for x in grind.get("vyer") or [] if isinstance(x, str)],
            "bilder": int(bilder),
            "kraver_manniskans_merge": self._kraver_manniskans_merge(v, varven),
            **_skuggans_tal(v, {}),
        }
        try:
            paket = await self.m.claude.andringen(korning=v["kodkorning"])
        except Exception:  # noqa: BLE001 - utan filen går inget att räkna: det står i utfallet
            return {"utfall": "andringen_kunde_inte_lasas", **utfall}
        tillagda, borttagna = _rader_i_diff(paket.diff)
        utfall.update({"filer": len(filer_i_diff(paket.diff)), "tillagda": tillagda, "borttagna": borttagna,
                       "kunskapsfil": paket.kunskap is not None})
        if not self._summan_stammer(paket, v.get("andring_sha256")):
            return {"utfall": "publiceringen_hade_fallit", "skal": "kontrollsumman", "brister": 1, **utfall}
        brister = await self._prova(arende, v, paket)
        if brister:
            return {"utfall": "publiceringen_hade_fallit", "skal": "grinden", "brister": len(brister), **utfall}
        return {"utfall": "hade_publicerats", "brister": 0, **utfall}

    # -- Publiceringen -------------------------------------------------------------

    @staticmethod
    def _andringens_kalla(v: dict[str, Any], varven: list[dict[str, Any]]) -> dict[str, Any] | None:
        """Varvet vars ändringsfil varvet publicerar: varvet självt, eller för en återställning
        det senaste tidigare varvet som publicerats. None när en återställning saknar ett sådant."""
        if v.get("slag") != "aterstallning":
            return v
        forra = [x for x in varven if int(x["varv"]) < int(v["varv"]) and x.get("andringsbegaran")
                 and x.get("kodkorning") and x.get("andring_sha256")]
        return max(forra, key=lambda x: int(x["varv"])) if forra else None

    def _kraver_manniskans_merge(self, v: dict[str, Any], varven: list[dict[str, Any]]) -> bool:
        """Ska ändringsbegäran slås ihop av en människa (uppgift 5.3)? Ja för en ändring i
        backendens profil: den profil grinden prövade med, eller den varvet har nu. En
        återställning rör samma filer som varvet den återställer och följer det. Går källan inte
        att hitta väntar ändringen på en människa: hellre en människa för mycket."""
        kalla = self._andringens_kalla(v, varven)
        if kalla is None:
            return True
        grind = kalla.get("grind_utslag") or {}
        return grind.get("profil") == "backend" or self._profil(kalla) == "backend"

    async def _publicera(self, arende: dict[str, Any], v: dict[str, Any], varven: list[dict[str, Any]]) -> None:
        """Startar publiceringen av varvets ändringsfil, efter att filen prövats igen mot
        kontrollsumman (och för en rättning mot grinden). En återställning kör ingen agent: den
        publicerar förra publicerade varvets fil baklänges, med fasta texter utan kundens ord.
        Faller prövningen blir det `publicering_fel` och en människa. Ett skuggat varv publiceras
        aldrig (uppgift 6.1): anropet gör ingenting."""
        nummer = arende["nummer"]
        if tillstand.ar_skugga(v):
            self.logg.append(f"{nummer} v{v['varv']}: publiceras inte, varvet är i skuggläget")
            return
        kalla = self._andringens_kalla(v, varven)
        if kalla is None:
            await self.overga(arende, v, "publicering_fel")
            return
        try:
            paket = await self.m.claude.andringen(korning=kalla["kodkorning"])
        except ArtefaktenHarLoptUt:
            # Ändringsfilen sparas i 90 dagar. Efter det kan flödet inte återställa: en människa.
            self.logg.append(f"{nummer} v{v['varv']}: ändringsfilens artefakt har löpt ut")
            paket = None
        except KorningSaknas:
            paket = None
        if paket is None or not self._summan_stammer(paket, kalla.get("andring_sha256")):
            await self.overga(arende, v, "publicering_fel")
            return
        omvand = kalla is not v
        if omvand:
            forra_varv = int(kalla["varv"])
            rubrik = f"{nummer}: återställer varv {forra_varv}"
            text = aterstallningens_text(nummer, forra_varv)
            commitrad = f"revert(ka): {nummer} varv {forra_varv} återställs"
        else:
            if await self._prova(arende, v, paket):
                await self.overga(arende, v, "publicering_fel")
                return
            rubrik, text, commitrad = paket.rubrik, paket.text, paket.commitrad
        await self.m.github.publicera(
            arendenummer=nummer, varv=int(v["varv"]), bas=kalla["bas"], kodkorning=kalla["kodkorning"],
            andring_sha256=kalla["andring_sha256"], rubrik=rubrik, text=text, commitrad=commitrad, omvand=omvand,
        )

    async def _i_publiceras(self, arende: dict[str, Any], v: dict[str, Any], varven: list[dict[str, Any]]) -> None:
        gren = v.get("gren") or gren_for(arende["nummer"], v["varv"])
        # Publiceringens körning läses innan något startas, och före ändringsbegäran: körningen
        # öppnar ändringsbegäran innan den slutar, så en lyckad körning utan öppen ändringsbegäran
        # betyder att ingen kommer.
        korning = await self.m.github.publiceringens_lage(arendenummer=arende["nummer"], varv=int(v["varv"]))
        if korning == "fel":
            # Arbetsflödet slutade med fel: en människa, direkt och inte först av tidsgränsen.
            await self.overga(arende, v, "publicering_fel")
            return
        nummer = await self.m.github.oppen_andring_for_gren(gren)
        if nummer is None:
            if korning == "saknas":
                # Ingen körning finns: publiceringen startas, en gång. Rundorna efter läser den.
                await self._publicera(arende, v, varven)
            elif korning == "klar":
                # Arbetsflödet slutar grönt utan att öppna en ny ändringsbegäran när en redan
                # finns för grenen, även en stängd. Då kommer ingen öppen: en människa.
                await self.overga(arende, v, "publicering_fel")
            return
        andring = await self.m.github.andring(int(nummer))
        falt = {"andringsbegaran": int(nummer), "version": andring.version, "gren": gren}
        if andring.konflikt and andring.oppen:
            # Grenen utgår från main. En konflikt med development är en människas, och CI körs
            # aldrig på den, så den prövas före kontrollerna (planen 2026-12-13, uppgift 1.4).
            await self.overga(arende, v, "merge_fel", falt=falt)
            return
        if andring.kontroller == "vantar" and andring.oppen:
            return
        if andring.kontroller == "roda" or not andring.oppen:
            # Huvudrepots CI prövar ändringen ihop med development: en röd kontroll är en människas.
            await self.overga(arende, v, "publicering_fel", falt=falt)
            return
        if await self.overga(arende, v, "publicerad", falt=falt):
            await self.m.railway.bygg_forhandsmiljo(arende_id=arende["id"], gren=gren, version=andring.version)

    async def _i_forhandsvisning(self, arende: dict[str, Any], v: dict[str, Any], varven: list[dict[str, Any]]) -> None:
        adress = await self.m.railway.forhandsmiljons_adress(arende_id=arende["id"])
        if adress is None:
            return
        if adress == "fel":
            await self.overga(arende, v, "forhandsvisning_fel")
            return
        if self._kraver_manniskans_merge(v, varven):
            # Backendspåret (uppgift 5.3): ingen automatisk merge. Ändringsbegäran står öppen,
            # kunden ser Rättning pågår och plattformsadmin får en rad med länken och ett mejl.
            nytt = await self.overga(arende, v, "kraver_manniskans_merge", falt={"forhandsvisning_url": adress})
            if nytt:
                try:
                    await self.avisera_vantar(arende, "vantar_manniska")
                except Exception:  # noqa: BLE001 - aviseringen får aldrig fälla flödet
                    log.warning("Aviseringen om %s kunde inte skickas.", arende["nummer"], exc_info=True)
            return
        nytt = await self.overga(arende, v, "forhandsvisning_klar", falt={"forhandsvisning_url": adress})
        if nytt:
            await self._sla_ihop(arende, nytt)

    def _ihopslagningens_falt(self, andring: Any) -> dict[str, Any]:
        """Versionen GitHub visade när ändringsbegäran var ihopslagen, och när dirigenten såg det
        (uppgift 5.4, migration 220). Lika med varvets publicerade version: ingen människa
        ändrade den. Räknaren (`raknaren.py`) räknar ur det, utan att fråga GitHub igen."""
        return {"ihopslagen_version": andring.version, "ihopslagen_at": self.nu}

    async def _i_vantar_manniska(self, arende: dict[str, Any], v: dict[str, Any], varven: list[dict[str, Any]]) -> None:
        """Läser ändringsbegäran och väntar. Ihopslagen av en människa: vidare som en vanlig merge,
        också om hon ändrat den först (det är hennes val). Stängd utan merge: en människa tar
        ärendet med kortet. Öppen, med röda kontroller eller en konflikt: hennes att avgöra.
        Dirigenten startar aldrig en ihopslagning här."""
        andring = await self.m.github.andring(int(v["andringsbegaran"]))
        if andring.ihopslagen:
            await self.overga(arende, v, self._ihopslagen(v, arende), falt=self._ihopslagningens_falt(andring))
        elif not andring.oppen:
            await self.overga(arende, v, "andringsbegaran_stangd")

    def _ihopslagen(self, v: dict[str, Any], arende: dict[str, Any]) -> str:
        """Händelsen när ändringen slagits ihop med development. Med `GRANSKARE_PA` på går en
        rättning till slutkontrollen (uppgift 8.1b) innan kunden får något att testa. En
        återställning går som förut: den har ingen rättning att se. En kraschrapport heller inte
        (uppgift 8.4): slutkontrollen jämför kundens vy med kundens ord, och här finns ingen kund."""
        if self.granskare and (v.get("slag") or "rattning") != "aterstallning" \
                and not kraschrapporter.ar_kraschrapport(arende):
            return "ihopslagen_kontroll"
        return "ihopslagen"

    async def _sla_ihop(self, arende: dict[str, Any], v: dict[str, Any]) -> None:
        """Startar ihopslagningen för exakt den publicerade versionen. Falskt från GitHub (ändringen
        är inte längre den publicerade) ger `merge_fel` och en människa."""
        if not await self.m.github.sla_ihop(int(v["andringsbegaran"]), version=v["version"]):
            await self.overga(arende, v, "merge_fel")

    async def _i_merge(self, arende: dict[str, Any], v: dict[str, Any], varven: list[dict[str, Any]]) -> None:
        andring = await self.m.github.andring(int(v["andringsbegaran"]))
        if andring.ihopslagen and andring.version == v.get("version"):
            await self.overga(arende, v, self._ihopslagen(v, arende), falt=self._ihopslagningens_falt(andring))
            return
        if andring.ihopslagen or not andring.oppen or andring.version != v.get("version"):
            await self.overga(arende, v, "merge_fel")
            return
        # Inte ihopslagen ännu: ihopslagningens körning läses innan något startas.
        korning = await self.m.github.ihopslagningens_lage(int(v["andringsbegaran"]), version=v["version"])
        if korning == "fel":
            # Arbetsflödet vägrade eller föll (en kontroll som inte är grön, en ny commit): en människa.
            await self.overga(arende, v, "merge_fel")
        elif korning == "saknas":
            # Starten nådde aldrig GitHub: den görs en gång. Pågår eller lyckades den väntar
            # dirigenten; ändringsbegäran visar ihopslagningen nästa runda.
            await self._sla_ihop(arende, v)

    # -- Slutkontrollen i kundens vy (uppgift 8.1b) -----------------------------------------

    #: Slutkontrollens utfall och händelsen det ger. Allt annat än `stammer` och `stammer_inte` går
    #: till en människa.
    _SLUTKONTROLLENS_HANDELSE: dict[str, str] = {
        "stammer": "slutkontroll_stammer",
        "stammer_inte": "slutkontroll_stammer_inte",
    }

    async def _i_slutkontroll(self, arende: dict[str, Any], v: dict[str, Any], varven: list[dict[str, Any]]) -> None:
        """Granskaren öppnar ärendets sida i förhandsmiljön, med rättningen och kundens data, och
        jämför med det kunden väntade sig och det som hände (`granskare/slutkontroll.py`). Stämmer
        det går varvet till kunden (Redo att testa). Stämmer det inte går ärendet tillbaka, ett nytt
        varv, i stället för till kunden. Gick det inte att pröva tar en människa ärendet. Utfallet
        sparas på varvet i samma övergång. Pausen håller kontrollen, och rundans tak för
        granskningar gäller som för de andra."""
        if self.pausad:
            return  # granskningen är en start: den görs när pausen tagits bort
        nummer = arende["nummer"]
        if not self.granskare:
            # Brytaren slogs av mitt i: ingen granskning startas, och kunden får ingenting som inte
            # setts. En människa tar ärendet.
            await self.overga(arende, v, "slutkontroll_foll",
                              falt={"slutkontroll": slutkontroll.utan_granskning("brytaren_av")})
            return
        if self.granskningar_kvar <= 0:
            self.logg.append(f"{nummer} v{v['varv']}: väntar på slutkontrollen (rundans tak)")
            return
        self.granskningar_kvar -= 1
        g = await slutkontroll.kontrollera(self.s, arende, self.m.fangst, varv=int(v["varv"]),
                                           settings=self.settings, nu=self.nu, modell=self.slutkontrollmodell)
        utfall = slutkontroll.utfall(g)
        handelse = self._SLUTKONTROLLENS_HANDELSE.get(utfall["utfall"], "slutkontroll_foll")
        self.logg.append(f"{nummer} v{v['varv']}: slutkontrollen {utfall['utfall']}"
                         + (f" ({utfall['skal']})" if utfall.get("skal") else ""))
        await self.overga(arende, v, handelse, falt={"slutkontroll": utfall})

    async def _i_hos_kunden(self, arende: dict[str, Any], v: dict[str, Any], varven: list[dict[str, Any]]) -> None:
        if kraschrapporter.ar_kraschrapport(arende):
            await self._kraschen_hos_kunden(arende, v)
            return
        if tillstand.har_gatt_ut(v, self.nu):
            if await self.overga(arende, v, "tidsgrans"):
                await self.m.railway.riv_forhandsmiljo(arende_id=arende["id"])
            return
        sedan = tillstand._tid(v.get("updated_at"))
        svar = [
            h for h in arende.get("handelser") or []
            if h.get("aktor") == "kund" and h.get("typ") in ("utslag", "utslag_samre")
            and (sedan is None or (tillstand._tid(h.get("tid")) or sedan) >= sedan)
        ]
        if not svar:
            return
        sista = svar[-1]
        if sista.get("typ") == "utslag_samre":
            handelse = "kund_samre"
        elif sista.get("status") == "kund_godkand":
            # Kontrollen i main (uppgift 8.2b): med brytaren på är kundens ja inte slutet. Kundens
            # svar väljer bara händelsen: inget i det når vägen till main (uppgift 8.2).
            handelse = "kund_lost"
            if kontroll_main.main_pa(self.settings):
                hinder = await self._hinder_mot_main(arende, v, varven)
                if hinder is None:
                    handelse = "kund_lost_main"
                else:
                    self.logg.append(f"{arende['nummer']} v{v['varv']}: till main med nästa release ({hinder})")
        else:
            handelse = "kund_inte_riktigt"
        if await self.overga(arende, v, handelse) and handelse in ("kund_lost", "kund_lost_main"):
            await self.m.railway.riv_forhandsmiljo(arende_id=arende["id"])

    async def _kraschen_hos_kunden(self, arende: dict[str, Any], v: dict[str, Any]) -> None:
        """Ingen kund svarar på en kraschrapport (uppgift 8.4). Kommer samma fel igen efter
        ihopslagningen är det som kundens "inte riktigt"; har det inte kommit igen på
        `tillstand.SVARSTID` är det som kundens ja. Kontrollen i main gäller bara kundens ja."""
        if kraschrapporter.kom_igen(arende, sedan=v.get("updated_at")):
            self.logg.append(f"{arende['nummer']} v{v['varv']}: kraschen kom igen")
            await self.overga(arende, v, "kund_inte_riktigt")
            return
        if tillstand.har_gatt_ut(v, self.nu) and await self.overga(arende, v, "kund_lost"):
            self.logg.append(f"{arende['nummer']} v{v['varv']}: kraschen har inte kommit igen")
            await self.m.railway.riv_forhandsmiljo(arende_id=arende["id"])

    # -- Kontrollen i main (uppgift 8.2b) ---------------------------------------------

    async def _hinder_mot_main(self, arende: dict[str, Any], v: dict[str, Any],
                               varven: list[dict[str, Any]]) -> str | None:
        """Varför rättningen inte går till main som en egen ändringsbegäran (`main_vagen.hinder`),
        eller None. Filerna läses ur den granskade ändringsfilen och prövas mot kontrollsumman;
        låsen ur ärendets läge i den här miljön. En läsning som faller är ett hinder."""
        filer: list[str] | None = None
        try:
            paket = await self.m.claude.andringen(korning=v["kodkorning"]) if v.get("kodkorning") else None
        except (ArtefaktenHarLoptUt, KorningSaknas):
            paket = None
        except Exception:  # noqa: BLE001 - en fil som inte går att läsa går inte till main
            log.warning("Vägen till main: ändringsfilen för %s gick inte att läsa.", arende.get("nummer"), exc_info=True)
            paket = None
        if paket is not None and self._summan_stammer(paket, v.get("andring_sha256")):
            filer = filer_i_diff(paket.diff)
        lage: dict[str, Any] | None = None
        # Låsen läses i miljön dirigenten kör i. Bara i en miljö byggd ur main är de mains lås.
        if kontroll_main.miljons_version(self.settings) is not None:
            try:
                lage = await self._lage(arende)
            except Exception:  # noqa: BLE001 - ett läge som inte går att läsa: låsen är inte prövade
                log.warning("Vägen till main: läget för %s gick inte att läsa.", arende.get("nummer"), exc_info=True)
                lage = None
        return main_vagen.hinder(slag=v.get("slag") or "rattning", backend=self._kraver_manniskans_merge(v, varven),
                                 filer=filer, lage=lage)

    async def _oppna_mot_main(self, arende: dict[str, Any], v: dict[str, Any]) -> None:
        """Vägen till produktion (uppgift 8.2): öppnar ändringsbegäran mot main för rättningen som
        kunden svarat ja till, en gång, och skriver dess nummer på varvet. Indata byggs bara ur
        varvets egna fält (`main_vagen.indata`). Publiceringens körning och ändringsbegäran läses
        innan något startas, som i `_i_publiceras`. Ingenting slås ihop härifrån."""
        indata = main_vagen.indata(arende, v)
        if indata is None:
            await self.overga(arende, v, "main_publicering_fel")
            return
        nummer, varv = indata["arendenummer"], indata["varv"]
        korning = await self.m.github.publiceringens_lage(arendenummer=nummer, varv=varv, main=True)
        if korning == "fel":
            # Arbetsflödet vägrade (commiten var inte rättningen i development, basen inte i main)
            # eller föll: en människa, direkt.
            await self.overga(arende, v, "main_publicering_fel")
            return
        pr = await self.m.github.andring_mot_main(mains_namn(nummer, varv))
        if pr is None:
            if korning == "saknas":
                if self.pausad:
                    self.logg.append(f"{nummer} v{varv}: ändringsbegäran mot main öppnas inte (pausad)")
                    return
                # Rättningen i development prövas igen före starten: ihopslagen, och den publicerade.
                utv = await self.m.github.andring(indata["nummer"])
                if not utv.ihopslagen or utv.version != indata["commit"]:
                    await self.overga(arende, v, "main_publicering_fel")
                    return
                await self.m.github.publicera_main(**indata)
                self.logg.append(f"{nummer} v{varv}: ändringsbegäran mot main startad")
            elif korning == "klar":
                # Arbetsflödet slutar grönt utan ändringsbegäran när commiten redan finns i main (en
                # release hann före). Annars kommer ingen: en människa.
                if await self.m.github.innehaller(topp=await self.m.github.grenens_topp(kontroll_main.MAINS_GREN),
                                                  version=indata["commit"]):
                    await self.overga(arende, v, "main_ihopslagen")
                else:
                    await self.overga(arende, v, "main_publicering_fel")
            return
        andring = await self.m.github.andring(pr)
        if andring.version != indata["commit"]:
            # Grenen bär något annat än commiten som slogs ihop i development: en människa.
            await self.overga(arende, v, "main_publicering_fel", falt={"main_andringsbegaran": pr})
            return
        if await self.s.andra_ka_varv(v["id"], falt={"main_andringsbegaran": pr}, kraver_lage=("vantar_main",)):
            self.logg.append(f"{nummer} v{varv}: ändringsbegäran #{pr} mot main väntar på en människa")
            try:
                await self.avisera_vantar(arende, "vantar_main")
            except Exception:  # noqa: BLE001 - aviseringen får aldrig fälla flödet
                log.warning("Aviseringen om %s kunde inte skickas.", nummer, exc_info=True)

    async def _i_vantar_main(self, arende: dict[str, Any], v: dict[str, Any], varven: list[dict[str, Any]]) -> None:
        """Läser ändringsbegäran mot main och väntar. Utan nummer öppnas den (uppgift 8.2,
        `_oppna_mot_main`), och lägets sju dagar gäller. Ihopslagen: kontrollen i main. Stängd
        utan merge: en människa tar ärendet med kortet. Dirigenten slår aldrig ihop mot main."""
        nummer = v.get("main_andringsbegaran")
        if not isinstance(nummer, int) or isinstance(nummer, bool) or nummer <= 0:
            await self._oppna_mot_main(arende, v)
            return
        andring = await self.m.github.andring(nummer)
        if andring.ihopslagen:
            await self.overga(arende, v, "main_ihopslagen")
        elif not andring.oppen:
            await self.overga(arende, v, "main_stangd")

    async def _driftsatt_i_main(self, version: str) -> bool | None:
        """Är ihopslagningen driftsatt i miljön granskaren ser? False när miljön inte är byggd ur
        main: där blir det aldrig sant. None när versionen som körs inte innehåller den än, eller
        GitHub inte svarar: varvet väntar, under lägets tidsgräns."""
        topp = kontroll_main.miljons_version(self.settings)
        if topp is None:
            return False
        try:
            return True if await self.m.github.innehaller(topp=topp, version=version) else None
        except Exception:  # noqa: BLE001 - en läsning som föll är inget fynd: nästa runda
            log.warning("Kontrollen i main: driftsättningen gick inte att läsa.", exc_info=True)
            return None

    async def _i_kontroll_main(self, arende: dict[str, Any], v: dict[str, Any], varven: list[dict[str, Any]]) -> None:
        """Kontrollen i main. När versionen är driftsatt ser granskaren kundens sida, och de fem
        villkoren prövas (`kontroll_main.villkor`). Utfallet sparas på varvet i samma övergång. Alla
        håller: `lost` med kundens status `i_main`. Annars en människa med kortet."""
        if self.pausad:
            return  # granskningen är en start: den görs när pausen tagits bort
        nummer = arende["nummer"]
        if v.get("main_andringsbegaran"):
            andring = await self.m.github.andring(int(v["main_andringsbegaran"]))
            version = andring.ihopslagen_som if andring.ihopslagen else None
        else:
            # Commiten fanns redan i main när ändringsbegäran skulle öppnas (uppgift 8.2): det är
            # den versionen som ska vara driftsatt.
            version = v.get("version")
        driftsatt = await self._driftsatt_i_main(version) if kontroll_main.ar_sha(version) else False
        if driftsatt is None:
            self.logg.append(f"{nummer} v{v['varv']}: väntar på driftsättningen i main")
            return
        granskningen: dict[str, Any] | None = None
        lage: dict[str, Any] = {}
        delas_av: Any = None
        if driftsatt:
            if self.granskningar_kvar <= 0:
                self.logg.append(f"{nummer} v{v['varv']}: väntar på granskningen i main (rundans tak)")
                return
            self.granskningar_kvar -= 1
            granskningen = await granskning.granska(self.s, arende, self.m.fangst, settings=self.settings,
                                                    nu=self.nu, modell=self.granskningsmodell)
            # Läget läses om efter granskningen, i main, och klassen räknar andra kunder i dag.
            self._lagen.pop(str(arende.get("id")), None)
            lage = await self._lage(arende)
            delas_av = await klass.delas_av(self.s, arende, lage, las_lage=self._lage, oppna=self.oppna)
        nu_arende = await self.s.hamta_plattformsarende(arende["id"]) or arende
        utfall = kontroll_main.villkor(driftsatt=bool(driftsatt), granskning=granskningen, lage=lage,
                                       delas_av=delas_av, arende=nu_arende, varv=v)
        handelse = "main_kontroll_ja" if utfall["utfall"] == "ja" else "main_kontroll_nej"
        self.logg.append(f"{nummer} v{v['varv']}: kontrollen i main "
                         + ", ".join(f"{n}={'ja' if utfall[n] else 'nej'}" for n in kontroll_main.VILLKOR))
        await self.overga(arende, v, handelse, falt={"main_kontroll": utfall})


async def kor(
    storage: Any,
    motparter: Motparter | None,
    *,
    settings: Any = None,
    nu: datetime | None = None,
    avisera: Avisera | None = None,
    grind: Grind | None = None,
    modell: underlag.Modell | None = None,
    avisera_sparr: AviseraSparr | None = None,
    granskningsmodell: Any = None,
    avisera_sortering: Avisera | None = None,
    avisera_vantar: Avisera | None = None,
    kunskapens_grind: Grind | None = None,
    slutkontrollmodell: Any = None,
) -> list[str]:
    """En runda över kundens öppna ärenden. Returnerar vad som hände, en rad per steg.

    Gör ingenting när KA_PA är av, motparter saknas eller inställningarna inte går att läsa.
    En inskjuten `avisera` tar också sorteringens överlämningar, om inte `avisera_sortering`
    ges; utan någon av dem har sorteringen sin egen avisering (`_avisera_sortering`). Samma
    sak för raden "väntar på dig" (`avisera_vantar`, `_avisera_vantar`, uppgift 5.3)."""
    from ..config import get_settings
    from ..demoforfragan import far_lamnas_till_agent
    from ..granskare.session import granskare_pa

    settings = settings or get_settings()
    if not getattr(settings, "ka_pa", False) or motparter is None:
        return []
    nu = nu or datetime.now(timezone.utc)
    try:
        installningar = await storage.hamta_ka_installningar()
    except Exception:  # noqa: BLE001 - utan pausen vet dirigenten inte om den får arbeta
        log.warning("Dirigenten: inställningarna gick inte att läsa, rundan hoppas över.", exc_info=True)
        return []
    pausad = bool(installningar.get("pausad"))
    sparr = await _las_sparr(storage, installningar, nu=nu, settings=settings,
                             avisera_sparr=avisera_sparr or _avisera_sparr)
    kundens = [
        # Bara kundens egna, öppna ärenden ur frågan, inte de 200 senaste av alla:
        # systemets ärenden (stoppade utskick) trängde förut ut kundens rapporter ur
        # fönstret (granskningen 2026-12-06, M2). Klassens och beskedets systemärenden tas
        # därför aldrig, och det är avsikten: de har ingen kundsida att granska, så
        # sorteringen hade bara kunnat säga oklart, och rättningen ändrar vad flera kunder ser
        # och är Snajps beslut. De står hos en människa i listan Felrapporter (`klass.py`).
        a for a in await storage.list_plattformsarenden(limit=200, kalla="kund", oppna=True)
        if a.get("kalla") == "kund" and a.get("ingang") in KUNDINGANGAR
        and far_lamnas_till_agent(a) and a.get("status") != "stangd"
    ]
    # Appens egna kraschrapporter (uppgift 8.4, `kraschrapporter.py`). Läses också med brytaren
    # av, så att en påbörjad drivs vidare till slutet; en ny tas bara med brytaren på och när
    # regeln släpper den (`far_tas`), se nedan.
    # Bara felrapporteringens egna ur frågan: systemets övriga öppna ärenden (stoppade utskick)
    # får inte tränga ut en kraschrapport ur fönstret, samma skäl som för kundens ovan.
    krascher = [a for a in await storage.list_plattformsarenden(
                    limit=200, kalla="system", oppna=True, rapportor_user_id=kraschrapporter.felrapport.FELRAPPORTOR)
                if kraschrapporter.ar_kraschrapport(a) and a.get("status") != "stangd"]
    arenden = [*kundens, *krascher]
    # Kunskapsfiler som väntar i ärenden utanför listan (stängda): de läses ändå (uppgift 5.5).
    oppna_id = {a["id"] for a in arenden}
    kunskaper = [v for v in await storage.list_ka_varv_med_kunskap(lagen=kunskap.VANTANDE)
                 if v["arende_id"] not in oppna_id] if kunskap.kunskap_pa(settings) else []
    # Människans väg ur git (uppgift 6.4): protokollen vars ärende en människa gjort klart. Bara
    # läsningar, bakom sin egen brytare, och ett fel här fäller aldrig rundan.
    vagens: list[str] = []
    if manniskans_vag.pa(settings):
        try:
            vagens = await manniskans_vag.fyll_ur_git(storage, motparter.github, nu=nu)
        except Exception:  # noqa: BLE001 - människans väg får aldrig fälla rundan
            log.warning("Dirigenten: människans väg kunde inte fyllas.", exc_info=True)
    if not arenden and not kunskaper:
        return vagens
    alla = await storage.list_ka_varv(arende_ids=[a["id"] for a in arenden]) if arenden else []
    per_arende: dict[str, list[dict[str, Any]]] = {}
    for varv in alla:
        per_arende.setdefault(varv["arende_id"], []).append(varv)
    # En brytare som är av tar inga nya, men det som redan har ett varv drivs vidare (uppgift 8.4).
    krasch_pa, backend = kraschrapporter.pa(settings), underlag.backend_pa(settings)
    krascher = [a for a in krascher
                if a["id"] in per_arende or (krasch_pa and kraschrapporter.far_tas(a, backend_pa=backend))]
    if kraschrapporter.bara_kraschrapporter(settings):
        kundens = [a for a in kundens if a["id"] in per_arende]
    arenden = [*kundens, *krascher]
    idag = nu.astimezone(_SVERIGE).date().isoformat()
    tagna_idag: dict[str, int] = {}
    for a in arenden:
        forsta = next((x for x in per_arende.get(a["id"], []) if int(x["varv"]) == 1), None)
        # Ett skuggat varv (uppgift 6.1) räknas inte mot kundens tak.
        if forsta and _dag(forsta.get("created_at")) == idag and not _sorterad_till_manniska(forsta) \
                and not tillstand.ar_skugga(forsta):
            kund = str(a.get("kund_workspace_id"))
            tagna_idag[kund] = tagna_idag.get(kund, 0) + 1
    dirigent = Dirigent(
        storage, motparter, nu=nu, avisera=avisera or _avisera_admin,
        grind=grind if grind is not None else las_grind(), modell=modell,
        pausad=pausad, pausad_at=installningar.get("pausad_at"), aterupptagen=installningar.get("aterupptagen_at"),
        sparr=sparr,
        tak_ore_korning=int(getattr(settings, "ka_tak_ore_korning", TAK_ORE_KORNING)),
        granskare=granskare_pa(settings),
        settings=settings,
        granskningsmodell=granskningsmodell,
        avisera_sortering=avisera_sortering or (avisera if avisera else _avisera_sortering),
        avisera_vantar=avisera_vantar or (avisera if avisera else _avisera_vantar),
        kunskapens_grind=kunskapens_grind if kunskapens_grind is not None else las_kunskapens_grind(),
        slutkontrollmodell=slutkontrollmodell,
    )
    # Klassen (uppgift 2.5) räknar kunder: kraschrapporterna hör inte dit.
    dirigent.oppna = kundens
    # Kundens ärenden först, äldst först; sedan kraschrapporterna i regelns ordning (uppgift 8.4).
    for a in [*sorted(kundens, key=lambda x: str(x.get("created_at"))), *kraschrapporter.ordning(krascher)]:
        try:
            await dirigent.ett_arende(a, per_arende.get(a["id"], []), tagna_idag)
        except tillstand.OgiltigOvergang:
            log.warning("Dirigenten: ogiltig övergång för %s.", a.get("nummer"), exc_info=True)
        except Exception:  # noqa: BLE001 - ett ärende får aldrig fälla rundan
            log.warning("Dirigenten: %s kunde inte drivas vidare.", a.get("nummer"), exc_info=True)
    for v in kunskaper:
        try:
            arende = await storage.hamta_plattformsarende(v["arende_id"])
            if arende is None:
                continue
            stoppat = tillstand.ar_stoppat(await storage.list_ka_varv(arende_ids=[v["arende_id"]]))
            await dirigent._kunskapen(arende, v, far_starta=not stoppat)
        except Exception:  # noqa: BLE001 - en kunskapsfil får aldrig fälla rundan
            log.warning("Dirigenten: en kunskapsfil kunde inte drivas vidare.", exc_info=True)
    return [*vagens, *dirigent.logg]


async def _las_sparr(
    storage: Any, installningar: dict[str, Any], *, nu: datetime, settings: Any, avisera_sparr: AviseraSparr,
) -> str | None:
    """Spärren som gäller den här rundan, räknad ur alla ärendens varv sedan månadens början
    (och säkringens fönster). En ny spärr skrivs i inställningarna och aviseras en gång; en
    spärr som inte längre gäller tas bort. Går varven inte att läsa tas inga nya ärenden
    den rundan: taken kan inte prövas, och en fallen läsning får aldrig släppa en spärr."""
    try:
        sedan = min(manadens_start(nu), nu - SAKRINGENS_FONSTER)
        sparr = sparr_for(await storage.list_ka_varv_sedan(sedan=sedan), nu=nu, installningar=installningar,
                          settings=settings)
    except Exception:  # noqa: BLE001 - utan taken tas inga nya ärenden
        log.warning("Dirigenten: taken gick inte att räkna, inga nya ärenden den här rundan.", exc_info=True)
        return installningar.get("sparr") or "taken_okanda"
    if sparr == installningar.get("sparr"):
        return sparr
    try:
        await storage.andra_ka_installningar(falt={"sparr": sparr, "sparr_at": nu if sparr else None})
    except Exception:  # noqa: BLE001 - spärren gäller ändå den här rundan
        log.warning("Dirigenten: spärren %s kunde inte sparas.", sparr, exc_info=True)
        return sparr
    if sparr:
        log.warning("Dirigenten tar inga nya ärenden: %s.", sparr)
        try:
            await avisera_sparr(sparr)
        except Exception:  # noqa: BLE001 - aviseringen får aldrig fälla flödet
            log.warning("Aviseringen om spärren %s kunde inte skickas.", sparr, exc_info=True)
    return sparr


async def stoppa(storage: Any, arende_id: str, *, av: str) -> dict[str, Any] | None:
    """Plattformsadmin stoppar ärendet: det aktuella varvet blir `stoppad`, eller ett
    stoppat varv skapas om inget finns. Dirigenten tar aldrig ärendet igen. Ingen
    motpart anropas här; en förhandsmiljö rivs för hand tills L8 finns."""
    arende = await storage.hamta_plattformsarende(arende_id)
    if arende is None:
        return None
    varven = await storage.list_ka_varv(arende_ids=[arende_id])
    v = tillstand.aktuellt(varven)
    if v is None:
        await storage.skapa_ka_varv(arende_id, varv=1, lage="stoppad")
    elif v["lage"] not in tillstand.SLUTLAGEN:
        await storage.andra_ka_varv(v["id"], falt={"lage": "stoppad"}, kraver_lage=(v["lage"],))
    elif v["lage"] != "stoppad":
        await storage.skapa_ka_varv(arende_id, varv=int(v["varv"]) + 1, lage="stoppad")
    await storage.andra_plattformsarende(
        arende_id,
        status=arende["status"],
        handelse={"typ": "status", "meddelande": "Den kodande agenten stoppades.", "synlig_for_kund": False,
                  "aktor": av},
    )
    return {"arende_id": arende_id, "varv": await storage.list_ka_varv(arende_ids=[arende_id])}
