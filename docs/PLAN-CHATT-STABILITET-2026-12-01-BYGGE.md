# Chattens stabilitet (del 1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Den anonyma chatten (widgeten och kundernas chattlänkar) tål 100 frågor i ett samtal och trettio besökare samtidigt, visar aldrig en teknisk text och låser aldrig en fråga.

**Architecture:** Inga nya delar. Taken för den anonyma chatten räknas om till frågor och bokförs vid mottagandet (`rate_limit_db.py`). Chattens jobb får lägena `queued` och `processing` som jobblagret redan har, och dubbelsändningsskyddet släpper döda jobb. Varje besked som kan nå en besökare får en kod, och chatten visar bara texter ur en egen tvåspråkig tabell.

**Tech Stack:** FastAPI och asyncpg (`snajp-support/app`), Redis-strömmar, Next.js och React (`app/`, `components/`, `lib/`), pytest, `node --test`.

**Spec:** `docs/PLAN-CHATT-STABILITET-2026-12-01.md` (godkänd av Sebbe 2026-12-01). Läs den först.

## Global Constraints

- Gren: `widget/chatt-stabilitet` (från `origin/development`). Committa lokalt efter varje uppgift. **Pusha inte och öppna ingen PR** förrän Sebbe sagt vart arbetet ska.
- Ingen prompt, modell, modellvariabel, region eller AI-grind ändras. Rör inte `agent-core/`, `app/agent/support_systemprompt.py`, `support_playbook.py` eller vad agenten läser.
- Ingen migration. `platform_rate_events.scope_kind` tillåter bara `tenant`, `user` och `ip`.
- Testchatten (`testMode`) och hjälprutan (`hjalpMode`) i `SupportChat.tsx` ska bete sig som i dag. Ändringarna i komponenten gäller den anonyma chatten: `!testMode && !hjalpMode`.
- Varje användarvänd text finns på svenska och engelska (INV-COPY-001). Ingen text till en besökare får innehålla en statuskod, ordet "status" eller två språk i samma rad.
- Loggrader och larm bär slag och kund, aldrig frågans text.
- INV-JOB-001, INV-JOB-002 och INV-SEC-010 ska vara gröna. Köade leadsjobb får aldrig falla för att de väntar (INV-JOB-002): regler om kötid läggs i chattens kod, inte i jobblagrets `get()`.
- Skriv kommentarer på svenska, i kodbasens stil: varför, inte vad.
- Kommandon. Backend, från `snajp-support/`: `PY=/c/Users/sebbe/Desktop/snipe-leads/snajp-support/.venv/Scripts/python.exe`, sedan `$PY -m pytest <fil> -q`. Webb, från roten: `node --test <fil>`, `npm test`, `npx tsc --noEmit`.
- Sju tester i `tests/crm/test_handelser_webhooks.py` och `tests/crm/test_sparr.py` faller lokalt också på orörd `development`. De hör inte hit.
- Commit-meddelanden på svenska i repots stil (`feat(chatt): …`, `fix(chatt): …`), med raden `Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>` sist.

## Review Focus

1. **Ett köat jobb som ingen arbetare tar** (arbetarna är döda): samma fråga ska få ett nytt försök efter 300 sekunder, inte vara låst i en timme. Test i uppgift 4.
2. **Okänd kölängd** (Redis svarar utan `lag`, eller kastar): frågan tas emot som vanligt. Test i uppgift 3.
3. **En äldre, cachad klient mot den nya backenden:** den läser `error` som text och ska fortfarande få en läsbar svensk mening. Test i uppgift 5.
4. **En engelsk besökare som når ett tak eller en full kö:** engelsk text, aldrig backendens svenska. Test i uppgift 6.
5. **Redis eller databasen faller mitt i ett samtal** (503 med `error` och `referens`, utan kod): chatten visar det allmänna beskedet, och texten ligger kvar i fältet. Test i uppgift 6.

---

### Task 1: Taken för den anonyma chatten räknas i frågor

**Files:**
- Modify: `snajp-support/app/api/rate_limit_db.py`
- Modify: `snajp-support/app/api/chat.py` (`chat()`, `hantera_strom_jobb()`)
- Modify: `app/api/snajp-support/_lib.ts` (huvudet för demochatten)
- Test: `snajp-support/tests/api/test_chatt_anonyma_tak.py`

**Interfaces:**
- Produces, i `rate_limit_db.py`:
  - Konstanter som ersätter `CHATT_SESSION_HOURLY_LLM_CALLS`, `CHATT_SESSION_DAILY_LLM_CALLS` och `CHATT_IP_HOURLY_LLM_CALLS`: `CHATT_SESSION_TIMME = 150`, `CHATT_SESSION_DYGN = 500`, `CHATT_ADRESS_TIMME = 600`, `CHATT_KUND_TIMME = 400`, och för demon `DEMOCHATT_SESSION_TIMME = 20`, `DEMOCHATT_SESSION_DYGN = 60`, `DEMOCHATT_ADRESS_TIMME = 40`.
  - `Scope.per_fraga: bool = False` ersätter `Scope.forbokat`. Ett scope med `per_fraga=True` bokför en händelse i `forboka()` och ingenting i `record()`.
  - `chatt_kundtak(slug: str | None) -> int`: `SUPPORT_CHATT_TIMTAK_<SLUG>` ur miljön om det är ett tal, annars `CHATT_KUND_TIMME`. Samma namnregel som `budget._miljonamn`.
  - `anonyma_chattscopes(tenant_id, *, session, ip_id, slug: str | None = None, demo: bool = False) -> list[Scope]`. Lämnar session per timme, session per dygn (`bokfor=False`, `text="session_dygn"`), adress per timme och kundens tak för chatten: `Scope("tenant", "chatt:" + tenant_id, chatt_kundtak(slug), per_fraga=True)`. Med `demo=True` gäller demons tal och kundens tak utelämnas.
  - `RateLimitDbExceededError.kod: str`: `"tak_dygn"` för `text == "session_dygn"`, `"tak_kund"` för `scope_kind == "tenant"`, annars `"tak_timme"`.
