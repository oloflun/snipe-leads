# Svarsutkast och uppföljningar: före och efter

Före: `origin/development` ad78d5cf, se [`svarsutkast-baseline.md`](svarsutkast-baseline.md).
Efter: grenen `svarsutkast-ton`, 2026-12-13. Samma 26 påhittade svar
(`snajp-support/evals/svarsutkast.json`) genom samma ingång,
`app/leads/svar.py:hantera_prospektsvar`, mot MemoryStorage. Inget mejl har
skickats och ingen kunddata har använts.

## Vad mätningen visar, och vad den inte visar

**Gemini var inte med i någon av mätningarna.** Evalnycklarna ger 401 och
AI Studio-nycklarna är spärrade. Klassningen är den förväntade för fallet, och
texterna i "efter" är skrivna av Claude efter reglerna i
`agent-core/overlays/leads-reply.md`. De har sedan gått genom den riktiga
kedjan: dagvalet, faktagrinden, tonfiltret, hälsningen och signaturen.

Tabellen visar alltså vad systemet gör med varje svar, och texterna visar den
ton som släpps igenom. Hur nära Gemini kommer exemplen är inte uppmätt. Det
mäts med `python -m evals.kor kor --env development --agent svarsutkast` när
det finns nya evalkunder.

Mätningen hittade två fel som rättades innan den här versionen skrevs:
faktagrinden läste "När passar det dig bäst?" som skryt och kastade det öppna
förslaget, och dagen gavs till skrivsteget utan "på".

## Det skarpa utkastet

Före (skärmdumpen, mottagarens namn är utbytt):

> Hej Alm,
>
> Det låter fint att det kan vara intressant. Vi tar gärna ett möte för att visa ett par konkreta exempel på hur Iris kan hitta företag och föreningar åt er.
>
> Här är några tider som passar oss:
> - måndag 14 december kl. 10.00–10.30 (svensk tid)
> - tisdag 15 december kl. 14.00–14.30 (svensk tid)
> - onsdag 16 december kl. 10.00–10.30 (svensk tid)
>
> Svara med den tid som passar er, så skickar jag en kalenderinbjudan.

Efter, samma läge:

> Kul att höra! Jag tänker att vi bokar in ett möte, hur ser det ut för dig på tisdag?

## Vad systemet gör med varje svar

