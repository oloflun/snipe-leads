# Flikjämförelse: dagens app mot det nya gränssnittet (2026-12-03)

91 poster i dagens app: menyposter, flikar och underflikar inne i vyerna, inställningssektioner, adminsidor med sina flikar, skalets funktioner och sidor utanför menyn.
78 finns i det nya, 3 finns delvis, 1 saknas och 9 utgår.
Det som saknas eller är delvis står sist, i storleksordning. Inget av det stoppar en kund från att arbeta.
Läst i koden 2026-12-03 (dagens app under `app/gamla/`, `components/` utanför `components/crm/`, `lib/routes.ts`; det nya under `app/(app)/`, `components/crm/app/`, `lib/crm/navigering.ts`, `lib/crm/installningar.ts`, `lib/crm/omdirigering.ts`).
Inget är kört inloggat eller sett i en webbläsare. Statusfilen och funktionslistan är använda som karta, inte som belägg (funktionslistans kolumn för läge står på "inte gjord" även för byggda rader).

Adresserna i det nya följer `docs/crm/bestallningar/steg-7-adresser.md` § 1. "Leds vidare" betyder att den gamla adressen leds till den nya av `lib/crm/omdirigering.ts`.

## Arbetsytan

| Dagens adress | Vad den gör | I det nya (adress, fil) | Läge |
|---|---|---|---|
| `/dashboard` (`StartView`, `Aktivitet.tsx`) | Översikten: nyckeltal, körningar och kundtjänst för alla agenter. | `/dashboard/oversikt` (`/dashboard` leder dit), `components/crm/app/OversiktVy.tsx`; agentdelarna i `iris/IrisOversiktVy.tsx` och `SupportOversiktVy.tsx` | Finns delvis: nyckeltalet Uppskattad kostnad i kronor (OV-029) saknas i väntan på Antons beslut, och nyckeltalen har inga minidiagram |
| `/dashboard/att-gora` (`components/leads/AttGora.tsx`) | Kön över allt som väntar på ett beslut, med agentens räknare i menyn. | `/dashboard/att-gora`, `components/crm/app/AttGoraVy.tsx` | Finns delvis: står inte i menyn (`iMenyn: false` i `navigering.ts`; en annan byggare lägger in den), och menyräknaren hämtar alla köer varje minut tills backenden har en räkneändpunkt. Nyckeltal per agent och automatisk omhämtning är medvetet bortvalda |
| `/dashboard/larande` (utanför menyn) | Agenternas förslag att godkänna eller avfärda. | `/dashboard/larande`, `components/crm/app/LarandeVy.tsx`, utanför menyn som i dag | Finns |
| `/dashboard/kvitton`, fliken Översikt (`KvittoOversikt.tsx`) | Periodens kvitton, moms, flaggor och obetalt. Vilande: bara plattformsadmin. | `/dashboard/kvitton`, `components/crm/app/kvitton/KvittoOversiktVy.tsx` | Finns |
| `/dashboard/kvitton`, fliken Kvitton (`KvittoYta.tsx`) | Lista, uppladdning av kvitto och kundfaktura, skanna inkorgen, godkänn, exportera CSV, rensa perioden. | `/dashboard/kvitton/underlag`, `components/crm/app/kvitton/KvittonVy.tsx` | Finns |
| `/dashboard/kvitton`, sammanfattningen och chatten (`KvittoChatt.tsx`) | Frågor om underlagen till Kvitto-assistenten. | `/dashboard/kvitton/assistenten`, `components/crm/app/kvitton/AssistentVy.tsx` | Finns |
| `/dashboard/companies` (exempelvy, utanför menyn) | Påhittade bolag ur `lib/mock-data.ts`. | Leds vidare till `/dashboard/leads/alla`, eller `/dashboard/bolag?segment=iris` med tillägget Snajp CRM | Utgår: exempeldata, aldrig en riktig vy |
| `/dashboard/companies/<id>` | Bolagets sida ur exempeldata. | Leds vidare till `/dashboard/leads/alla?lead=<id>` | Utgår: samma skäl |
| `/dashboard/contacts` | Påhittade kontakter. | Leds vidare som `/dashboard/companies` (till `/dashboard/personer?segment=iris` med tillägget) | Utgår: samma skäl |
| `/dashboard/inbox` | Påhittad inkorg. | Leds vidare till `/dashboard/leads/konversationer` | Utgår: samma skäl |
| `/dashboard/analytics` | Exempelvy. | Leds vidare till `/dashboard/oversikt` | Utgår: Antons beslut |
| `/dashboard/assistant` | Exempelvy. | Leds vidare till `/dashboard/oversikt` | Utgår: Antons beslut |

