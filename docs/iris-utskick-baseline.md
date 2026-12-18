# Iris utskick: före och efter (2026-12-18)

Underlag för Sebbes beställning 2026-12-18 ("Personliga mail ska det vara, inte
allmänna") och beslutet i [`BESLUT.md`](BESLUT.md) samma dag. Före = de mejl som
gick ut 2026-12-11 och 2026-12-18 (Gmail, team@snajp.se). Efter = utkast som
kedjan skrev i development på riktiga Snajp-leads efter `3286933b` och
`a43910f9`. Development skickar ingenting (envägsspegeln), så inget av
efter-utkasten har gått ut.

Personnamn, adresser och länkar är bortplockade. Bolagsnamnen står kvar, för de
är bolag, inte personer.

## Första mejlet

### Före

Struktur B var bara frågan, utan vem som skrev eller vad Iris är. Ämnesraden
kom ur en fast lista och stämde sällan med mottagaren.

> **Ämne:** Kontakta bolaget medan nyheten fortfarande är färsk
>
> Hej,
>
> Om vår agent Iris kunde hitta nya restauranger och pizzerior som behöver era
> produkter och skriva det första mejlet till dem, skulle det vara till nytta
> för er?

Svaret: "Hur menar du?". Mottagaren visste inte vem som skrev eller vad det
gällde, och ämnesraden lovade en nyhet som inte fanns.

> **Ämne:** Mer tid till samtal, mindre tid i Excel
>
> Hej <förnamn>,
>
> Att hitta nya områden för vind- och solparker är en viktig del av … Om vår
> agent Iris kunde hitta och kvalificera nya områden för vind- och solparker,
> skulle det vara till nytta för dig?

Iris lovade något den inte gör (markområden, inte kunder).

Andra fel i samma utskick: "Hej Brand," och "Hej Miele," (ett ord ur
kontaktfältet blev förnamnet), en platshållaradress och ett tjeckiskt
webbhotell som mottagare.

### Efter

Ett stycke om bolaget, vem som skriver och vad Iris gör, sedan Sebbes fråga och
demolänken. Ämnesraden skrivs per bolag.

> **Ämne:** Träprodukter och husbyggare i Göteborg *(IBI Wood AB)*
>
> Hej,
>
> Ni levererar träprodukter till byggvaruhandeln och husbyggare runt Göteborg.
> Vi på Snajp har en AI-agent, Iris, som letar upp nya företagskunder som passar
> er och skriver ett personligt första mejl till var och en, som ni godkänner
> innan det skickas.
>
> Om Iris kunde ta fram byggvaruhus och husbyggare i Göteborg som behöver
> träprodukter, skulle det vara till nytta för er?
>
> Länk till vår demo, där ni kan se hur det fungerar och testa mot ert företag: *(länk)*

> **Ämne:** Nya uppdrag inom industri och infrastruktur *(Perbellum AB)*
>
> Hej,
>
> Ni levererar projektledningstjänster för industri och infrastruktur i
> Göteborg. Vi på Snajp har en AI-agent, Iris, som tar fram nya företagskunder åt
> bolag som ert och skriver ett personligt första mejl till var och en, som ni
> godkänner innan det skickas.
>
> Om Iris kunde ta fram nya uppdrag inom industri och infrastruktur i Göteborg,
> skulle det vara till nytta för er?

Samma form hos Göteborgs Bygg & Relining, Pegab Portar och Mät9an. Två
ämnesrader kom i gemener ("service på portar och dörrar"); köningens
ämneskontroll hoppade över utkast med ett uttryckligt A/B-val och lät dem stå
utan skäl. Det är rättat: sådana rader går nu till granskning med skälet
"gemen först".

## Uppföljningen

### Före (omskriven med koden från 3286933b)

Alla fem var likadana och sa inget om bolaget:

> Hej,
>
> Iris tar fram nya företagskunder åt er och sätter ihop de första utkasten som
> ni själva godkänner innan de skickas. Vi har tjugo platser i en kostnadsfri
> pilot …

### Efter (a43910f9)

> **Ämne:** Biologiska analyser och nya uppdrag *(Pelagia Nature & Environment AB)*
>
> Hej <förnamn>,
>
> Pelagia Nature & Environment arbetar med biologiska analyser och akvatiska
> undersökningar, och vi på Snajp har en agent som heter Iris som kan hitta nya
> uppdrag åt er och skriva de första förslagen. Just nu tar vi in 20 företag i
> en kostnadsfri pilot …

Ett bolag utan beskriven verksamhet i researchen (bara registerfakta) får
fortfarande den allmänna formen: utan underlag skriver uppföljningen ingenting
om bolaget, hellre än att gissa.

## Svarsutkasten

| Svaret | Före | Efter |
|---|---|---|
| "Hur menar du?" (Falafel Alshaam) | klassat som fråga, ingen demolänk | förtydligande: vad Iris gör för just dem, 15 minuter, demolänken |
| "Ta gärna kontakt med X, vår projektchef" (SR Energy) | ingen typ för det | "Tack för tipset! Vad har X för mejladress så att jag kan nå honom direkt?" |
| "Kan vara intressant! Mvh <förnamn>" (Hjärtvakt i Norr) | "Hej," | "Hej <förnamn>, Kul att höra! Ska vi ta ett möte nästa vecka …" |
| "Jag har vidarebefordrat ditt mail" (Budi) | säljförsök | hänvisning: tackar och frågar vem vi ska kontakta (rättat efter provet, inte provat på nytt) |
| "Vi har inget behov just nu" (M3 Bygg) | säljförsöket efter första nejet (Sebbe 2026-12-15) | oförändrat |

## Kvar att göra

- Inkorgen sparar inte kopiemottagarna. SR Energy hade kollegan på kopia, men
  Iris ser det inte och frågar därför efter adressen.
- "Hej kan vi ta det nästa vecka" med ett telefonnummer (S&A Byggservice) är
  klassat som fråga sedan november och får ett svagt utkast. En ny klassning
  körs inte vid Skriv om.
- Produktionen har inte inställningarna (50 anställda, målgruppsgrinden,
  demolänken, ingen ämnesbank). `snajp_malgrupp.py --env main --apply` kräver
  Sebbes ja, och koden måste vara släppt till main först.
- Gamla utkast i kön med en ämnesrad ur listan hålls vid utskick
  (`gammal_amnesrad_eller_form`) och behöver Skapa om utkast.