- Händelsens `kind` är oförändrat `LLM_CALL`. Räknarna skiljs åt av prefixet `chatt:` på identiteten.

- [ ] **Step 1: Skriv de fallande testerna** i `test_chatt_anonyma_tak.py` (ersätt de tester som räknar i modellanrop):

```python
async def test_en_fraga_bokfors_en_gang_oavsett_antal_steg():
    # forboka ger 1 på session, adress och kundens chattak; record(…, 7) lägger inget till
    assert await _antal(storage, "user", sid) == 1
    assert await _antal(storage, "ip", ip_id) == 1
    assert await _antal(storage, "tenant", "chatt:" + TENANT) == 1

async def test_hundra_fragor_i_en_session_nekas_inte():        # 100 mottagna, den 101:a passerar enforce
async def test_sessionens_timtak_stoppar_vid_150():             # fel.kod == "tak_timme"
async def test_sessionens_dygnstak_stoppar_vid_500():           # fel.kod == "tak_dygn"
async def test_adressens_tak_stoppar_vid_600():                 # fel.kod == "tak_timme"
async def test_kundens_chattak_stoppar_vid_400_och_ror_inte_testchattens_rakning():
    # 400 frågor på "chatt:"+TENANT; räknaren ("tenant", TENANT) är 0; fel.kod == "tak_kund"
def test_kundens_chattak_gar_att_satta_per_kund(monkeypatch):   # SUPPORT_CHATT_TIMTAK_LIVRUSTNING=900 -> 900; "abc" -> 400
async def test_demon_behaller_sina_tak():                       # demo=True: 20, 60, 40 och inget kundtak
async def test_ett_fallande_uppslag_slapper_bara_det_taket():
    # count_rate_events kastar för det första scopet; det andra är fullt -> RateLimitDbExceededError
```

- [ ] **Step 2: Kör och se dem falla.** `$PY -m pytest tests/api/test_chatt_anonyma_tak.py -q`. Väntat: de nya faller på saknade namn.
- [ ] **Step 3: Bygg om `rate_limit_db.py`** enligt Interfaces. I `enforce()` byts `return` i `except` mot `continue`. Uppdatera modulens kommentar överst: taken räknas i frågor, och varför (ett svar är 4 till 16 modellanrop).
- [ ] **Step 4: Koppla in i `chat.py`.** I `chat()`: när `anonym` är sant är `scopes = anonyma`, alltså utan `scopes_for(...)` (kundens delade tak på 400 modellanrop gäller inte den anonyma chatten längre). `demo` läses ur huvudet `x-snajp-demochatt == "1"`. I strömmens nyttolast läggs `"rate_limit_demochatt": demo` och `"rate_limit_slug": <kundens slug>` (samma värde som `app/budget.py` använder för `SUPPORT_BUDGET_<SLUG>`; se där hur det slås upp), och `hantera_strom_jobb` bygger om scopes på samma sätt. 429-svaret bär koden: `HTTPException(429, detail={"message": str(error), "kod": error.kod})`.
- [ ] **Step 5: Sätt huvudet i proxyn.** I `app/api/snajp-support/_lib.ts`: när anropet går med demonyckeln (ingen eller okänd slug) skickas `X-Snajp-Demochatt: 1`. En registrerad kund får aldrig huvudet.
- [ ] **Step 6: Kör.** `$PY -m pytest tests/api/test_chatt_anonyma_tak.py tests/test_chatt_strom.py -q` och `npx tsc --noEmit`. Väntat: gröna.
- [ ] **Step 7: Commit.** `feat(chatt): taken för den anonyma chatten räknas i frågor och tål 100+`

### Task 2: Taken håller mot verkligt samtidiga anrop i Postgres

**Files:**
- Create: `snajp-support/tests/db/test_chattak_db.py`

**Interfaces:**
- Consumes: `anonyma_chattscopes`, `enforce`, `forboka` (uppgift 1).

- [ ] **Step 1: Skriv testerna** i samma stil som de andra filerna i `tests/db/` (de körs mot riktig Postgres i CI och hoppas över lokalt utan databas):

```python
async def test_kundens_chattrakning_tas_emot_av_tabellen(storage):
    # forboka med Scope("tenant", "chatt:"+tenant, …, per_fraga=True); count_rate_events == 1.
    # Fäller om radens scope_kind eller identitet bryter mot tabellens villkor: bokföringen sväljer annars felet.

async def test_samtidiga_fragor_overskrider_taket_med_hogst_antalet_samtidiga(storage):
    # tak 10; 40 anrop av (enforce -> forboka) i asyncio.gather i omgångar om 8
    # antal bokförda <= 10 + 8, och varje anrop efter att räknaren passerat 10 nekas
```

- [ ] **Step 2: Kör lokalt.** `$PY -m pytest tests/db/test_chattak_db.py -q`. Väntat: överhoppade utan databas, gröna med.
- [ ] **Step 3: Commit.** `test(chatt): taken prövade mot Postgres med samtidiga anrop`

### Task 3: Kön: tolv arbetare, läget `queued`, besked till den som väntar, och gräns för kölängden