Kvitton byggs inte vidare. Mot dagens app saknas inget i vyerna. Det som aldrig haft en vy (SIE4-export, periodrapport, avstämning mot kontoutdrag, den äldre bokföringschatten: KV-150 till KV-153, KV-200, KV-201) saknas i båda. Kvittohanterarens mörklagda menypost för kunder saknas, se Skalet.

## Leads

Dagens Leads är en sida, `/dashboard/leads`, med flikarna i `?vy=` (`components/leads/LeadsSida.tsx`). I det nya är varje flik en egen menypost under kategorin Leads.

| Dagens adress | Vad den gör | I det nya (adress, fil) | Läge |
|---|---|---|---|
| `/dashboard/leads` (Översikt, `LeadsOversikt.tsx`) | Leadsens läge, pågående körningar och vägarna vidare. | `/dashboard/leads`, `components/crm/app/iris/IrisOversiktVy.tsx` | Finns |
| `?vy=konversationer` | Svaren från leads, tråd för tråd, med olästa. | `/dashboard/leads/konversationer`, `iris/KonversationerVy.tsx` | Finns |
| `?vy=uppfoljningar` | Uppföljningsmejlen och när de skickas. | `/dashboard/leads/uppfoljningar`, `iris/UppfoljningarVy.tsx` | Finns. Förloppet för en pågående uppföljning minns bara webbläsaren (ingen ändpunkt listar jobben) |
| `?vy=inkorg`, underfliken Inkommande (`IrisInkorg.tsx`) | Inkomna mejl från leads. | `/dashboard/leads/konversationer?vy=inkommande` | Finns |
| `?vy=inkorg&flik=skickat` | Skickade mejl. | `/dashboard/leads/utkast?vy=skickat`, `iris/UtkastVy.tsx` | Finns |
| `?vy=samtal`, listan Återkoppling (`Samtalslista.tsx`) | Kontaktade leads med telefon och utfallen. | `/dashboard/leads/samtal`, `iris/SamtalVy.tsx` | Finns |
| `?vy=samtal`, listan Ringlista | Bolag med bara telefon. | `/dashboard/leads/samtal` (andra listan) | Finns |
| `?vy=listor`, delen Listor (`LeadslistorView.tsx`), och en listas sida | Egna och beställda listor, import. | `/dashboard/leads/listor` och `/dashboard/leads/listor/<id>`, `iris/ListorVy.tsx`, `iris/ListaVy.tsx` | Finns |
| `?vy=listor&del=saljlista` | Säljlistan (admin och demo, som i dag). | `/dashboard/leads/listor?vy=saljlista`, `iris/Saljlista.tsx` | Finns |
| `?vy=listor&del=kunder` (och `&crm=1`) | Kundlistan, befintliga kunder som Iris ska undvika. | `/dashboard/leads/listor?vy=kunder` | Finns |
| `?vy=listor` utan tillägget Leadlistor | Kundlistan, Utforska i demo och erbjudandet om tillägget. | Samma vy, grindad på `leadlists` i `ListorVy.tsx` och `Saljlista.tsx` | Finns |
| `?vy=korningar` och `&id=<körning>` (`IrisKorningar.tsx`) | Körningarna med förlopp, styrning och körningens utkast. | `/dashboard/leads/korningar` och `/dashboard/leads/korningar/<id>`, `iris/KorningarVy.tsx`, `iris/KorningVy.tsx` | Finns. Pausa visas inte för en vilande körning (byggarens val, Anton bör bekräfta) |
| `?vy=erbjudanden` (`IrisErbjudanden.tsx`, `Kampanjer.tsx`) | Erbjudandena, A/B-utfallet och kampanjerna. | `/dashboard/leads/kampanjer` och `?vy=erbjudanden`, `iris/KampanjerVy.tsx` | Finns |
| `?lead=<id>`, lådan (`LeadDetail` i `IrisBolag.tsx`) | Ett leads bedömning, Jev, utkastet och historiken. | `/dashboard/leads/alla?lead=<id>`, `iris/LeadsVy.tsx` med `iris/LeadPanel.tsx` (flikarna Översikt, Bedömning, Utkast, Historik, Källa) | Finns |
| Knappen Kör Iris (`LeadsRunForm.tsx`) | Startar en körning med filter. | Dialogen Kör Iris (`?ny=1`) från Leads-översikten, Alla leads och Körningar, `iris/KorIris.tsx` | Finns |
| Bolagssöket i sidhuvudet (`BolagsSok.tsx`) | Hittar ett lead bland alla. | Kommandopaletten, `components/crm/app/Kommandopalett.tsx` (`/leads/sok`) | Finns |
| Notisknappen i sidhuvudet | Olästa svar, öppnar Konversationer. | Notisklockan i skalet, `components/crm/app/Notiser.tsx`, och räknaren på Konversationer | Finns |
| Knappen Beställ leads-lista | Beställer en lista till säljlistan. | Beställ en lista i `/dashboard/leads/listor` | Finns |

