#!/usr/bin/env python
"""Snajps egna produkter, målsegment och Iris-formulering. Idempotent.

    python scripts/snajp_malgrupp.py --env development                  # visar planen
    python scripts/snajp_malgrupp.py --env development --apply
    python scripts/snajp_malgrupp.py --env development --kund kund-1a2b3c4d --apply

Skälet (2026-10-06): provkörningen 2026-10-05 sökte utan målgrupp, drog mot bygg
och skolor, och utkasten räknade upp alla tre agenterna. Snajp säljer två
produkter till olika segment. Här står vilka, i den form Iris läser dem:

Kvittohanteraren är borttagen ur listan sedan 2026-10-17 (Sebbe): den står på
is, säljs inte och ska inte förekomma i Iris utkast. Admin använder den som
vanligt. Ta tillbaka den här, i SEGMENT och i ERBJUDANDEN när den ska säljas
igen (lib/routes.ts: VILANDE_PRODUKTER styr arbetsytan).

  * settings.produkter  — researchen väljer EN produkt per bolag
  * settings.segment    — rangordnade målsegment; en körning utan filter söker i dem
  * settings.offentlig_sektor = false — bara privata bolag
  * ICP:ns storlek, settings.webbplats_kravs och settings.behov — vilka bolag
    Iris väljer bort (Sebbe 2026-10-30, se STORLEK nedan)
  * settings.malgruppsgrind och settings.nyckeltalssignaler — hårda
    uteslutningar på registerdata och signaler ur bokslutet (Sebbe 2026-12-15)
  * kundinstruktionen för Iris — hur Snajp presenterar sig i utkastets mall
  * erbjudandena         — piloten i form A och B, lika viktade (Anton 2026-10-25),
    och struktur B:s korta utfall per produkt (Sebbe 2026-11-05)

Segmenten kommer ur Antons tabell 2026-10-06 (utbildning, e-handel, bygg,
konsult och byrå) plus fyra förslag (markerade nedan). Max sex segment ryms i
profilen; de med starkast passform för Iris går först, eftersom det är Iris
som söker dem. Ändra listan här och kör om.

Torrkörningen läser och visar, och skriver ingenting. --apply mintar en
kundnyckel via /api/keys (samma mönster som livrustning_produktkontext.py) och
skriver. Nycklar läses ur .env.deploy och skrivs aldrig ut.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from seed_demo import Api, deploy_env  # noqa: E402

PRODUKTER = [
    {
        "namn": "Iris, leadsagenten",
        # Sebbe 2026-10-29: effektiviseringen först, så att mottagaren förstår
        # tidigt att prospekteringen går fortare, och en inblick i hur enkelt.
        "nytta": "effektiviserar prospekteringen: hittar och kvalificerar nya företagskunder efter er idealkund och skriver färdiga första mejl som ni själva godkänner innan något skickas, så att tiden går till samtal i stället för research",
    },
    {
        "namn": "Supportagenten",
        "nytta": "effektiviserar kundhanteringen: svarar direkt på återkommande kundfrågor i chatt och mejl dygnet runt, ur företagets egen kunskapsbas, och lämnar över till en människa när den inte säkert kan svara, så att teamet slipper svara på samma frågor om och om igen",
    },
]

#: Bäst först. `varfor` är en mening om varför segmentet passar och vilken
#: produkt som bär det. (förslag) = inte i Antons tabell, Claudes förslag.
SEGMENT = [
    {"bransch": "utbildningsföretag", "varfor": "Kurs- och utbildningsföretag inom säkerhet, certifiering och arbetsmiljö säljer till företag och får många frågor om datum, intyg och bokning: Iris och Supportagenten."},
    {"bransch": "konsultbolag", "varfor": "Konsult- och byråbolag lever på nya företagskunder: Iris."},
    {"bransch": "fastighetsservice", "varfor": "(förslag) B2B-tjänster med serviceavtal, som fastighetsservice, städ och larm, säljer till företag och får återkommande ärenden: Iris och Supportagenten."},
    {"bransch": "IT-konsulter", "varfor": "(förslag) Små IT- och SaaS-bolag med företagskunder behöver nya kunder och har supportfrågor: Iris och Supportagenten."},
    {"bransch": "grossister", "varfor": "(förslag) Grossister och B2B-handel har företagskunder och orderfrågor: Iris och Supportagenten."},
]

#: Sebbe 2026-10-30: bolag med upp till 200 anställda (förut 1–49) och utan
#: krav på webbplats, men riktiga företag som behöver kunder. Större bolag
#: fälls i förfiltret, registerfiltret och kvalificeringsgrinden (ICP:ns
#: size). Utan sajt räcker registrets bolags-e-post och registeruppgifterna
#: blir källmaterial (merinfo.fordela, leads_research_v2). Behovskravet
#: ersätter produktmatchningens fråga, som fällde 256 av 365 bortvalda
#: (development 2026-10-30), bland dem takläggare och byggfirmor.
#: Sebbe 2026-12-15: högst 50 anställda (SR Energy AB, 29 anställda i en koncern
#: på 17 bolag, kom igenom 1–200). Grinden (app/leads/malgruppsgrind.py) fäller
#: dessutom stora koncerner, finansägda bolag och icke säljdrivna branscher före
#: Jev och Gemini, och behovskravet kräver en signal på ett av två behov.
STORLEK = {"anstallda_min": 1, "anstallda_max": 50}
WEBBPLATS_KRAVS = False
BEHOV = (
    "Bolaget lever på att sälja och skaffa nya kunder, eller har återkommande "
    "kundkontakt eller ärendeflöde som Supportagenten kan avlasta"
)
MALGRUPPSGRIND = {"aktiv": True, "anstallda_max": 50, "koncern_max_bolag": 5, "utlandsk_moder": True}
NYCKELTALSSIGNALER = True

MARKOR = "## Så presenterar sig Snajp i Iris utkast"
IRIS_INSTRUKTION = f"""{MARKOR}