**Files:**
- Modify: `snajp-support/app/config.py:376` (`chat_workers: int = 12`)
- Modify: `snajp-support/app/jobs/store.py` (`reservera`, `get`)
- Modify: `snajp-support/app/jobs/stream.py` (`ChattStrom.kolangd`)
- Modify: `snajp-support/app/api/chat.py` (`chat()`, `_process()`, `get_job()`)
- Modify: `snajp-support/app/main.py` (`/health/ready`)
- Modify: `lib/snajp/chattfas.ts`
- Test: `snajp-support/tests/api/test_chatt_ko.py` (ny), `snajp-support/tests/test_chatt_strom.py`, `lib/snajp/chattfas.test.ts`

**Interfaces:**
- Produces:
  - `reservera(idem_nyckel, *, tenant_id=None, status: str = "processing") -> tuple[str, bool]` i båda jobblagren.
  - `get()` i båda jobblagren lägger till `kotid_s: float` (sekunder sedan `created`) när läget är `queued`. `created` läcker fortfarande inte.
  - `ChattStrom.kolangd() -> int | None`: antalet poster som ännu inte lämnats till gruppen (`XINFO GROUPS`, fältet `lag` för gruppen). `None` när fältet saknas eller anropet kastar.
  - I `chat.py`: `MAX_VANTANDE = 150`, `KO_BESKED_EFTER_S = 5`.
  - `GET /api/jobs/{id}` svarar `"fas": "ko"` när läget är `queued` och `kotid_s > KO_BESKED_EFTER_S`.
  - I `chattfas.ts`: `FASER.ko = { sv: "Många frågar just nu. Din fråga står på tur.", en: "Many people are asking right now. Your question is next in line." }`, och `pollpaus(forsok)` ger 1000 för `forsok < 20` (1500 och 2500 som förut).

- [ ] **Step 1: Skriv de fallande testerna.**

```python
# tests/api/test_chatt_ko.py
async def test_chattens_jobb_ar_koat_tills_arbetet_borjar():
    # efter POST: jobs.get(job_id)["status"] == "queued"; efter _process: "completed"
async def test_tidsgransen_raknas_fran_att_arbetet_borjar():
    # jobb skapat för 700 s sedan och startat nu står som "processing", inte "failed"
async def test_den_som_vantat_i_ko_far_fasen_ko():
    # queued, created för 6 s sedan -> GET /api/jobs/{id} ger fas == "ko"; 2 s sedan -> ingen fas
async def test_full_ko_tar_inte_emot_fragan():
    # kolangd() == 151 -> 429, detail == {"message": …, "kod": "ko_full"}; inget jobb, ingen bokföring
async def test_okand_kolangd_tar_emot_fragan():
    # kolangd() -> None, och kolangd() som kastar -> 202
async def test_halsan_visar_kons_langd():
    # GET /health/ready -> svar["chattko"] == {"vantande": 3}
```

```ts
// lib/snajp/chattfas.test.ts
assert.equal(fastext("ko").sv, "Många frågar just nu. Din fråga står på tur.");
assert.equal(pollpaus(0), 1000);
```

- [ ] **Step 2: Kör och se dem falla.**
- [ ] **Step 3: Bygg.** `chat()` reserverar och skapar jobbet med `status="queued"`. `_process()` börjar med `await app_state.jobs.start(job_id)`. Kölängden prövas efter taken och budgeten och före reservationen; `ko_full` svarar 429 med `Retry-After: 30`. `kolangd()` får aldrig fälla ett anrop.
- [ ] **Step 4: Kör.** `$PY -m pytest tests/api/test_chatt_ko.py tests/test_chatt_strom.py tests/invariants/test_inv_job_001.py tests/api/test_chatt_anonyma_tak.py -q` och `node --test lib/snajp/chattfas.test.ts`. Väntat: gröna. Rätta de äldre tester som väntar sig `processing` direkt efter POST.
- [ ] **Step 5: Commit.** `feat(chatt): tolv arbetare, köläge med besked, och gräns för kölängden`

### Task 4: Dubbelsändningsskyddet släpper döda jobb

**Files:**
- Modify: `snajp-support/app/jobs/store.py` (`hitta_reserverat`, `reservera`, ny `slapp_reservation`)
- Modify: `snajp-support/app/api/chat.py` (`chat()`, ny `uppgivet_strom_jobb`)
- Modify: `snajp-support/app/main.py:245` (`ChattStrom(jobs.client, vid_uppgivet=...)`)
- Test: `snajp-support/tests/api/test_chatt_lasning.py` (ny)

**Interfaces:**
- Produces:
  - `hitta_reserverat(idem_nyckel) -> str | None` lämnar bara ut ett jobb som finns och inte står som `failed`. Annars tas nyckeln bort och svaret är `None`. Gäller båda lagren.
  - `slapp_reservation(idem_nyckel) -> None` i båda lagren.
  - I `chat.py`: `ALLMANT_FEL = "Svaret gick inte att ta fram den här gången. Prova gärna igen om en liten stund."` (den mening som i dag står inskriven i `_process`), `KOTID_GRANS_S = 300`, och `async def uppgivet_strom_jobb(app_state, payload: dict) -> None`.
- Consumes: `kotid_s` ur `get()` (uppgift 3).

- [ ] **Step 1: Skriv de fallande testerna.**