## Support

Dagens Support är en sida, `/dashboard/support`, med flikar (`components/snajp/SupportWorkspaceTabs.tsx`).

| Dagens adress | Vad den gör | I det nya (adress, fil) | Läge |
|---|---|---|---|
| Fliken Översikt (`SupportOversikt`) | Kundtjänstens nyckeltal, dygnsbudget och per dag. | `/dashboard/support`, `components/crm/app/SupportOversiktVy.tsx` | Finns. Driftraden visas bara i adminens egen vy, inte under kundbesök som i dag (beslut i `docs/BESLUT.md`) |
| Fliken Ärenden | Inkorgen med ärenden och utkast. | `/dashboard/support/arenden`, `kundtjanst/ArendenVy.tsx`, `kundtjanst/Arende.tsx` | Finns (Dölj och Försök igen tillagda) |
| Fliken Testmail (när testmailen inte står bland ärendena) | Testmailen för sig. | `/dashboard/support/arenden?vy=testmail`, samma villkor (`lib/crm/arenden.ts: vyer`) | Finns |
| Fliken Dolda | Det klassningen sorterade bort, med väg tillbaka. | `/dashboard/support/arenden?vy=dolda` | Finns |
| Fliken Testchatt (`SupportChat`) | Agenten mot arbetsytans egen kunskapsbas. | `/dashboard/support/testchatt`, `kundtjanst/TestchattVy.tsx` | Finns |
| Knappen Kör agent (`AgentSajtKnapp.tsx`) | Öppnar supportportalen `support-webb` inloggad. | Ingen knapp. Portalens delar finns i det nya: `/dashboard/support/overlamnade` (`kundtjanst/OverlamnadeVy.tsx`), Kanaler och Integrationer i inställningarna | Utgår: beslut i `docs/BESLUT.md` (det supportportalen gjorde bor nu i CRM:et) |

## Inställningar

