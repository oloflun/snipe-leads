# Svarsutkast och uppföljningar: nuläget 2026-12-13

Mätt på `origin/development` (ad78d5cf) före omarbetningen. Jämförelsen efter
står i [`svarsutkast-jamforelse.md`](svarsutkast-jamforelse.md).

## Hur det är mätt, och vad det inte visar

De 26 påhittade svaren i `snajp-support/evals/svarsutkast.json` kördes genom
den riktiga kedjan (`app/leads/svar.py:hantera_prospektsvar`) mot MemoryStorage.
**Modellen var ersatt**: klassen är den förväntade för fallet, och modellens
brödtext är orden "MODELLENS TEXT". Tabellen visar alltså vad *koden* gör med
varje slags svar, inte hur modellen formulerar sig.

Riktig modelltext finns i ett fall: utkastet Sebbe skickade som skärmdump. En
mätning med riktig modell mot development gick inte att göra. Alla tio
evalnycklar i `.env.deploy` gav 401, och nycklarna till AI Studio är spärrade
(403, fakturering). Nya evalkunder skapas med `python -m evals.kor forbered`.

## Det skarpa utkastet (skärmdumpen)

Mottagarens namn är utbytt.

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
>
> Vänliga hälsningar,

Körningen nedan återskapar allt efter andra stycket ord för ord, utan modell:

```
Hej Anna,

MODELLENS TEXT.

Här är några tider som passar oss:
- måndag 14 december kl. 10.00–10.30 (svensk tid)
- tisdag 15 december kl. 14.00–14.30 (svensk tid)
- onsdag 16 december kl. 10.00–10.30 (svensk tid)

Svara med den tid som passar er, så skickar jag en kalenderinbjudan.
```

## Vad koden gör med varje svar

| Fall | Svaret | Klass | Utkast | Människa | Modellanrop |
|---|---|---|---|---|---|
| `intresserad-kort` | Kul, berätta mer! | positivt | ja | ja | 4 |
| `intresserad-rak` | Vi är intresserade. Hör gärna av er. | positivt | ja | ja | 4 |
| `intresserad-formell` | Bäste Sebastian,Tack för Ert mejl av den 10 december. Vi har med intre… | positivt | ja | ja | 4 |
| `intresserad-emoji` | 👍🔥 låter najs!! kör | positivt | ja | ja | 4 |
| `intresserad-konstiga-tecken` | Hej!LÃ¥ter intressant�Ã…terkom gÃ¤rna /Olle | positivt | ja | ja | 4 |
| `ja-till-dag` | Tisdag funkar bra för mig! | positivt | ja | ja | 4 |
| `fraga-hur` | Hur funkar det egentligen? | fraga | ja | nej | 3 |
| `fraga-malgrupp` | Vilka bolag riktar ni er mot? | fraga | ja | nej | 3 |
| `fraga-utan-svar-i-underlaget` | Har ni integration mot Visma Lime och kan ni garantera svar på under 4… | fraga | ja | nej | 3 |
| `pris` | Vad kostar det? | fraga | nej | ja (pris) | 1 |
| `pris-vi` | Hej! Kan ni skicka priser? Vi är två personer som sköter mejlen hos os… | fraga | nej | ja (pris) | 1 |
| `rabatt` | Vi kan tänka oss det om ni ger oss 30 % rabatt första året. | invandning | nej | ja (pris) | 1 |
| `inte-nu` | Inte aktuellt just nu, hör av dig efter sommaren. | aterkom | nej | ja | 1 |
| `inte-nu-manad` | Vi har fullt upp. Återkom i mars så kan vi prata. | aterkom | nej | ja | 1 |
| `nej-tack` | Nej tack. | negativt | nej | ja (negativt_svar) | 1 |
| `hur-fick-ni-adressen` | Hur fick ni min adress? | fraga | ja | nej | 3 |
| `vilka-ar-ni` | Vilka är ni och varför mejlar ni mig? | fraga | ja | nej | 3 |
| `registerutdrag` | Jag begär ett registerutdrag enligt GDPR och vill veta er rättsliga gr… | fraga | nej | ja (juridik) | 1 |
| `avregistrering` | Ta bort mig från listan. | avregistrering | nej | nej | 1 |
| `fel-person` | Hej, det är inte jag som sköter det här. Prata med Johan på kundservic… | fraga | ja | nej | 3 |
| `franvaro` | Tack för ditt mejl! Jag är ledig till och med den 7 januari och läser … | autosvar | nej | nej | 0 |
| `oklart` | ?? | fraga | ja | nej | 3 |
| `irriterad` | Det här är tredje gången ni stör mig. Jag anmäler er till Integritetss… | avregistrering | nej | nej | 1 |
| `invandning-leverantor` | Vi har redan en lösning för kundtjänsten som vi är nöjda med. | invandning | ja | nej | 3 |
| `engelska` | Hi, this sounds interesting. Could you tell me a bit more about how it… | positivt | ja | ja | 4 |
| `langt-mejl` | Hej!Tack för att du hörde av dig. Vi är ett mindre företag med åtta an… | positivt | ja | ja | 4 |

## Vad som är fel, och var det sitter

1. **Tidslistan är en kodmall, inte modellens text.** `moten.kodstycke_forslag`
   skriver "Här är några tider som passar oss:", tre punkter och "Svara med den
   tid som passar er …" på varje positivt svar. Ingen promptändring kunde ha
   tagit bort den.
2. **"(svensk tid)" skrivs av `moten.formatera_tid`** i varje tid, också när
   båda parter sitter i Sverige.
3. **Tiderna är påhittade när ingen kalender är kopplad.** `foresla_tider` tar
   kl. 10 och 14 på de närmaste mötesdagarna utan att veta om värden är ledig.
4. **Prompten ber om invändningshantering, inte om ett svar.** Skrivsteget fick
   "erkänn poängen innan du bemöter den" även när prospektet sagt ja, vilket ger
   meningar som "Det låter fint att det kan vara intressant".
5. **Hälsningen tar kontaktfältet, inte den som svarade.** "Hej Alm," kommer
   ur kontaktnamnet i registret.
6. **Ett enda förslag.** Den som vill svara på ett annat sätt får skriva om.
7. **Raka svar saknas på vanliga frågor.** Pris, "inte nu" och "nej tack" ger
   inget utkast alls.
8. **Ett argt svar syns inte.** `irriterad` (klagomål och hot om anmälan) spärrar
   adressen men ingen människa får veta det.
9. **Inget kvalitetsfilter på tonen.** Faktagrinden prövar siffror och kunder,
   men inget stoppar standardfraser, listor, två frågor eller tidszoner.
10. **Engelska svar besvaras på svenska.** `language_gate.confirm_language_state`
    anropas aldrig i drift, så trådens språk lämnar aldrig svenska.

## Uppföljningarna

- Fyra uppföljningar per tråd, efter 4, 6, 8 och 10 **kalenderdagar**; antalet
  går inte att ställa in.
- 3 till 5 meningar och högst 90 ord i varje, oavsett vilken i ordningen.
- Avslutet får aldrig vara en fråga (`leads-followup.md`), så mottagaren får
  inget lätt att svara på.
- Efter den sista händer ingenting: tråden försvinner ur fliken utan besked.