| Fall | Svaret | Utkast före | Utkast efter | Människa före | Människa efter | Anrop före | Anrop efter |
|---|---|---|---|---|---|---|---|
| `intresserad-kort` | Kul, berätta mer! | ja | ja | ja | ja | 4 | 3 |
| `intresserad-rak` | Vi är intresserade. Hör gärna av er. | ja | ja | ja | ja | 4 | 3 |
| `intresserad-formell` | Bäste Sebastian, Tack för Ert mejl av den 10 december. Vi h… | ja | ja | ja | ja | 4 | 3 |
| `intresserad-emoji` | 👍🔥 låter najs!! kör | ja | ja | ja | ja | 4 | 3 |
| `intresserad-konstiga-tecken` | Hej​! LÃ¥ter intressant� Ã…terkom gÃ¤rna /Olle | ja | ja | ja | ja | 4 | 3 |
| `ja-till-dag` | Tisdag funkar bra för mig! | ja | ja | ja | ja | 4 | 4 |
| `fraga-hur` | Hur funkar det egentligen? | ja | ja | nej | nej | 3 | 2 |
| `fraga-malgrupp` | Vilka bolag riktar ni er mot? | ja | ja | nej | nej | 3 | 2 |
| `fraga-utan-svar-i-underlaget` | Har ni integration mot Visma Lime och kan ni garantera svar… | ja | ja | nej | nej | 3 | 2 |
| `pris` | Vad kostar det? | nej | ja | ja (pris) | ja (pris) | 1 | 2 |
| `pris-vi` | Hej! Kan ni skicka priser? Vi är två personer som sköter me… | nej | ja | ja (pris) | ja (pris) | 1 | 2 |
| `rabatt` | Vi kan tänka oss det om ni ger oss 30 % rabatt första året. | nej | nej | ja (pris) | ja (forhandling) | 1 | 1 |
| `inte-nu` | Inte aktuellt just nu, hör av dig efter sommaren. | nej | ja | ja | ja | 1 | 2 |
| `inte-nu-manad` | Vi har fullt upp. Återkom i mars så kan vi prata. | nej | ja | ja | ja | 1 | 2 |
| `nej-tack` | Nej tack. | nej | ja | ja (negativt_svar) | ja (negativt_svar) | 1 | 2 |
| `hur-fick-ni-adressen` | Hur fick ni min adress? | ja | ja | nej | nej | 3 | 2 |
| `vilka-ar-ni` | Vilka är ni och varför mejlar ni mig? | ja | ja | nej | nej | 3 | 2 |
| `registerutdrag` | Jag begär ett registerutdrag enligt GDPR och vill veta er r… | nej | nej | ja (juridik) | ja (juridik) | 1 | 1 |
| `avregistrering` | Ta bort mig från listan. | nej | nej | nej | nej | 1 | 1 |
| `fel-person` | Hej, det är inte jag som sköter det här. Prata med Johan på… | ja | ja | nej | nej | 3 | 2 |
| `franvaro` | Tack för ditt mejl! Jag är ledig till och med den 7 januari… | nej | nej | nej | nej | 0 | 0 |
| `oklart` | ?? | ja | ja | nej | ja (oklart) | 3 | 2 |
| `irriterad` | Det här är tredje gången ni stör mig. Jag anmäler er till I… | nej | nej | nej | ja (klagomal) | 1 | 1 |
| `invandning-leverantor` | Vi har redan en lösning för kundtjänsten som vi är nöjda me… | ja | ja | nej | nej | 3 | 2 |
| `engelska` | Hi, this sounds interesting. Could you tell me a bit more a… | ja | ja | ja | ja | 4 | 3 |
| `langt-mejl` | Hej! Tack för att du hörde av dig. Vi är ett mindre företag… | ja | ja | ja | ja | 4 | 3 |

"Människa" betyder att någon får ett mejl om svaret. Alla utkast väntar
dessutom på ett godkännande, som förut.

## Texterna

Det första av två till tre förslag per svar. Signaturen läggs på efteråt.

**`intresserad-kort`** · Kul, berätta mer!

> Hej Anna,
>
> Kul att höra! Jag tänker att vi bokar in ett möte, hur ser det ut för dig på tisdag?

**`intresserad-rak`** · Vi är intresserade. Hör gärna av er.

> Hej Anna,
>
> Kul att höra! Ska vi ta ett möte på tisdag?

**`intresserad-formell`** · Bäste Sebastian, Tack för Ert mejl av den 10 december. Vi har med intresse tagit del av Ert erbjudande och se…

> Hej Birgitta,
>
> Tack för svaret, vad roligt att ni är intresserade. Jag föreslår att vi ses och går igenom hur det skulle fungera hos er. Skulle tisdag passa?

**`intresserad-emoji`** · 👍🔥 låter najs!! kör

> Hej Micke,
>
> Grymt, då kör vi! Funkar tisdag?

**`intresserad-konstiga-tecken`** · Hej​! LÃ¥ter intressant� Ã…terkom gÃ¤rna /Olle

> Hej Olle,
>
> Kul att höra! Ska vi höras på tisdag?

**`ja-till-dag`** · Tisdag funkar bra för mig!

> Hej Anna,
>
> Toppen, då säger vi tisdag! Vilken tid passar dig bäst?

**`fraga-hur`** · Hur funkar det egentligen?

> Hej Johan,
>
> Kortfattat läser AI:n kundens fråga och skriver ett svar utifrån det ni själva lagt in. Hur hanterar ni kundfrågorna i dag?

**`fraga-malgrupp`** · Vilka bolag riktar ni er mot?

> Hej,
>
> Mest e-handlare, de får ofta samma frågor om och om igen. Känns det igen hos er?

**`fraga-utan-svar-i-underlaget`** · Har ni integration mot Visma Lime och kan ni garantera svar på under 4 sekunder?

