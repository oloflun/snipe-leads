# Mejl till Buddy (utkast 4)

Skicka efter releasen till main. Kontrollera först de två punkterna märkta [kontrollera]. Bilderna står längst ned.

---

**Ämne:** Uppdateringar efter fredagen, och hur vi skyddar er data

Hej [namn],

Tack för ett bra möte i fredags och för värdefull feedback. Det här har vi byggt sedan dess.

**Nytt i Snajp**

- **Avsändare** (bild 1–2). Under Inställningar › Mejl väljer ni hur mejlen går ut:
  - från er egen domän;
  - via er egen inkorg, så att svaren syns i Snajp;
  - från en adress hos oss, till exempel buddy@viasnajp.se, där svaren skickas vidare till er.

  Sidan visar alltid vilken adress som används.
- **Integritetspolicyn** hämtas från er webbplats när ni kommer igång och går att ändra under Inställningar › Företaget. Saknas något som behövs för att skicka, visas det innan ni godkänner.
- **Produkter som projekt.** Varje produkt har egen målgrupp, egna erbjudanden och egna mejlupplägg, och ni kan testa flera upplägg mot varandra.
- **Team** (bild 3). Bjud in kollegor som ägare, admin, säljare eller läsare. En säljare kan begränsas till vissa produkter eller till sina egna leads.
- **Kunskapsbasen.** Lägg till enskilda sidor från er webbplats. Alla sidor som läses blir underlag för Iris.
- **Kontaktuppgifter.** Bolag utan hittad webbplats eller mejl söks igen på fler sätt innan de hamnar i ringlistan.

**Hur er data skyddas**

1. **Eget fack i databasen.** Varje kunds uppgifter är avgränsade i själva databasen, inte bara i koden. Vi testar det automatiskt vid varje ändring.
2. **Kundlistan lämnar aldrig er dator i klartext.** Er webbläsare gör om bolagsnamn, organisationsnummer och domän till koder med en nyckel som är unik för er. Vi kan bara se om ett visst bolag står på listan, inte vilka som gör det. De bolagen kontaktas aldrig. [kontrollera: att provet med en snäv körning är gjort och gav noll träffar]
3. **Ni styr vår åtkomst** (bild 4–5). Vår support kommer bara in i er arbetsyta när ni har öppnat för det, i 1, 7 eller 30 dagar. Varje besök syns i en logg under Inställningar › Säkerhet. [kontrollera: att kravet på ert tillstånd är påslaget]
4. **Era kopplingar stannar hos er.** Inloggningar till brevlåda och kalender sparas krypterade. Svar knyts till rätt tråd med en unik kod, aldrig genom att någon läser innehållet.
5. **Vår testmiljö skickar ingenting.** Vi prövar ändringar i en kopia av tjänsten. Därifrån skickas inga mejl, ändringar raderas inom 48 timmar, och en skyddad kundlista kopieras aldrig dit.

**Källor:** offentliga bolagsregister, bolagens egna webbplatser, platsannonser och pressmeddelanden. Kontaktpersoner via en extern leverantör är förberett, men slås på först med ert godkännande.

Mer finns i vår [integritetspolicy](https://www.snajp.se/integritetspolicy) och i våra [villkor](https://www.snajp.se/villkor). Ett personuppgiftsbiträdesavtal skickar vi gärna.

Vi visar gärna skyddet av kundlistan i er egen arbetsyta. Säg till när det passar.

Vänliga hälsningar
Anton

---

**Bilder:**

1. Inställningar › Mejl, "Så går era mejl i dag". Ta om bilden när viasnajp.se är påslagen.
2. Inställningar › Mejl, "Hur ni skickar".
3. Team, "Bjud in".
4. Säkerhet, Supportåtkomst. Ta om bilden när `SUPPORTATKOMST_KRAVS` är på.
5. Säkerhet, Åtkomstlogg.

**Ha svar redo, inte i mejlet:** vilken adress Serventus-utskicket gick från. Slå upp det i Resends logg.