- Erbjud den produkt researchen valt, och bara den. Nämn aldrig de andra agenterna.
- Produktvalet: fastighetsbolag och förvaltare (bostäder eller lokaler) får Supportagenten, för hyresgästernas frågor och ärenden; byggföretag och hantverkare får Iris, för nya uppdrag. Andra bolag får den produkt som täcker det som rimligtvis tar mest tid hos dem.
- Nämn aldrig kvitton, bokföring eller Kvittohanteraren: den säljs inte just nu.
- Struktur B (det korta mejlet) följer blocket "Mejlets struktur: B" och förebilderna där: kort, rakt på, och mejlet slutar med frågan. Reglerna nedan om avslutet, frågan i erbjudandets form B, meningen efter ingången och ingången gäller struktur A; resten gäller båda.
- Avsluta med erbjudandets handling enligt villkoren under "Erbjudandet i det här mejlet", som en vardaglig inbjudan. Aldrig "Svara X så gör vi Y" och aldrig med en fråga.
- Kalla Iris "vår agent Iris" första gången och sedan "Iris". Aldrig "Iris, leadsagenten", "leadsagenten Iris", "Vår Iris" eller "hon".
- Iris hittar och kvalificerar nya företagskunder och skriver första mejlet till dem. Iris hittar aldrig tomter, investerare, leverantörer eller personal.
- Frågan i erbjudandets form B ("Piloten, form B", inte struktur B): för Iris om det tar mest tid att hantera de förfrågningar som redan kommer in eller att hitta nya kunder; för Supportagenten om det tar mest tid att gå igenom kundmejlen eller att sitta i supportchattarna. Inga andra moment.
- Mejlet är varmt och informerande, aldrig säljigt eller pushande. I meningen efter ingången (produktmeningen i struktur A) ska mottagaren förstå att agenten effektiviserar deras arbete: för Iris att hitta nya kunder (prospekteringen), för Supportagenten kundhanteringen. Säg det med vad de får och hur enkelt det är, i samma mening (Iris: tar fram sådana bolag åt dem och skriver första mejlet, som de godkänner innan något skickas; Supportagenten: svarar utifrån deras egen information). "Effektiviserar prospekteringen" eller "effektiviserar kundhanteringen" får stå en gång.
- Ingången säger det konkreta i deras vardag som agenten tar vid ifrån, skrivet till dem och aldrig som en beskrivning av bolaget ("[Bolaget] erbjuder …"): för Iris vilka kunder de säljer till, så konkret som underlaget tillåter (bransch, ort), så att Iris kan ta fram fler sådana; för Supportagenten vad deras kunder (hyresgäster, medlemmar) hör av sig om. Aldrig vad deras kunder förväntar sig eller kräver, aldrig att frågorna växer eller tar tid från något, och aldrig en fråga om hur de ska hinna eller kunna klara något.
- Rabatten är "upp till 50 %" för den som stannar efter piloten, aldrig "50 %" rakt av.
"""

#: Erbjudandena (A/B, app/leads/erbjudanden.py), Antons beslut 2026-10-10: alla
#: tre aktiva och lika viktade, villkor per produkt. Siffrorna är preliminära
#: uppskattningar tills vi har egna mätdata; det står med finstil i
#: användarvillkoren (app/villkor), aldrig i mejlen. Ändras i Iris
#: inställningar › Erbjudanden, eller här och kör om.
#: Gratisprovet för Supportagenten går via svar på mejlet (frågorna bifogade)
#: och hanteras för hand tills demolänken finns: ingen kunskapsbas behöver kopplas.
IRIS, SUPPORT = (p["namn"] for p in PRODUKTER)
#: Antons villkor 2026-10-25: piloten i varje mejl, inga fler detaljer, och
#: avslutet en vardaglig inbjudan till demon eller en kostnadsfri genomgång.
#: Kort (2026-10-25): piloten och avslutet tog 60 av 105–150 ord i provet.
#: Sebbe 2026-10-29: "upp till 50 % rabatt om du stannar efteråt", och demon
#: kräver ingen inloggning (app/demo): mottagaren testar direkt.
#: Anton 2026-11-06 (förslag 1): piloten i en eller två korta meningar och
#: handlingen i en, så att A ryms i 80 ord; "med alla funktioner" är borta.
#: Första meningen är den struktur B bär (utkaststruktur.kort_villkor), och
#: dess siffror (20, tre månader) är desamma som förut.
#: Anton 2026-11-30: provperioden är två månader, inte tre, i alla erbjudanden
#: och mejl. Utkast som redan skrivits med tre hålls av sändvägens spärr och
#: skrivs om med scripts/provperiod_i_utkast.py.
_PILOT = (
    "Just nu tar vi in 20 företag i en kostnadsfri pilot av {agent} i två månader. "
    "Den som stannar efteråt får upp till 50 % rabatt. Handling: titta gärna på demon på snajp.se/demo, "
    "eller svara på mejlet för en kostnadsfri genomgång."
)
#: Kortnamnet i texten ("Iris", inte "Iris, leadsagenten"): Anton 2026-10-25 om
#: mejlen som "berättar om 'leadsagenten' helt utan kontext".
_PILOTER = {agent: _PILOT.format(agent=agent.split(",")[0]) for agent in (IRIS, SUPPORT)}
#: Ämnesraderna per produkt (Sebbe 2026-10-29), i du-form: koden väljer en
#: per mejl och skriver om den till ni-form när mottagaren inte är namngiven
#: (app/leads/erbjudanden.py:valj_amne). Den första i varje lista är den
#: starkaste och står i ungefär vart tredje mejl.
AMNEN = {
    IRIS: [
        "Effektivisering av prospektering",
        # Tidsvinst i sökandet
        "Sluta leta efter kunder, låt dem hittas åt dig",
        "Från timmar av research till minuter",
        "Din säljare ska sälja, inte googla bolag",
        "Researchen är klar innan kaffet är slut",
        "Mer tid till samtal, mindre tid i Excel",
        "Den tråkiga delen av prospekteringen, automatiserad",
        # Träffsäkerhet och idealkund
        "Rätt företag, rätt tidpunkt, varje morgon",
        "Bara bolag som matchar din idealkund",
        "Slipp leadlistor som inte leder någonvart",
        "Vilka bolag i din bransch växer just nu?",
        "Nya företagskunder som redan passar din profil",
        "Träffsäker prospektering, utan gissningar",
        # Signaler och timing
        "Vi märker när ett bolag är redo att köpa",
        "Nyanställd säljchef hos din målgrupp? Du vet det först",
        "Kontakta bolaget medan nyheten fortfarande är färsk",
        "Prospektering som styrs av vad som händer, inte av magkänsla",
        "Ett bolag rekryterar eller expanderar. Du får veta samma dag",
        # Skalbarhet och pipeline
        "En full säljpipeline utan extra researchtjänster",
        "Fyll pipen utan att öka bemanningen",
        "Hur hittar du dina nästa 50 kunder?",
        "Så får ditt team jämnare flöde av nya leads",
        "Samma säljteam, fler kvalificerade samtal",
        # Frågor som väcker nyfikenhet
        "Hur lång tid tar det dig att hitta en ny kund?",
        "Vad kostar en timme av ditt säljteams researchtid?",
        "Hur vet du vilka bolag du borde ringa i dag?",
        "Skulle du vilja ha dina nästa leads färdiga i morgon bitti?",
    ],
    SUPPORT: [
        "Support 24/7 för dina kunder",
        "Svar till dina kunder, även klockan 03:00",
        "Halvera din supportkö utan att anställa",
        "Kunder som får svar direkt blir kvar längre",
        "Slipp upprepa samma svar 50 gånger om dagen",
        "Vad händer med frågorna som kommer efter kl. 17?",
        "En supportagent som kan din FAQ utantill",
        "Kortare svarstider, nöjdare kunder",
        "Så avlastar du supporten under säsongstopparna",
        "Din support, alltid på. Utan extra bemanning",
        "Färre tickets till teamet, snabbare svar till kunden",
    ],
}
#: Struktur B:s utfall per produkt (Sebbe 2026-11-05, app/leads/utkaststruktur.py):
#: frågan i det korta mejlet bygger på det ("Om vår agent Iris kunde ta fram
#: 40–50 nya företag i veckan …, skulle det vara till nytta?"). Siffran är
#: Sebbes ("1: ja, fast 40-50 i veckan") och går in i faktagrindens underlag.
KORT_UTFALL = {
    # Kort som i Sebbes exempel: provet 2026-11-05 gav B-mejl över 60 ord
    # med den längre texten ("… som ni godkänner innan det skickas").
    # Utan "som passar er" (volymprovet 2026-11-05): frågan ska säga VILKA
    # kunder, och den generiska bisatsen kopierades in i nästan varje mejl.
    IRIS: "40–50 nya företagskunder i veckan, med ett färdigt första mejl till varje",
    SUPPORT: "svar direkt på de vanligaste kundfrågorna, dygnet runt, utifrån er egen information",
}
#: A/B (Anton 2026-10-25): samma pilot, två former, hälften var. Sedan
#: 2026-11-06 (Anton, förslag 1) bara form A: frågan i form B besvarades i
#: nästa mening och lästes som ett säljmanus, och A/B-testet är nu struktur A
#: mot struktur B (utkaststruktur.py). pilot_b står kvar under `egna` så att
#: dess utfall syns i Leads › Erbjudanden och den kan slås på igen.
#: Katalogens gratisprov och garanti står kvar avslagna.
ERBJUDANDEN = {
    "aktiva": [{"nyckel": "pilot_a", "vikt": 1}],
    "egna": {
        "pilot_a": {"namn": "Piloten, form A", "form": "rak"},
        "pilot_b": {"namn": "Piloten, form B (frågan)", "form": "fraga"},
    },
    "amnen": AMNEN,
    "kort_utfall": KORT_UTFALL,
    # Demolänken sist i varje utkast (Anton 2026-11-15, app/leads/demolank.py):
    # en spårad länk per mottagare till produktens demo. Vägar på den egna
    # webbplatsen, så att samma värde gäller i development och main.
    "demo": {IRIS: "/demo/leads", SUPPORT: "/demo/support"},
    "villkor": {
        "pilot_a": _PILOTER,
        "pilot_b": _PILOTER,
        "pilot": _PILOTER,
        "gratis_prov": {
            IRIS: "Fem kvalificerade leads i er region, med kontaktperson och ett färdigt första mejl till vart och ett, helt utan kostnad och utan att det binder er till något. Handling: vill ni ha dem svarar ni på mejlet, så skickar vi de fem inom två arbetsdagar.",
            SUPPORT: "Agentens svar på era fem vanligaste kundfrågor, utifrån era egna villkor, helt utan kostnad och utan att något behöver kopplas in. Handling: skicka de fem frågorna och era villkor som svar på mejlet, så får ni tillbaka agentens svar inom en arbetsdag.",
        },
        "garanti": {
            IRIS: "Vi lovar minst 10 nya kunddialoger, alltså svar från intresserade företag, inom 90 dagar. Blir det färre förlänger vi provperioden utan kostnad tills ni har fått dem, så länge ni har godkänt utkasten i granskningen. Handling: vill ni se hur det fungerar bokar vi gärna 20 minuter, det räcker med ett svar på mejlet.",
            SUPPORT: "Vi lovar att ni lägger minst 50 % mindre tid på kundmejlen inom 60 dagar. Annars förlänger vi provperioden utan kostnad tills ni gör det. Handling: vill ni se hur det fungerar bokar vi gärna 20 minuter, det räcker med ett svar på mejlet.",
        },
    },
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env", required=True, choices=["development", "main"])
    parser.add_argument("--kund", default="snajp", help="kundens slug (standard: snajp)")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    store = deploy_env()
    prefix = f"RAILWAY_{args.env.upper()}"
    bas, master = store.get(f"{prefix}_API_URL"), store.get(f"{prefix}_MASTER_API_KEY")
    if not bas or not master:
        sys.exit(f"AVBRYTER: {prefix}_API_URL eller {prefix}_MASTER_API_KEY saknas i .env.deploy.")
    admin = Api(bas, master, skarpt=True)

    kund = next((t for t in admin.get("/api/admin/tenants").get("tenants") or [] if t.get("slug") == args.kund), None)
    if not kund:
        sys.exit(f"AVBRYTER: ingen kund med slug {args.kund!r} i {args.env}.")
    profil = admin.get(f"/api/admin/tenants/{kund['id']}/profil?agent_type=leads").get("profil") or {}
    instruktion = profil.get("instruktioner_md") or ""
    fore = instruktion.split(MARKOR)[0].rstrip()
    ny_instruktion = f"{fore}\n\n{IRIS_INSTRUKTION}".strip() + "\n"

    print(f"Miljö: {args.env}  Kund: {kund.get('name')} ({args.kund})")
    print("Produkter:", json.dumps([p["namn"] for p in PRODUKTER], ensure_ascii=False))
    print("Segment:  ", json.dumps([s["bransch"] for s in SEGMENT], ensure_ascii=False))
    print("Offentlig sektor: nej")
    installningar = profil.get("installningar") or {}
    icp = dict(installningar.get("icp") or {})
    storlek_fore = icp.get("size") or {}
    icp["size"] = {**storlek_fore, **STORLEK}
    print(
        f"Anställda: {storlek_fore.get('anstallda_min')}–{storlek_fore.get('anstallda_max')} -> "
        f"{STORLEK['anstallda_min']}–{STORLEK['anstallda_max']}"
    )
    print("Webbplats krävs:", "ja" if installningar.get("webbplats_kravs") is not False else "nej", "-> nej")
    print("Behovskrav:", "oförändrat" if installningar.get("behov") == BEHOV else f"skrivs: {BEHOV}")
    print("Målgruppsgrind:", "oförändrad" if installningar.get("malgruppsgrind") == MALGRUPPSGRIND
          else f"skrivs: {MALGRUPPSGRIND}")
    print("Nyckeltalssignaler:", "på" if installningar.get("nyckeltalssignaler") is True else "av", "-> på")
    # Servern sparar texten utan avslutande radbrytning: jämför utan den, annars
    # säger torrkörningen "skrivs" även direkt efter en --apply.
    oforandrad = ny_instruktion.rstrip() == instruktion.rstrip()
    print("Iris-instruktion:", "oförändrad" if oforandrad else "skrivs (ersätter Snajps tidigare block)")
    print("Erbjudanden:", ", ".join(a["nyckel"] for a in ERBJUDANDEN["aktiva"]), "(lika vikt, villkor per produkt)")
    print("Ämnesrader:", ", ".join(f"{p} {len(r)}" for p, r in AMNEN.items()))
    if not args.apply:
        print("\nTORRKÖRNING. Ingenting skrevs. Kör igen med --apply.")
        return

    status, svar = admin.anrop("POST", "/api/keys", {"tenant_name": kund["name"], "slug": args.kund})
    nyckel = (svar or {}).get("api_key") or (svar or {}).get("key")
    if not 200 <= status < 300 or not nyckel:
        sys.exit(f"AVBRYTER: kunde inte hämta nyckel för {args.kund} ({status}).")
    kundapi = Api(bas, nyckel, skarpt=True)
    status, svar = kundapi.anrop(
        "PUT", "/api/leads/config",
        {
            "produkter": PRODUKTER, "segment": SEGMENT, "offentlig_sektor": False,
            "icp": icp, "webbplats_kravs": WEBBPLATS_KRAVS, "behov": BEHOV,
            "malgruppsgrind": MALGRUPPSGRIND, "nyckeltalssignaler": NYCKELTALSSIGNALER,
        },
    )
    if not 200 <= status < 300:
        sys.exit(f"AVBRYTER: inställningarna skrevs inte ({status}) — {svar.get('detail', '')}")
    # LeadsConfigRequest släpper okända fält tyst: en miljö som inte kör koden
    # med behovskravet än svarar 200 utan att spara det. Deploya först.
    sparat = kundapi.get("/api/leads/config")
    if sparat.get("behov") != BEHOV or sparat.get("webbplats_kravs") is not WEBBPLATS_KRAVS:
        sys.exit("AVBRYTER: behovskravet sparades inte. Kör miljön koden från 2026-10-30? Se /health.")
    if not (sparat.get("malgruppsgrind") or {}).get("aktiv") or sparat.get("nyckeltalssignaler") is not True:
        sys.exit("AVBRYTER: målgruppsgrinden sparades inte. Kör miljön koden från 2026-12-15? Se /health.")
    status, svar = Api(bas, nyckel, skarpt=True).anrop("PUT", "/api/leads/erbjudanden", ERBJUDANDEN)
    if not 200 <= status < 300:
        sys.exit(f"AVBRYTER: erbjudandena skrevs inte ({status}) — {svar.get('detail', '')}")
    if not oforandrad:
        status, svar = admin.anrop(
            "PUT", f"/api/admin/tenants/{kund['id']}/profil",
            {"agent_type": "leads", "instruktioner_md": ny_instruktion},
        )
        if not 200 <= status < 300:
            sys.exit(f"AVBRYTER: Iris-instruktionen skrevs inte ({status}) — {svar.get('detail', '')}")
    print("\nKlart. Profilen kompileras om vid nästa körning.")


if __name__ == "__main__":
    main()