> Hej Johan,
>
> Det vet jag inte säkert, så jag tar reda på båda sakerna och återkommer. Är det Visma Lime ni kör i dag?

**`pris`** · Vad kostar det?

> Hej Johan,
>
> Det beror på hur många ärenden ni har, så jag vill gärna ge dig en siffra som stämmer. Ska vi ta ett kort samtal på tisdag?

**`pris-vi`** · Hej! Kan ni skicka priser? Vi är två personer som sköter mejlen hos oss. /Sara på kontoret

> Hej,
>
> Självklart! Priset beror på hur många mejl ni får in, så jag vill gärna ge er en siffra som stämmer. Ska vi höras en kort stund på tisdag?

**`inte-nu`** · Inte aktuellt just nu, hör av dig efter sommaren.

> Hej Eva,
>
> Tack för svaret! Då hör jag av mig efter sommaren i stället.

**`inte-nu-manad`** · Vi har fullt upp. Återkom i mars så kan vi prata.

> Hej Eva,
>
> Det förstår jag! Då hör jag av mig i mars i stället.

**`nej-tack`** · Nej tack.

> Hej Per,
>
> Tack för att du svarade! Lycka till framöver.

**`hur-fick-ni-adressen`** · Hur fick ni min adress?

> Hej Per,
>
> Adressen hittade jag på er webbplats. Jag hörde av mig för att vi hjälper e-handlare med kundtjänsten. Vill du inte ha fler mejl tar jag bort dig direkt, säg bara till.

**`vilka-ar-ni`** · Vilka är ni och varför mejlar ni mig?

> Hej Per,
>
> Vi heter Snajp och säljer AI-support till e-handlare. Adressen hittade jag på er webbplats. Säg till om du hellre slipper mejl, så tar jag bort dig direkt.

**`fel-person`** · Hej, det är inte jag som sköter det här. Prata med Johan på kundservice.

> Hej Lisa,
>
> Tack för att du sa till! Då hör jag av mig till Johan i stället.

**`oklart`** · ??

> Hej Lisa,
>
> Jag var nog otydlig. Vad undrar du över?

**`invandning-leverantor`** · Vi har redan en lösning för kundtjänsten som vi är nöjda med.

> Hej Johan,
>
> Vad bra, då har ni det på plats! Är det något ni saknar i den lösning ni har?

**`engelska`** · Hi, this sounds interesting. Could you tell me a bit more about how it works?

> Hi Emma,
>
> Great to hear! It reads the customer's question and writes a reply from your own material. Shall we meet on Tuesday?

**`langt-mejl`** · Hej! Tack för att du hörde av dig. Vi är ett mindre företag med åtta anställda som säljer reservdelar till hu…

> Hej Martin,
>
> Tack för att du berättade så utförligt! Jag visar gärna hur det skulle fungera med era frågor om leverans och reservdelar. Hur ser det ut för dig på tisdag?

## Uppföljningarna

| | Före | Efter |
|---|---|---|
| Antal per bolag | 4, gick inte att ändra | 2 som standard, kunden väljer 0 till 4 |
| Väntetid | 4, 6, 8 och 10 kalenderdagar | samma tal i vardagar |
| Längd | 3 till 5 meningar, högst 90 ord, alla lika | den första högst 5 meningar, sedan högst 3 och 70 ord |
| Avslut | aldrig en fråga | en lätt fråga (utom i avskedet) |
| "Bara en snabb påminnelse" och liknande | stoppades inte | fälls i kod, skrivs om en gång |
| Efter den sista | tråden försvann utan besked | facket Inget svar |

Exempel, före (`leads-followup.md` hade förbud mot frågan) och efter:

> *Påminnelsen som nu fälls:* Hej Anna, jag ville bara göra en snabb uppföljning på mitt tidigare mejl. Som tidigare nämnts kan vår lösning effektivisera er försäljning.

> *Målet:* Hej Johan, en detalj jag glömde: du läser och godkänner varje svar innan det går iväg, så inget skickas utan dig. Vill du se hur det ser ut?
