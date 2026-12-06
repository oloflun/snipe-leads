# P12 Kaspr: texterna som utkast (inte publicerade)

Instruktionen 2026-12-04, tillägg C: "Policytexterna i planen sparas som utkast i `docs/`
och publiceras inte. Sajtens mening om LinkedIn (`lib/landningssidor.ts`) ändras inte."

Ingen av texterna nedan står i appen, på sajten eller i policyn. De läggs in i samma commit
som brytaren slås på för en första kund, efter Antons ja och, som planen säger, gärna efter
en jurists läsning. Utgångspunkten är planens texter (`docs/PLAN-BUDDY-2026-12-04.md`, P12);
ändringarna mot dem står under varje text med skälet.

## 1. Integritetspolicyn (`app/integritetspolicy/`)

> Uppgifter om företag hämtar vi ur offentliga bolagsregister och från företagens egna
> webbplatser. Namn, yrkesroll och e-postadress i tjänsten för en kontaktperson kan vi
> dessutom få från Kaspr (Kaspr SAS, Frankrike), en leverantör av yrkesmässiga
> kontaktuppgifter. Vi hämtar ingenting från LinkedIn själva. Vi använder bara en
> e-postadress på företagets egen domän, aldrig en privat adress. Vi behandlar bara
> uppgifter som rör din yrkesroll, med berättigat intresse som rättslig grund: att ta en
> första affärskontakt med rätt person på ett företag. Du kan när som helst invända, och då
> raderar vi uppgifterna och spärrar adressen. Vill du veta varifrån just dina uppgifter
> kommer svarar vi inom en månad.

English:

> We obtain company information from public company registers and from the companies' own
> websites. For a contact person, we may also obtain the name, job title and work email
> address from Kaspr (Kaspr SAS, France), a provider of professional contact details. We do
> not collect anything from LinkedIn ourselves. We only use an email address on the
> company's own domain, never a private address. We only process information about your
> professional role, with legitimate interest as the legal basis: making a first business
> contact with the right person at a company. You can object at any time, and we will then
> delete the information and block the address. If you want to know where your information
> came from, we will answer within one month.

**Mot planens text:**
- "telefonnummer" är struket. Bygget begär aldrig telefon från Kaspr (`dataToGet` är bara
  `workEmail`), så policyn ska inte säga att vi får det. Läggs telefon till (fråga 4 i
  `p12.md`) kommer ordet tillbaka.
- "som sammanställer uppgifter från offentliga yrkesprofiler, bland annat på LinkedIn" är
  struket. CNIL:s avslutsbeslut i mars 2026 säger att Kaspr raderat sin databas och slutat
  samla från LinkedIn, medan Kasprs egen policy (december 2025) fortfarande nämner sociala
  nätverk som källa (`p12.md`, avsnitt 2). Vi ska inte skriva Kasprs källor åt dem förrän
  Kaspr bekräftat dem skriftligt.
- Meningen om "bara en e-postadress på företagets egen domän" är ny. Den är det koden gör
  (`sources/kaspr.tolka` via `discovery.ar_arbetsmejl`).

## 2. Mejlets fot (`snajp-support/app/leads/utskicksfot.py`)

Den här texten är redan byggd, men skrivs bara för ett lead med källan `kaspr`, och ingen
kund kan få en sådan i den här omgången:

> Du får mejlet därför att din adress är hämtad ur Kaspr, en leverantör av yrkesmässiga
> kontaktuppgifter, och vi vill ta en första affärskontakt.

**Mot planens text** ("dina kontaktuppgifter är hämtade från Kaspr …"): fotens mening har
en fast form som `send_guard` regel 4 prövar ("hämtad ur {källa}"). Källan byts, inte
meningen, så att guarden och testet `test_utskicksfot.py` gäller oförändrade.
`tests/leads/test_kaspr.py::test_foten_sager_kaspr_och_klarar_sandspärren` kör guarden på
den färdiga foten.

Foten är svensk som alla fötter i dag. En engelsk fot finns inte för någon källa; det är
inte en fråga för P12.

## 3. Sajten (`lib/landningssidor.ts:157` och `:338`)

Ändras INTE nu. När brytaren slås på för en första kund byts båda meningarna:

- Rad 157, i dag "Köper inga listor och skrapar inte LinkedIn." / "Buys no lists and does not
  scrape LinkedIn.":
  > Köper inga färdiga listor och hämtar ingenting från LinkedIn själva.
  > / Buys no ready-made lists and collects nothing from LinkedIn itself.
- Rad 338, sista meningen, i dag "Vi köper inga listor och skrapar inte LinkedIn.":
  > Vi köper inga färdiga listor och hämtar ingenting från LinkedIn själva. Saknas en
  > kontaktperson kan uppgifterna kompletteras från en leverantör av yrkesmässiga
  > kontaktuppgifter, och då står källan i mejlet.
  >
  > We buy no ready-made lists and collect nothing from LinkedIn ourselves. If a contact
  > person is missing, the details can be completed from a provider of professional contact
  > details, and the email then names the source.

**Varför sajten måste ändras samtidigt som brytaren:** i dag säger sajten "köper inga
listor". Kasprs krediter är köpta kontaktuppgifter. Med brytaren på blir den meningen fel,
och med brytaren av är den sann. Därför står den kvar nu.

## 4. Listan över leverantörer (underbiträden)

Kaspr är inget underbiträde: Kaspr och kunden är var för sig personuppgiftsansvariga
(Kasprs villkor 15.2, "separate controllers"). Kaspr hör alltså hemma i policyns avsnitt om
varifrån uppgifterna kommer, inte i listan över biträden. Om ett avtal med Kaspr (fråga 1 i
`p12.md`) gör Kaspr till biträde åt Snajp ändras det.

## 5. Raden till kunden i beredskapen

Kravet `policy_kontaktleverantor` (`sources/kaspr.BEREDSKAPSKRAV`) visas för kunden:

> Integritetspolicyn nämner leverantörer av kontaktuppgifter. Åtgärd: lägg till raden om
> leverantörer av kontaktuppgifter i er policy.

Kundens egen policy behöver en mening i samma anda som avsnitt 1, eftersom kunden är
personuppgiftsansvarig för utskicken. Ett förslag till kunden:

> Kontaktuppgifter till personer på företag kan vi också få från leverantörer av
> yrkesmässiga kontaktuppgifter, till exempel Kaspr. Källan anges i första mejlet.