```python
async def test_fallen_kolaggning_slapper_fragan():
    # enqueue kastar -> 503 med detail["kod"] == "kunde_inte_ta_emot"; jobbet står som failed;
    # samma klient_id igen -> 202 med ETT NYTT job_id, utan "dubblett"
async def test_misslyckat_jobb_ger_nytt_forsok_for_samma_fraga():
    # jobs.fail(job_id, …) -> nästa POST med samma klient_id ger nytt jobb (minneslagret och Redis)
async def test_pagaende_jobb_ges_fortfarande_tillbaka():
    # queued 10 s, och processing -> {"dubblett": True} med samma job_id
async def test_koat_jobb_som_ingen_tar_slapps_efter_300_sekunder():
    # queued, created för 301 s sedan -> nästa POST ger nytt jobb, och det gamla står som failed
async def test_uppgivet_jobb_marks_misslyckat_direkt():
    # uppgivet_strom_jobb(app_state, {"job_id": j, "tenant_id": t}) -> status failed, error == ALLMANT_FEL;
    # ett jobb som redan är completed rörs inte
```

- [ ] **Step 2: Kör och se dem falla.** `$PY -m pytest tests/api/test_chatt_lasning.py -q`
- [ ] **Step 3: Bygg.** I `chat()`: finns ett reserverat jobb som står `queued` med `kotid_s > KOTID_GRANS_S` märks det misslyckat, reservationen släpps och flödet går vidare till ett nytt jobb. `enqueue` läggs i `try`: vid fel `jobs.fail(job_id, ALLMANT_FEL)`, `slapp_reservation(idem)` och `HTTPException(503, detail={"message": ALLMANT_FEL, "kod": "kunde_inte_ta_emot"})`. I Redis-lagrets `reservera`: förlorar anropet `SET NX` och det befintliga jobbet saknas eller är `failed`, skrivs nyckeln över med det nya jobbet. `uppgivet_strom_jobb` bokför också utfallet: `chattlarm.bokfor(…, lyckades=False, klass="uppgivet", ms=0)`.
- [ ] **Step 4: Kör.** `$PY -m pytest tests/api/test_chatt_lasning.py tests/api/test_chatt_anonyma_tak.py tests/test_chatt_strom.py tests/invariants -q`. Väntat: gröna.
- [ ] **Step 5: Commit.** `fix(chatt): en fråga som fallit går att skicka igen direkt`

### Task 5: Varje besked till en besökare bär en kod

**Files:**
- Modify: `snajp-support/app/api/chat.py` (budget- och avtalssvaren, `_FELKODER`)
- Modify: `app/api/snajp-support/_lib.ts`, `app/api/snajp-support/chat/route.ts`, `app/api/snajp-support/jobs/[jobId]/route.ts`
- Test: `snajp-support/tests/api/test_chatt_koder.py` (ny)

**Interfaces:**
- Produces, koderna (hela listan, som uppgift 6 översätter): `tak_timme`, `tak_dygn`, `tak_kund`, `budget`, `avtal`, `ko_full`, `kunde_inte_ta_emot`, `kvot`, `kreditslut`, `tidsgrans`, `for_stor`, `kunde_inte_starta`.
  - Backendens felsvar: `{"detail": {"message": <svensk text>, "kod": <kod>}}`.
  - `GET /api/jobs/{id}`: `error_kod` som i dag (`kvot`, `kreditslut`, `tidsgrans`).
  - Proxyns svar: `{"error": <svensk text>, "kod": <kod>}`. `_lib.ts` lyfter `detail.kod` till `kod` när `kod` saknas, och `error` sätts ur `detail.message` som i dag.
  - `chat/route.ts`: 403 och 422 ger `kod: "kunde_inte_starta"` och texten `"Chatten kunde inte starta. Ladda om sidan och försök igen."` (bara svenska i `error`), 413 ger `kod: "for_stor"`, skurspärren ger `kod: "tak_timme"`.

- [ ] **Step 1: Skriv de fallande testerna.**

```python
async def test_varje_avvisning_bar_kod_och_svensk_text():
    # tak per timme, tak per dygn, kundens tak, budget, avtal: status och detail["kod"] enligt listan,
    # och detail["message"] är en icke-tom svensk mening (det en äldre klient visar)
async def test_jobbets_tidsgrans_bar_koden_tidsgrans():
    # jobb med error == TIDSGRANS_FEL -> GET /api/jobs/{id} ger error_kod == "tidsgrans"
```

- [ ] **Step 2: Kör och se dem falla.** `$PY -m pytest tests/api/test_chatt_koder.py -q`
- [ ] **Step 3: Bygg** backendens svar och proxyns tre filer enligt Interfaces. Raden med båda språken (`KUNDE_INTE_STARTA`) försvinner.
- [ ] **Step 4: Kör.** `$PY -m pytest tests/api/test_chatt_koder.py tests/invariants/test_inv_sec_010.py -q`, `npx tsc --noEmit`. Väntat: gröna. INV-SEC-010 läser `chat/route.ts` som text: raden `proxyToBackend("/api/chat", init, tenant)` och `arSessionsidentitet(parsed.customer_email)` före den ska stå kvar ordagrant.
- [ ] **Step 5: Commit.** `feat(chatt): varje besked till en besökare bär en kod`

### Task 6: Chattens tabell från kod till text

**Files:**
- Create: `lib/snajp/chattbesked.ts`, `lib/snajp/chattbesked.test.ts`

**Interfaces:**
- Produces (filen har inga importer, så att `node --test` kan läsa den):
  - `type Sprak = "sv" | "en"`
  - `CHATTBESKED: Record<string, { sv: string; en: string }>` med koderna i uppgift 5 samt `allmant`, `offline` och `vantar_lange`.
  - `chattbesked(kod: unknown, sprak: Sprak): string`: tabellens text, eller `allmant` för en okänd kod.
  - `kodUrSvar(status: number, kropp: unknown): string`: `kropp.kod`, annars `kropp.detail.kod`, annars `"offline"` när `kropp.offline === true`, annars efter status (429 ger `tak_timme`, 413 `for_stor`, 403 `kunde_inte_starta`), annars `allmant`.
