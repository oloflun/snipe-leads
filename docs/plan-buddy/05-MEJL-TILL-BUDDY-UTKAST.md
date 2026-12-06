# Mejl till Buddy (utkast 3, personligt)

Skicka först efter releasen till main. Kontrollera innan att de två punkterna märkta [kontrollera] stämmer. Bilderna står i ordning längst ned.

---

**Ämne:** Det ni tog upp i fredags, och hur vi skyddar er data

Hej [namn],

Tack för att ni tog er tid i fredags, och för att ni var så raka. Onboardingen höll inte måttet. Ni ska inte behöva leta efter var man lägger in en integritetspolicy eller undra vilken adress mejlen går ifrån. Vi har ägnat helgen åt det ni tog upp, och här är var det står i dag.

**Det ni fastnade på**

- **Avsändaren.** Under Inställningar › Mejl ser ni nu precis hur era mejl går, och ni väljer själva bland tre sätt (bild 1–2):
  - era egna mejl, med er egen domän;
  - er egen inkorg, så att svaren syns i Snajp;
  - en adress hos oss, t.ex. buddy@viasnajp.se. Den skapas automatiskt, och svaren skickas vidare till er.

  Inget mejl går ut förrän valet är gjort, och inget går längre från Snajps egen adress.
- **Integritetspolicyn.** Snajp letar nu upp länken på er webbplats när ni kommer igång. Ni kan också ändra den under Inställningar › Företaget. Saknas något som stoppar ett utskick står det före klicket, med en länk dit, och vi får samtidigt ett ärende om det.
- **Produkter och upplägg.** Varje produkt är nu ett eget projekt, med egen målgrupp, egna erbjudanden och egna mejlupplägg. Ni kan bygga egna upplägg och testa flera mot varandra.
- **Kunskapsbasen.** Ni kan lägga till sidor från er webbplats direkt under "Ny artikel". Alla sidor som läses blir underlag för Iris. När ni bara har Leads tittar hämtningen först på vad ni säljer.
- **Kontaktuppgifterna.** Ett bolag som saknar webbplats eller mejl söks nu igen på fler sätt innan det läggs i ringlistan. Svea Elresurser hittas nu.
- **Avregistreringen** heter nu "Vill du inte få fler mejl från oss? Klicka här", med en kortare länk.
- **Team** (bild 3). Bjud in kollegor som ägare, admin, säljare eller läsare. En säljare kan begränsas till vissa produkter eller till sina egna leads.

**Hur er data skyddas, i klartext**

Ni frågade om ni kan lita på oss innan ni kopplar in era system. Så här är det byggt:

1. **Er data ligger i ett eget fack.** Varje kunds uppgifter är märkta med kunden, och spärren sitter i själva databasen. Även om något i vår kod skulle bli fel, lämnar databasen bara ut rader som hör till den som frågar. Vi provar det med automatiska tester vid varje ändring.
2. **Er kundlista lämnar aldrig er dator i klartext.** När ni laddar upp listan över befintliga kunder räknar er webbläsare om bolagsnamn, organisationsnummer och domän till koder, med en nyckel som är unik för er. Vi har bara koderna, och kan bara svara ja eller nej på om ett visst bolag står på listan. Bolagen på listan kontaktas inte, varken när Iris letar leads eller när ett mejl skickas. Vi har provat det med en snäv körning i exakt den målgrupp, storlek och region som listan gäller. [kontrollera: att provet är gjort och gav noll träffar]
3. **Ni bestämmer när vi får titta in** (bild 4–5). Vår support kommer in i er arbetsyta bara när ni har öppnat för det: en dag, sju dagar eller 30 dagar. Varje gång någon av oss tittar står det i en logg som ni själva ser under Inställningar › Säkerhet. [kontrollera: att kravet på ert tillstånd är påslaget]
4. **Era kopplingar stannar hos er.** Inloggningsuppgifter till brevlåda och kalender sparas krypterade och används bara för er. Ett svar på ert utskick hittar rätt tråd genom en kod i svarsadressen, aldrig genom att någon läser innehållet. Använder ni en adress hos oss hålls era svar isär från alla andras på samma sätt.
5. **Vår testmiljö skickar ingenting.** Vi provar ändringar i en kopia av tjänsten innan de når er. Därifrån går inga mejl, den kopplas aldrig till era system, och allt som ändras där raderas inom 48 timmar. En skyddad kundlista kopieras aldrig dit.

**Varifrån uppgifterna kommer**

- **Bolagen:** offentliga bolagsregister och bolagens egna webbplatser.
- **Händelser:** offentliga platsannonser och pressmeddelanden.
- **Kontaktpersoner via en leverantör** (som också sammanställer uppgifter från LinkedIn) har vi byggt, men det är inte påslaget. Det slås på först när det står i vår policy och ni har sagt ja.

Allt står i vår [integritetspolicy](https://www.snajp.se/integritetspolicy) och i våra [villkor](https://www.snajp.se/villkor). Där står också vilka leverantörer vi använder och var de finns. Vill ni ha ett personuppgiftsbiträdesavtal att skriva under skickar vi det.

Om ni vill visar vi gärna skyddet av kundlistan i er egen arbetsyta, med en lista ni själva väljer. Säg bara till när det passar.

Vänliga hälsningar
Anton

---

**Bilder att bifoga:**

1. Inställningar › Mejl, "Så går era mejl i dag". **Ta om bilden** när viasnajp.se är påslagen.
2. Inställningar › Mejl, "Hur ni skickar".
3. Team, "Bjud in".
4. Säkerhet, Supportåtkomst. **Ta om bilden** när spärren är på (`SUPPORTATKOMST_KRAVS`).
5. Säkerhet, Åtkomstlogg.

**Svara inte i mejlet, men ha svar redo:** Serventus AB. Vilken adress utskicket gick från ska slås upp i Resends logg innan ni pratar med dem igen.