Dagens `/settings/<sektion>` (`lib/routes.ts: settingsGroups`, ritade av `SettingsView` i `components/WorkspaceViews.tsx`). Varje gammal adress leds vidare till sin sektion. Det nya: `/dashboard/installningar/<sektion>`, `components/crm/app/installningar/`, registret `lib/crm/installningar.ts`.

| Dagens adress | Vad den gör | I det nya (adress, fil) | Läge |
|---|---|---|---|
| `/settings` (Företaget) | Arbetsytans namn, paket och vägen till bolagsuppgifterna. | `/dashboard/installningar/foretaget`, `ForetagetSektion.tsx` | Finns. Länken går till Vad ni säljer i stället för uppstarten (som inte öppnas igen för en onboardad kund) |
| `/settings/affarskontext` | Vad ni säljer och till vem. | `/dashboard/installningar/vad-ni-saljer`, `VadNiSaljerSektion.tsx` | Finns |
| `/settings/kunskapsbas` (och `?flik=forslag`) | Artiklar, dokument och förslagen ur webbplatsskanningen. | `/dashboard/installningar/kunskapsbas` (flikarna Artiklar och Förslag), `KunskapsbasSektion.tsx` | Finns |
| `/settings/soul` | Så ska agenten låta. | `/dashboard/installningar/rost`, `RostSektion.tsx` | Finns |
| `/settings/leads` (`IrisInstallningar.tsx`) | Iris profil, målgrupp, automation, eskalering, produkter och önskemål. | `/dashboard/installningar/iris`, `iris/IrisInstallningarVy.tsx` (Profil, Vad ni säljer, Automation, Överlämning, Utskick, Önskemål) | Finns |
| `/settings/regler` | När supportagenten får svara själv, eskalering och önskemål. | `/dashboard/installningar/kundtjanst`, `KundtjanstSektion.tsx` | Finns |
| `/settings/mailboxes` | Inkorgarna supportagenten läser. | `/dashboard/installningar/inkorgar`, `InkorgarSektion.tsx` | Finns |
| `/settings/team` | Arbetsytans medlemmar och inbjudningar. | `/dashboard/installningar/team`, `TeamSektion.tsx` | Finns (rollbyte och ta bort medlem saknas i båda: ingen ändpunkt) |
| `/settings/billing` | Planen, vad som ingår, fakturering. | `/dashboard/installningar/plan`, `PlanSektion.tsx` | Finns |
| `/settings/addons` | Tilläggen. | `/dashboard/installningar/tillagg`, `TillaggSektion.tsx` | Finns |
| `/settings/notiser` | Personliga notisval. | `/dashboard/installningar/notiser`, `NotiserSektion.tsx` | Finns |
| `/settings/tema` | Ljust eller mörkt. | `/dashboard/installningar/tema`, `TemaSektion.tsx`, och i arbetsytemenyn | Finns |
| `/settings/agentinstruktioner` (plattformsadmin) | Globala agentinstruktioner. | `/dashboard/installningar/plattformen/instruktioner`, `InstruktionerSektion.tsx` | Finns |
| `/settings/tvafaktor` (plattformsadmin) | Tvåstegsverifiering. | `/dashboard/installningar/plattformen/tvasteg`, `TvastegSektion.tsx` | Finns. Adminytans grind skickar en admin utan tvåsteg dit; inte prövat inloggat med tvånget på |
| Logga ut under inställningsmenyn | Utloggningen. | Logga ut nederst i `Installningsskal.tsx` | Finns |

Nya sektioner utan motsvarighet i dagens inställningar: Kanaler, Integrationer (från supportportalen) och Dataskydd.

## Admin

Dagens `/admin` (`app/gamla/admin/`, skalet `components/admin/AdminShell.tsx`, flikraderna i `components/admin/AdminVyhuvud.tsx`: Kunder = Alla kunder, Paket och avtal; Logg = Körningar, Händelser, Testkörningar, Kostnad per agent). Det nya: `app/(app)/admin/`, `components/crm/app/admin/`, kategorin Plattform i menyn.