- Texterna, ordagrant:

| Kod | Svenska | Engelska |
|---|---|---|
| `allmant`, `tidsgrans`, `kunde_inte_ta_emot` | Svaret gick inte att ta fram den här gången. Prova gärna igen om en liten stund. | The answer could not be produced this time. Please try again in a little while. |
| `tak_timme` | Det har kommit många frågor på kort tid. Vänta en stund och försök igen. | A lot of questions have come in a short time. Please wait a moment and try again. |
| `tak_dygn` | Du har ställt många frågor i dag, så chatten tar en paus till i morgon. Hör gärna av dig direkt till oss så hjälper vi dig vidare. | You have asked a lot of questions today, so the chat is taking a break until tomorrow. Feel free to contact us directly and we will help you. |
| `tak_kund`, `ko_full`, `kvot` | Det är många som frågar just nu. Försök igen om en liten stund. | Many people are asking right now. Please try again in a little while. |
| `budget` | Chatten har nått sitt tak för i dag. Hör gärna av dig direkt till oss, eller försök igen i morgon. | The chat has reached its limit for today. Feel free to contact us directly, or try again tomorrow. |
| `avtal` | Chatten är inte öppnad ännu. Försök gärna igen senare. | The chat is not open yet. Please try again later. |
| `kreditslut`, `offline` | Chatten går inte att nå just nu. Försök gärna igen om en liten stund. | The chat cannot be reached right now. Please try again in a little while. |
| `for_stor` | Bilden är för stor. Prova en mindre. | The image is too large. Try a smaller one. |
| `kunde_inte_starta` | Chatten kunde inte starta. Ladda om sidan och försök igen. | The chat could not start. Reload the page and try again. |
| `vantar_lange` | Det tar längre än vanligt. Svaret kommer här så fort det är klart. | This is taking longer than usual. The answer will appear here as soon as it is ready. |

- [ ] **Step 1: Skriv de fallande testerna.**

```ts
test("varje kod har text på båda språken, utan statuskod och utan två språk i en rad", () => {
  for (const [kod, t] of Object.entries(CHATTBESKED)) {
    for (const text of [t.sv, t.en]) {
      assert.ok(text.trim().length > 0, kod);
      assert.doesNotMatch(text, /\b[1-5]\d\d\b|status| \/ /i, kod);
    }
  }
});
test("okänd kod ger det allmänna beskedet", () => assert.equal(chattbesked("nagot_nytt", "sv"), CHATTBESKED.allmant.sv));
test("engelsk besökare får engelska vid tak och full kö", () => {
  assert.equal(chattbesked("tak_timme", "en"), CHATTBESKED.tak_timme.en);
  assert.equal(chattbesked("ko_full", "en"), CHATTBESKED.ko_full.en);
});
test("koden läses ur kroppen, annars ur status", () => {
  assert.equal(kodUrSvar(429, { kod: "tak_dygn" }), "tak_dygn");
  assert.equal(kodUrSvar(429, { detail: { kod: "ko_full" } }), "ko_full");
  assert.equal(kodUrSvar(429, { error: "text" }), "tak_timme");
  assert.equal(kodUrSvar(413, null), "for_stor");
  assert.equal(kodUrSvar(503, { offline: true }), "offline");
});
test("503 från ett fallet Redis, utan kod, ger det allmänna beskedet", () =>
  assert.equal(kodUrSvar(503, { error: "Tjänsten är tillfälligt otillgänglig.", referens: "abc" }), "allmant"));
```

- [ ] **Step 2: Kör och se dem falla.** `node --test lib/snajp/chattbesked.test.ts`
- [ ] **Step 3: Skriv `lib/snajp/chattbesked.ts`** enligt Interfaces och tabellen.
- [ ] **Step 4: Kör.** `node --test lib/snajp/chattbesked.test.ts`. Väntat: grönt.
- [ ] **Step 5: Commit.** `feat(chatt): en tabell från kod till besked på svenska och engelska`

### Task 7: Chatten visar bara tabellens texter, och ett sent svar kommer fram

**Files:**
- Create: `lib/snajp/samtalslista.ts`, `lib/snajp/samtalslista.test.ts`
- Modify: `lib/snajp/chattfas.ts`, `lib/snajp/chattfas.test.ts`
- Modify: `components/snajp/SupportChat.tsx` (`JobbSvar`, `send()`)

**Interfaces:**
- Consumes: `chattbesked`, `kodUrSvar` (uppgift 6); `fas: "ko"` (uppgift 3); `error_kod` (uppgift 5).
- Produces:
  - I `chattfas.ts`: `EFTERPOLL_PAUS_MS = 5000`, `EFTERPOLL_FORSOK = 120` (tio minuter).
  - I `samtalslista.ts` (inga importer): `laggInSvar<T extends { id: string }>(lista: T[], efterId: string, svar: T, taBortId?: string): T[]`. Lägger `svar` direkt efter posten med `efterId` och tar bort posten med `taBortId`. Finns inte `efterId` läggs svaret sist. Listan som skickas in ändras inte.

- [ ] **Step 1: Skriv de fallande testerna** för `laggInSvar`:

```ts
test("svaret hamnar efter sin fråga, och väntebeskedet tas bort", () =>
  assert.deepEqual(laggInSvar([f1, vantar, f2, s2], "f1", s1, "vantar").map((m) => m.id), ["f1", "s1", "f2", "s2"]));
test("saknas frågan läggs svaret sist", () =>
  assert.deepEqual(laggInSvar([f2], "f1", s1).map((m) => m.id), ["f2", "s1"]));
test("listan som skickas in ändras inte", () => { const l = [f1]; laggInSvar(l, "f1", s1); assert.equal(l.length, 1); });
```

