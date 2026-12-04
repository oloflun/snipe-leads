# Ansökans svar, färdiga att klistra in

Planen 2026-12-04, del F0 steg 16. Engelska, som Googles och Microsofts formulär. Fält
markerade `[FYLLS I]` kräver Antons uppgifter eller adresser som inte finns än
(checklistorna i samma mapp säger var de kommer ifrån). Skickas in av Anton (steg 19).

## Google: OAuth consent screen (Branding)

| Fält | Värde |
|---|---|
| App name | Snajp |
| User support email | `[FYLLS I: läst brevlåda på snajp.se, checklista-etapp1.md steg 2]` |
| App logo | 120 × 120 px, PNG, Snajps logotyp utan text som påstår något om Google `[FYLLS I: fil]` |
| Application home page | `https://[FYLLS I: produktionens domän, t.ex. www.snajp.se]/` |
| Application privacy policy link | `https://[domän]/integritetspolicy` (avsnittet `#kalender` beskriver kopplingen) |
| Application terms of service link | `https://[domän]/villkor` (preliminära, se `docs/JURIDIK_ATGARDER.md`) |
| Authorized domains | `snajp.se` (verifierad i Search Console av projektets ägare) |
| Developer contact information | `[FYLLS I]` |

## Google: Data access (scopes)

| Scope | User-facing description (Googles) | Justification (klistra in) |
|---|---|---|
| `.../auth/calendar.freebusy` | See the availability on Google Calendars you have access to | Snajp's meeting assistant proposes meeting times to business leads. It reads only free/busy intervals of the connected user's primary calendar (POST /freeBusy), so that proposed times never overlap the user's existing commitments. The intervals are used in memory and not stored. No event details are read. A narrower scope does not exist; event-reading scopes would expose subjects and attendees we do not need. |
| `.../auth/calendar.events.owned` | See, create, change, and delete events on Google calendars you own | When a person at the customer approves a meeting confirmation, Snajp creates the meeting in the user's own calendar with a Google Meet link and the lead as attendee (events.insert with conferenceDataVersion=1, sendUpdates=all). It then reads back only that event to see whether the lead accepted or declined and whether the user moved or deleted it, and moves or cancels it if the lead asks by email. This is narrower than calendar.events and calendar, which reach calendars the user does not own. |

Utförlig motivering per behörighet: `behorigheter-motivering.md`.

**Demo video (YouTube, unlisted):** `[FYLLS I: adress efter steg 15]`

**How will the scopes be used (fritext, om formuläret frågar):**

> Snajp is a B2B sales and support assistant. Its meeting assistant books meetings
> between our customer's staff and business leads by email. A user connects their own
> Google Calendar under Settings › Calendar after an in-app explanation of exactly what
> is read and created, with a link to our privacy policy. With calendar.freebusy we read
> only busy intervals to avoid proposing clashing times. With calendar.events.owned we
> create the confirmed meeting with a Meet link and invitation, and read, move or cancel
> only events we created. We never read subjects, attendees or descriptions of other
> events. Data from Google APIs is not sent to any language model, not used for
> advertising, not sold and not used to train models, in line with the Google API
> Services User Data Policy including Limited Use. Users can disconnect at any time,
> which deletes our tokens and revokes them at Google.

## Microsoft: App registration (Branding & properties)

| Fält | Värde |
|---|---|
| Name | Snajp |
| Logo | Samma som hos Google `[FYLLS I: fil]` |
| Home page URL | `https://[domän]/` |
| Terms of service URL | `https://[domän]/villkor` |
| Privacy statement URL | `https://[domän]/integritetspolicy` |
| Publisher domain | `snajp.se` (verifierad i Entra med DNS-post) |
| MPN ID (verified publisher) | `[FYLLS I: Partner ID efter checklista-microsoft.md steg 6]` |

**API permissions (Microsoft Graph, delegated):** `Calendars.ReadWrite`, `offline_access`.
Inloggningen (Auth.js) använder samma registrering och begär bara identitet
(`openid`, `profile`, `email`, `User.Read`).

**Permission justification (om Microsoft frågar, till exempel i en publisher attestation):**

> Calendars.ReadWrite: read the signed-in user's busy times (calendarView with only start,
> end and showAs selected) and create, move, cancel and read back the meetings Snajp books
> with business leads, including a Teams link and the lead as attendee.
> offline_access: keep the connection working when a lead replies days later; refresh
> tokens are rotated and stored encrypted.

## Redirect URIs (frysta före ansökan)

| Leverantör | Typ | Adress |
|---|---|---|
| Google, webbens klient (inloggning) | Web | `https://[domän]/api/auth/callback/google` |
| Google, backendens klient (kalendern) | Web | `https://[domän]/api/kalender/aterkomst/google` |
| Microsoft (samma registrering) | Web | `https://[domän]/api/auth/callback/microsoft-entra-id` och `https://[domän]/api/kalender/aterkomst/microsoft` och `https://[domän]/kalender-for-it` (administratörens godkännande) |

`[domän]` är `PUBLIK_BAS_URL` i backenden och `SITE_URL` i webben, och måste vara samma
värde (backenden bygger återanropet ur sin variabel, webben tar emot det).