| Dagens adress | Vad den gör | I det nya (adress, fil) | Läge |
|---|---|---|---|
| `/admin` Admin-översikt (`Portfoljvy.tsx`) | Portföljen: intäkt, tokenkostnad, hälsa, fel och eskaleringar, demoförfrågningar. | `/admin`, `admin/AdminOversiktVy.tsx` | Finns |
| `/admin/kunder` Alla kunder | Kundtabellen och kundstatistiken. | `/admin/kunder`, `admin/kunder/KunderVy.tsx` | Finns |
| `/admin/paket` Paket och avtal | Paketen per kund och ändring av dem. | `/admin/paket`, `admin/paket/AdminPaketVy.tsx` | Finns |
| `/admin/kunder/<id>` | Kundprofilen per agent, tillägg, avstängning, konvertera testkund. | `/admin/kunder/<id>`, fliken Agentprofil (`KundVy.tsx`, `AgentprofilFlik.tsx`) och fliken Flytt (`FlyttFlik.tsx`) | Finns |
| `/admin/kunder/<id>/data` | Kundens uppgifter, med förra och nästa kund. | `/admin/kunder/<id>?flik=uppgifter`, `UppgifterFlik.tsx`; förra och nästa i `KundVy.tsx` | Finns |
| `/admin/kunder/<id>/insyn` | Underlaget agenten arbetar med, per agent och körning. | `/admin/kunder/<id>?flik=underlag`, `UnderlagFlik.tsx` | Finns |
| `/admin/korningar` (filter per typ och kund) | Alla körningar. | `/admin/logg`, `admin/logg/AdminLoggVy.tsx`, `KorningarFlik.tsx` | Finns |
| `/admin/korningar/<id>` | Körningens stegspår. | `/admin/logg/<id>`, `admin/logg/KorningsparVy.tsx` | Finns |
| `/admin/handelser` (`?level=`) | Händelserna med nivåfilter. | `/admin/logg?flik=handelser` (`?niva=`), `HandelserFlik.tsx` | Finns |
| `/admin/testkorningar` (`Testkorningar.tsx`) | Testkörning av Iris och snabbsök av ett enskilt bolag. | `/admin/logg?flik=testkorningar`, `TestkorningarFlik.tsx` | Finns delvis: snabbsöket (`LeadsSnabbsok`, Sök bolag med kontaktfynd) saknas |
| `/admin/agentanvandning` Kostnad per agent | Kostnad och användning per agent. | `/admin/logg?flik=kostnad`, `KostnadFlik.tsx` | Finns |
| `/admin/bokforingsanvandning` | Gammal adress till kostnaden. | Leds vidare till `/admin/logg?flik=kostnad` | Finns |
| `/admin/arbetsyta` | Adminens egen översikt. | Leds vidare till `/dashboard/oversikt` | Finns |
| `/admin/installningar/...` | Inställningarna inifrån adminytan. | Leds vidare till `/dashboard/installningar/...` | Finns |
| `/admin/leads`, `/admin/support`, `/admin/att-gora`, `/admin/larande`, `/admin/kvitton` (gruppen Arbetsyta i adminmenyn) | Arbetsytans vyer för adminen eller kunden adminen besöker. | Leds vidare till `/dashboard/...`; adminen arbetar i samma meny som kunden, med kategorin Plattform | Finns |
| Kortet Gränssnitt på kundens sida (`Ytakort.tsx`) | Slog om en kund till det nya gränssnittet. | Tas bort i steg 7 | Utgår: alla kunder byter samtidigt, flaggan finns inte längre |

## Skalet

Dagens skal: `components/AppShell.tsx` och `components/admin/AdminShell.tsx`. Det nya: `components/crm/app/CrmRam.tsx` med `Arbetsytemeny.tsx`, `Notiser.tsx`, `Kommandopalett.tsx`, `Banderoll.tsx`.