- [ ] **Step 2: Kör och se dem falla.** `node --test lib/snajp/samtalslista.test.ts`
- [ ] **Step 3: Skriv `samtalslista.ts` och konstanterna i `chattfas.ts`.**
- [ ] **Step 4: Bygg om `send()` för den anonyma chatten** (`!testMode && !hjalpMode`). Testchatten och hjälprutan går kvar på dagens väg, rad för rad.
  - Varje felbubbla får sin text ur `chattbesked(kod, localeRef.current) + kontaktrad()`. Koden kommer ur `kodUrSvar(response.status, payload)` vid ett avvisat POST, ur `job.error_kod` vid ett fallet jobb, `"offline"` för offline-lägena och `"allmant"` för allt annat (nätfel, avbrott, 404 på jobbet, okända undantag). `payload.error`, `payload.detail`, `job.error` och `felmeddelande()` visas aldrig.
  - `JobbSvar` får fältet `error_kod?: string`.
  - När `POLL_FORSOK` tagit slut: lägg en systembubbla med `vantar_lange`, lämna `send()` som vid ett mottaget svar (fältet låses upp), och fortsätt hämta jobbet i bakgrunden var `EFTERPOLL_PAUS_MS` i högst `EFTERPOLL_FORSOK` försök. Blir jobbet klart: `setMessages((nu) => laggInSvar(nu, frageId, svar, vanteId))`. Faller det, eller tar försöken slut: byt väntebubblans text mot `allmant`. Slingan avbryts när komponenten avmonteras (`alive.current`).
- [ ] **Step 5: Kör.** `npm test`, `npx tsc --noEmit`, `npm run lint`. Väntat: gröna.
- [ ] **Step 6: Commit.** `feat(chatt): bara egna besked i chatten, och ett sent svar läggs in när det kommer`

### Task 8: Skurspärren i Next räknar pollningen per jobb

**Files:**
- Modify: `lib/snajp/anonymtak.ts`, `lib/snajp/anonymtak.test.ts`
- Modify: `app/api/snajp-support/jobs/[jobId]/route.ts`

**Interfaces:**
- Produces: `SKURTAK.chatt = new Glidfonster(120, 60_000)`, `SKURTAK.jobb = new Glidfonster(120, 60_000)` med nyckeln `` `${ip}:${jobId}` ``, och `SKURTAK.jobbAdress = new Glidfonster(6000, 60_000)` med nyckeln `ip`. Routen prövar båda.

- [ ] **Step 1: Skriv de fallande testerna.**

```ts
test("trettio besökare bakom samma adress stör inte varandras pollning", () => {
  for (let jobb = 0; jobb < 30; jobb += 1)
    for (let i = 0; i < 60; i += 1) assert.ok(SKURTAK.jobb.prova(`1.2.3.4:jobb-${jobb}`, 0).tillaten);
});
test("ett och samma jobb får högst 120 hämtningar per minut", () => { /* den 121:a nekas */ });
test("frågor per adress och minut är 120", () => { /* den 121:a nekas */ });
```

- [ ] **Step 2: Kör och se dem falla.** `node --test lib/snajp/anonymtak.test.ts`
- [ ] **Step 3: Bygg** konstanterna och routens två kontroller.
- [ ] **Step 4: Kör.** `node --test lib/snajp/anonymtak.test.ts`, `npx tsc --noEmit`. Väntat: gröna.
- [ ] **Step 5: Commit.** `fix(chatt): pollningens skurspärr räknas per jobb, så att ett kontor inte spärrar sig självt`

### Task 9: Historiken läses med en fråga per svar

**Files:**
- Modify: `snajp-support/app/storage/base.py`, `postgres.py`, `memory.py`
- Modify: `snajp-support/app/minne/arbetsminne.py:269-301` (`alla_samtalsrader`)
- Test: `snajp-support/tests/test_arbetsminne.py`

**Interfaces:**
- Produces: `get_messages_for_conversations(tenant_id: str, conversation_ids: list[str]) -> dict[str, list[dict[str, Any]]]` i lagringens protokoll och båda lagren. Varje lista är ordnad på `created_at`, som `get_messages`. Ett samtal utan meddelanden saknas i svaret. Tom lista in ger `{}` utan databasanrop.

- [ ] **Step 1: Skriv de fallande testerna.**

```python
async def test_alla_samtalsrader_ger_samma_rader_som_forut():
    # tre ärenden med egna samtal, ett utan conversation_id: raderna i samma ordning som dagens utfall
async def test_alla_samtalsrader_laser_meddelandena_med_ett_anrop():
    # räkna anropen: get_messages 0 gånger, get_messages_for_conversations 1 gång
```

- [ ] **Step 2: Kör och se dem falla.** `$PY -m pytest tests/test_arbetsminne.py -q`
- [ ] **Step 3: Bygg.** I Postgres: en fråga med `conversation_id = any($2::uuid[])`, genom `self._scoped(tenant_id)` som `get_messages`. `alla_samtalsrader` behåller sin ordning (äldsta ärendet först) och sin märkning av raderna.
- [ ] **Step 4: Kör.** `$PY -m pytest tests/test_arbetsminne.py tests/agent/test_support_conversation.py -q`. Väntat: gröna.
- [ ] **Step 5: Commit.** `perf(chatt): historiken läses med en fråga per svar i stället för en per ärende`

### Task 10: Stopp och kötid syns för oss

**Files:**
- Modify: `snajp-support/app/chattlarm.py`
- Modify: `snajp-support/app/api/chat.py` (anropen), `scripts/overvakning.py`
- Test: `snajp-support/tests/test_chattlarm.py`, `snajp-support/tests/test_driftjobb_railway.py`

**Interfaces:**
- Produces, i `chattlarm.py`:
  - `STOPP_FONSTER_SEKUNDER = 3600`, `STOPP_MINST = 10`, `KOTID_LARM_S = 60`.
  - `async def bokfor_stopp(storage, *, tenant_id: str | None, slag: str) -> None`. Kastar aldrig. Skriver en loggrad med fälten `slag` och `tenant`, och larmar (plattformshändelse och prioriterat mejl, högst ett per kund, slag och klocktimme) när `STOPP_MINST` stopp av samma slag för samma kund ligger i fönstret. `nollstall()` tömmer också det här fönstret.
- Consumes: koderna i uppgift 5 som `slag`; `kotid_s` (uppgift 3).

- [ ] **Step 1: Skriv de fallande testerna.**

```python
async def test_tio_stopp_av_samma_slag_larmar_en_gang():   # 9 -> inget; den 10:e -> ett larm; den 11:e samma timme -> inget nytt
async def test_stopp_raknas_per_kund_och_slag():           # 9 tak_timme + 9 budget, eller 9 + 9 över två kunder -> inget larm
async def test_stopploggen_bar_slag_och_kund_men_ingen_text():
async def test_lang_kotid_raknas_som_fel_i_felprocentlarmet():
    # ett jobb som börjar efter 61 s i kö bokförs med lyckades=False, klass="kotid"; 59 s bokförs inte
```

- [ ] **Step 2: Kör och se dem falla.** `$PY -m pytest tests/test_chattlarm.py -q`
- [ ] **Step 3: Bygg.** `chat()` anropar `bokfor_stopp` vid varje avvisning med kod (`tak_timme`, `tak_dygn`, `tak_kund`, `budget`, `ko_full`, `kunde_inte_ta_emot`). `hantera_strom_jobb` läser `kotid_s` ur jobbposten innan arbetet börjar och bokför lång kötid.
- [ ] **Step 4: Utöka övervakningen.** `scripts/overvakning.py` prövar `https://www.snajp.se/embed/<nyckel>` och `https://www.snajp.se/api/widget/<nyckel>` (200) för nyckeln i miljövariabeln `WIDGET_NYCKEL`. Utan variabeln hoppas de två kontrollerna över: `/api/widget/` finns inte i produktionen före releasen. Test i `test_driftjobb_railway.py`: med variabeln finns båda adresserna bland kontrollerna, utan den ingen av dem.
- [ ] **Step 5: Kör.** `$PY -m pytest tests/test_chattlarm.py tests/test_driftjobb_railway.py tests/api -q`. Väntat: gröna.
- [ ] **Step 6: Commit.** `feat(chatt): larm när besökare stoppas eller frågor står länge i kö`

### Task 11: Provet lokalt, genom proxyn

**Files:**
- Create: `scripts/chattprov.py`, `tests/test_chattprov.py` (skripttesterna i roten)
- Modify: `snajp-support/app/config.py`, `snajp-support/app/simulation/sim_agent.py` (fördröjning i simuleringen)
- Create: `snajp-support/lokal_chattprov_backend.py`

**Interfaces:**
- Produces:
  - `Settings.sim_fordrojning_s: float = 0.0` (miljövariabeln `SIM_FORDROJNING_S`). `run_sim_agent` väntar så länge innan den svarar. Noll ändrar ingenting.
  - `lokal_chattprov_backend.py`: som `lokal_stack_backend.py`, men kräver `REDIS_URL`, sätter `SIM_FORDROJNING_S=6` och `CHAT_WORKERS=12` om de inte är satta, och tömmer LLM-nycklarna så att simuleringen gäller.
  - `scripts/chattprov.py --bas <url> --kund <slug> --besokare N --fragor M [--samma-adress] [--ut fil.json]`. Varje besökare får en egen session (`<uuid>@session.snajp.se`) och ställer sina frågor i följd genom `POST /api/snajp-support/chat` och `GET /api/snajp-support/jobs/<id>?tenant=<slug>`, som widgeten. Utan `--samma-adress` får varje besökare en egen adress i `x-real-ip` (bara lokalt).
  - Ren funktion för testerna: `sammanfatta(matningar: list[dict]) -> dict` med `antal`, `svar`, `nekade` (lista av koder), `fel`, `median_s`, `median_forsta_10_s`, `median_sista_10_s` och `kvot_sista_mot_forsta`. Skriptet avslutar med kod 1 när `svar != antal`.