| Dagens adress | Vad den gör | I det nya (adress, fil) | Läge |
|---|---|---|---|
| Vänstermenyn (`Rail.tsx`) | Produktposterna och Inställningar. | Sidomenyn med kategorier, `CrmRam.tsx` och `lib/crm/navigering.ts` | Finns |
| Mörklagda poster för agenter arbetsytan saknar, och sidan med agentens erbjudande (`AgentLast.tsx`); Kvitton mörklagd för kunder | Kunden ser vad som finns att köpa och kommer till erbjudandet. | Posterna döljs (`narbar`), och den som skriver adressen leds till översikten (`strandad` i `CrmRam.tsx`) | Saknas |
| Notisklockan (räknaren på Leads och knappen i Leads sidhuvud) | Olästa svar från leads. | Klockan i skalet, för Leads och Support, `Notiser.tsx` | Finns |
| Sökningen (bolagssöket i Leads) | Hitta ett bolag. | Kommandopaletten (⌘K och sökknappen på mobil), `Kommandopalett.tsx` | Finns |
| Hjälprutan (`AgentMenu` › Hjälp och fel, `HjalpRuta.tsx`) | Fråga Snajp, anmäl fel, ärenden som väntar. | Arbetsytemenyn › Hjälp och fel, samma `HjalpRuta.tsx` | Finns |
| Kontakt, Dataskydd och Anmäl felaktigt svar (`AgentMenu`) | Vägarna till Snajp. | Arbetsytemenyn | Finns |
| Språkbytet (SV/EN i menyns fot och mobilraden) | Byter språk. | Arbetsytemenyn › English/Svenska | Finns |
| Temat | Ljust eller mörkt. | Arbetsytemenyn och Inställningar › Tema | Finns |
| Kontot: e-postadressen och Logga ut | Vem som är inloggad, utloggningen. | Arbetsytemenyn (adressen under Logga ut) | Finns |
| Byt kund (`BytKund.tsx`, plattformsadmin) | Kundbesök. | Arbetsytemenyn › Byt kund | Finns |
| Vyväxeln Admin/Demo (`VyVaxel.tsx`) | Adminens egen vy eller demovyn. | Arbetsytemenyn › Admin och Demo, förloppet i banderollen | Finns |
| Kundbesökets banderoll (`ImpersonationBanner.tsx`) | Säger vem adminen tittar som, avslutar besöket. | `Banderoll.tsx` | Finns |
| Läsrollens banderoll (`LasrollBanner.tsx`) | Säger att användaren bara kan läsa. | `Banderoll.tsx` | Finns |
| Testarbetsytans och demovyns band | Säger att arbetsytan är en test eller demo, med Kontakta oss. | `Banderoll.tsx` | Finns |
| Arbetsytans namn i menyn | Vilken arbetsyta som visas. | `CrmRam.tsx` (`arbetsyta`) | Finns |
| Mobilraden | Meny, språk och utloggning på telefon. | Mobilläget i `CrmRam.tsx` och arbetsytemenyn | Finns |
| Installera som app (rotlayoutens ruta) | PWA-installationen. | Arbetsytemenyn › Installera, `Appen.tsx` | Finns |
| Inställningar i menyns fot | Vägen till inställningarna. | Inställningar i sidomenyn, `CrmRam.tsx` | Finns |

Byte av arbetsyta för en kund finns inte i dagens app (bara adminens Byt kund), och inte i det nya.

## Övrigt

| Dagens adress | Vad den gör | I det nya (adress, fil) | Läge |
|---|---|---|---|
| `/login` | Inloggning och registrering. | `/login`, `app/login/page.tsx` med `components/crm/app/konto/` | Finns |
| `/auth/reset` | Återställning av lösenord. | `/auth/reset`, samma komponentmapp | Finns |
| `/onboarding` | Uppstartsformuläret. | `/onboarding`, samma komponentmapp | Finns |
| Kundportalen `support-webb` (egen app, se nedan) | Överlämnade chattar, inkorg, kunskapsbas, kanaler, integrationer, testchatt. | Delarna i det nya: Överlämnade, Ärenden, Testchatt, Kanaler, Integrationer, Kunskapsbas | Finns (ingången utgår, se Support) |
| Gamla adresser: `/dashboard/iris/...`, `/dashboard/emails`, `/dashboard/aktivitet`, `/dashboard/bokforing`, `/dashboard/campaigns`, `/settings/...`, `/crm/...` | Bokmärken och länkar i mejl. | Leds vidare, `lib/crm/omdirigering.ts` (fallen står i `OMDIRIGERINGAR`) | Finns |
| `/forhandsvisning/<x>` för dagens komponenter (16 sidor: konversationer, samtal, listutkast, webbpool, kunskapsbas med flera) | Utvecklarnas bilder av dagens komponenter utan backend. | Inget; `/forhandsvisning/crm` och `/forhandsvisning/crm-konto` är det nyas | Utgår: inte en kundyta, försvinner med dagens komponenter |

`/demo` byggs om samtidigt under steg 7 § 1 och är inte bedömd här.

### Kundportalen support-webb

`support-webb/` i repots rot är en fristående Next.js-app, driftad som Railway-tjänsten `support` (`support-development` och `support-main.up.railway.app`, `DEPLOY.md`). Den har en egen inloggning (`/logga-in`, en delad adress och ett lösenord ur miljön) och tar emot kunder genom `/sso` med en engångsbiljett. Sidorna: översikt, inkorg, chattar, kunskapsbas, integrationer, inställningar, kontakt och testchatt, och den anropar supportbackenden genom sin egen proxy (`/api/ag`).

Kunden kom dit med knappen Kör agent i dagens Support-flik. Knappen ritas av `WorkspaceSection.tsx`, som nu bara visas under `app/gamla/` med nödbromsen på. Biljettvägen i huvudappen, `app/api/agentsajt/[agent]/sso/route.ts`, ligger under `app/api` och är inte flyttad. Portalen innehåller ingen länk tillbaka till `/dashboard` eller `/admin`.

Följden av flytten: portalen själv berörs inte och fungerar som förut. Det enda som ändras är att det nya gränssnittet saknar knappen in, vilket är beslutat (`docs/BESLUT.md`: det supportportalen gjorde bor nu i CRM:et). Med nödbromsen på finns knappen igen. Om portalen ska stängas är ett eget beslut (`DEPLOY.md`: den står kvar tills Anton och Sebbe avgjort den).

## Det som saknas eller är delvis, i storleksordning

**Medel**

1. **Agenter arbetsytan saknar (Skalet).** Det nya döljer posterna och leder adressen till översikten; dagens app visar dem mörklagda och öppnar agentens erbjudande (`AgentLast.tsx`), och Kvitton mörklagd för kunder. Behöver ett läge i menyn för ej köpta och vilande produkter och en sida med erbjudandet, i stället för omdirigeringen.
2. **Att göra i menyn (Arbetsytan).** Posten läggs i menyn av en annan byggare; innan dess behöver backenden en lätt räkneändpunkt (bara antalen per kö), annars hämtar skalet alla köer varje minut på varje sida.

**Litet**

3. **Snabbsöket under Testkörningar (Admin).** Lägg dagens Sök bolag (`LeadsSnabbsok`, `is_test`) som ett kort bredvid Starta testkörning i `TestkorningarFlik.tsx`.
4. **Uppskattad kostnad i översikten (Arbetsytan).** Väntar på Antons beslut om kunden ska se ett kostnadstal; listpriset i `lib/admin/halsa.ts` gäller en annan modell än driftens. Minidiagrammen i nyckeltalen saknar mönster och är kosmetiska.