- [ ] **Step 1: Förkontroll av den lokala miljön.** `python scripts/lokal_stack.py --kontrollera` (Postgres). Redis: `docker run -d --name chattprov-redis -p 6379:6379 redis:7` om Docker är igång. Är den inte det: starta `fakeredis.TcpFakeServer(("127.0.0.1", 6379))` ur backendens venv och pröva med `tests/test_chatt_strom.py` att strömmen går mot den. Går varken Docker eller fakeredis: stanna och säg det till Sebbe. Provet får inte ersättas av minnesvägen, som saknar kö.
- [ ] **Step 2: Skriv de fallande testerna** för `sammanfatta` (median, kvoten mellan sista och första tio, nekade koder räknas, ett uteblivet svar räknas som fel) och för att `sim_fordrojning_s` fördröjer `run_sim_agent`.
- [ ] **Step 3: Bygg** skriptet, fördröjningen och den lokala backenden.
- [ ] **Step 4: Starta stacken.** Backenden: `$PY lokal_chattprov_backend.py` (från `snajp-support/`). Webben med `SNAJP_API_URL` mot `http://127.0.0.1:8000` och `WIDGET_DEV_ORIGINS` enligt `.env.local.example`.
- [ ] **Step 5: Kör mål 1.** `python scripts/chattprov.py --bas http://localhost:3000 --kund testkund --besokare 1 --fragor 100 --ut docs/widget-2026-12/prov-100-fragor-lokalt.json`. Väntat: `svar == 100`, `nekade == []`, `fel == 0`.
- [ ] **Step 6: Kör mål 2, två gånger.** `--besokare 30 --fragor 3` och samma med `--samma-adress`. Väntat: `svar == 90`, `nekade == []`, och längsta väntan under 215 sekunder.
- [ ] **Step 7: Kör mål 4.** Stoppa Redis under ett pågående prov med tio besökare, starta den igen efter 20 sekunder och kör om samma frågor. Väntat: varje fråga som nekades eller föll går att skicka igen och får svar, och ingen står kvar som pågående.
- [ ] **Step 8: Commit.** `test(chatt): prov genom proxyn med 100 frågor och trettio besökare`, med resultatfilerna.

### Task 12: Widgeten i webbläsaren med 100 frågor

**Files:**
- Create: `docs/widget-2026-12/prov-100-fragor-webblasare.md`

- [ ] **Step 1:** Öppna testsidan med widgeten mot den lokala stacken och ställ 100 frågor i samma samtal (styr fältet och skicka-knappen med ett skript i sidan; markören är `data-chatt-skicka`).
- [ ] **Step 2:** Mät efter fråga 10 och fråga 100: antalet bubblor i DOM, tiden från tangenttryck till tecken i fältet, och tiden för en rullning från botten till toppen. Krav: ingen av tiderna vid fråga 100 över 100 ms.
- [ ] **Step 3:** Håller kravet: skriv talen i filen och lämna komponenten. Håller det inte: begränsa antalet ritade bubblor till de 60 senaste med en knapp "Visa äldre" / "Show earlier", och mät igen.
- [ ] **Step 4:** Kontrollera samtidigt mål 3 och 4 med ögonen: framkalla tak, full kö, ett fallet jobb och ett stoppat Redis, på svenska och engelska, och läs varje bubbla. Ingen bubbla får innehålla en statuskod, kontaktraden ska stå med, och efter ett fel som hindrade mottagandet ska texten ligga kvar i fältet.
- [ ] **Step 5: Commit.** `docs(widget): prov med 100 frågor i webbläsaren`

### Task 13: Beslut, dokumentation och rättelsen av slutrapporten

**Files:**
- Modify: `docs/BESLUT.md`, `docs/WIDGET.md`, `docs/widget-2026-12/SLUTRAPPORT.md`, `.env.local.example`

- [ ] **Step 1:** Nytt beslut överst i `docs/BESLUT.md`, daterat, med Sebbe som beslutsfattare och hans krav ordagrant ("får inte ge felkoder eller bli slö efter 100 frågor", "hantera många olika frågor samtidigt", "säkerställ att den inte låser sig"). Det ersätter talen i beslutet 2026-12-01 "Den anonyma chatten får tak per besökare". Skriv ut vad som inte är beslutat: dygnsbudgetens storlek (Anton), vart grenen ska, och provet mot development.
- [ ] **Step 2:** `docs/WIDGET.md`: avsnitten "Skyddet mot missbruk" och "Drift och larm" med de nya talen, koderna, kön och de nya larmen. `SUPPORT_CHATT_TIMTAK_<SLUG>`, `SIM_FORDROJNING_S` och `WIDGET_NYCKEL` i `.env.local.example` där de hör hemma.
- [ ] **Step 3:** `docs/widget-2026-12/SLUTRAPPORT.md`: rätta uppgiften om att Livrustning saknar dygnsbudget i produktionen (det globala taket på 2 miljoner tokens gäller), och lägg till att budgeten räcker till ungefär 75 svar per dygn.
- [ ] **Step 4:** Kör hela sviten en sista gång: `$PY -m pytest tests --ignore=tests/db -q` (från `snajp-support/`), `$PY -m pytest tests/invariants -q`, `npm test`, `npx tsc --noEmit`, `npm run lint`. Väntat: grönt, utom de sju kända i `tests/crm/`.
- [ ] **Step 5: Commit.** `docs(chatt): beslut, guide och rättad slutrapport för chattens stabilitet`

### Task 14: Provet mot development (kräver Sebbes ja, görs inte utan det)

- [ ] **Step 1:** Fråga Sebbe om provet får köras: ungefär 190 riktiga frågor mot kunden `testkund` i development, omkring 30 kr, och riktiga ärenden hos testkunden. Grenen måste först vara driftsatt i development, vilket kräver beslutet om vart den ska.
- [ ] **Step 2:** Kör `scripts/chattprov.py --bas <developments webbadress> --kund testkund` för mål 1 och mål 2. Väntat: alla får svar, inga nekade, och `kvot_sista_mot_forsta <= 1.2`. Faller kvoten för att agentens underlag växer skrivs det upp för del 2 och rättas inte här. Avvisar leverantören anrop vid tolv arbetare sänks `chat_workers` till det tal som höll.
- [ ] **Step 3:** Pröva besökarens adress bakom Railways kant med Sebbe: två enheter på olika nät ställer var sin fråga, och räknarna för adressen ska vara två.
- [ ] **Step 4:** Skriv utfallet i `docs/widget-2026-12/SLUTRAPPORT.md`, också det som inte gick att pröva.
