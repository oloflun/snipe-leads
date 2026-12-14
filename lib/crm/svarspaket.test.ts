import assert from "node:assert/strict";
import { test } from "node:test";
import { readFileSync } from "node:fs";
import { SVARSPAKET_EXEMPEL, SVARSPAKET_SAKNAS, besvara, lasSvarspaket, svarFranPost, svarspaketSaknasSvar, svarspaketetsKalla, valjSvar, type Svarspaket } from "./svarspaket.ts";
import { SVARSPAKETSEXEMPEL } from "../../app/forhandsvisning/crm/svar/svarspaket-exempel.ts";

const ORIGIN = "https://snajp.test";
const url = (vag: string) => new URL(vag, ORIGIN);

/** Ett påhittat paket i den form app/granskare/svarspaket.py bygger. */
function paket(): Svarspaket {
  const lista = JSON.stringify({ data: [{ id: "00000000-0000-4000-8000-000000000001", name: "Exempel 1" }], next_cursor: null });
  return {
    version: 1,
    adress: "/dashboard/bolag",
    status: { bred: 200, telefon: 200 },
    svar: [
      { vy: "bred", metod: "GET", url: "/api/snajp-support/crm/v1/companies?limit=&sort=updated", typ: "fetch", status: 200, innehallstyp: "application/json", kropp: lista },
      { vy: "bred", metod: "GET", url: "/api/snajp-support/crm/v1/companies?limit=&sort=updated&relation=prospect", typ: "fetch", status: 200, innehallstyp: "application/json", kropp: '{"data":[],"next_cursor":null}' },
      { vy: "telefon", metod: "GET", url: "/api/snajp-support/crm/v1/companies?limit=&sort=updated", typ: "fetch", status: 200, innehallstyp: "application/json", kropp: '{"data":[],"next_cursor":"id-9"}' },
      { vy: "bred", metod: "GET", url: "/api/snajp-support/crm/v1/companies/00000000-0000-4000-8000-000000000001/history", typ: "xhr", status: 500, innehallstyp: "application/json", kropp: '{"detail":{"code":"internal","meddelande":"Påhittad text 1."}}' },
      { vy: "bred", metod: "GET", url: "/api/snajp-support/crm/oversikt", typ: "fetch", status: 200, innehallstyp: "application/json", kropp_utelamnad: "storlek" },
      { vy: "bred", metod: "GET", url: "/api/snajp-support/crm/tillgang", typ: "fetch", status: 0, fel: "natfel" },
      { vy: "bred", metod: "GET", url: "/api/snajp-support/kb/sida", typ: "fetch", status: 404, innehallstyp: "text/html", kropp_utelamnad: "inte_json" }
    ]
  };
}

test("ett paket i fel form läses inte", () => {
  assert.equal(lasSvarspaket(null), null);
  assert.equal(lasSvarspaket({ ...paket(), version: 2 }), null);
  assert.equal(lasSvarspaket({ ...paket(), svar: "x" }), null);
  assert.equal(lasSvarspaket({ ...paket(), svar: [{ metod: "GET", url: "https://annan.example/api/x", status: 200 }] }), null);
  assert.equal(lasSvarspaket({ ...paket(), svar: [{ metod: "GET", url: "/api/x", status: "200" }] }), null);
  assert.equal(lasSvarspaket({ ...paket(), svar: [{ metod: "GET", url: "/api/x", status: 200, kropp: 5 }] }), null);
  assert.deepEqual(lasSvarspaket(JSON.parse(JSON.stringify(paket()))), paket());
});

test("anropet besvaras med svaret för samma väg, metod, frågans lägen och vy", () => {
  const p = paket();
  const anvanda = new Set<number>();
  const val = valjSvar(p, { metod: "GET", url: url("/api/snajp-support/crm/v1/companies?limit=50&sort=updated") }, "bred", anvanda);
  assert.equal(val?.index, 0);
  // Frågans kod avgör: ett annat urval får sitt eget svar.
  assert.equal(valjSvar(p, { metod: "GET", url: url("/api/snajp-support/crm/v1/companies?limit=50&sort=updated&relation=prospect") }, "bred", anvanda)?.index, 1);
  // En kod som skiljer sig från paketets är inte samma anrop.
  assert.equal(valjSvar(p, { metod: "GET", url: url("/api/snajp-support/crm/v1/companies?sort=name") }, "bred", anvanda), null);
  // Telefonvyn får telefonens svar.
  assert.equal(valjSvar(p, { metod: "GET", url: url("/api/snajp-support/crm/v1/companies?limit=50&sort=updated") }, "telefon", new Set())?.index, 2);
});

test("en skrivning, en annan väg eller ett annat ursprung besvaras aldrig ur paketet", () => {
  const p = paket();
  assert.equal(valjSvar(p, { metod: "POST", url: url("/api/snajp-support/crm/v1/companies?limit=50&sort=updated") }, "bred", new Set()), null);
  assert.equal(valjSvar(p, { metod: "GET", url: url("/api/snajp-support/crm/v1/persons") }, "bred", new Set()), null);
  assert.equal(valjSvar(p, { metod: "GET", url: new URL("https://annan.example/api/snajp-support/crm/oversikt") }, "bred", new Set(), ORIGIN), null);
  // HEAD läses som GET.
  assert.equal(valjSvar(p, { metod: "HEAD", url: url("/api/snajp-support/crm/v1/companies?sort=updated") }, "bred", new Set())?.index, 0);
});

test("samma anrop igen får samma svar när inget annat finns", () => {
  const p = paket();
  const anvanda = new Set<number>();
  const a = valjSvar(p, { metod: "GET", url: url("/api/snajp-support/crm/v1/companies?sort=updated") }, "bred", anvanda);
  const b = valjSvar(p, { metod: "GET", url: url("/api/snajp-support/crm/v1/companies?sort=updated") }, "bred", anvanda);
  assert.equal(a?.index, 0);
  assert.equal(b?.index, 0);
});

test("svaret har inspelningens status och kropp, och nätfelet faller som ett nätfel", async () => {
  const p = paket();
  const lista = svarFranPost(p.svar[0]);
  assert.ok(lista instanceof Response);
  assert.equal(lista.status, 200);
  assert.equal(lista.headers.get("content-type"), "application/json");
  assert.deepEqual(JSON.parse(await lista.text()), JSON.parse(p.svar[0].kropp!));

  const fel = svarFranPost(p.svar[3]);
  assert.ok(fel instanceof Response);
  assert.equal(fel.status, 500);
  assert.equal(((JSON.parse(await fel.text())) as { detail: { code: string } }).detail.code, "internal");

  assert.equal(svarFranPost(p.svar[5]), "natfel");
  // Ett fel utan kropp behåller sin status.
  const utanKropp = svarFranPost(p.svar[6]);
  assert.ok(utanKropp instanceof Response);
  assert.equal(utanKropp.status, 404);
  // Ett lyckat svar vars kropp inte följde med besvaras inte ur paketet.
  assert.equal(svarFranPost(p.svar[4]), null);
});

test("statusar utan kropp och statusar utanför webbläsarens gränser", () => {
  const tom = svarFranPost({ metod: "GET", url: "/api/x", typ: "fetch", status: 204, kropp: "" });
  assert.ok(tom instanceof Response);
  assert.equal(tom.status, 204);
  assert.equal(svarFranPost({ metod: "GET", url: "/api/x", typ: "fetch", status: 101 }), null);
  assert.equal(svarFranPost({ metod: "GET", url: "/api/x", typ: "fetch", status: 700, kropp: "{}" }), null);
});

test("paketet väljs i adressen, bara i förhandsvisningen och aldrig i den publika demon", () => {
  assert.deepEqual(svarspaketetsKalla("/forhandsvisning/crm/bolag", "?svarspaket=exempel"), { slag: "exempel", namn: "exempel" });
  assert.deepEqual(svarspaketetsKalla("/forhandsvisning/crm/bolag", "?svarspaket=exempel-fel"), { slag: "exempel", namn: "exempel-fel" });
  assert.deepEqual(svarspaketetsKalla("/forhandsvisning/crm/bolag", "?svarspaket=/svarspaket/F-ACDE.json"), { slag: "fil", vag: "/svarspaket/F-ACDE.json" });
  assert.equal(svarspaketetsKalla("/forhandsvisning/crm/bolag", ""), null);
  assert.equal(svarspaketetsKalla("/demo/bolag", "?svarspaket=exempel"), null);
  assert.equal(svarspaketetsKalla("/dashboard/bolag", "?svarspaket=exempel"), null);
  // Bara en fil på samma ursprung, och bara JSON.
  for (const v of ["//annan.example/x.json", "https://annan.example/x.json", "/x.js", "/../x.json", "/api/x.json", "/x.json?a=1", "/a\\b.json"]) {
    assert.deepEqual(svarspaketetsKalla("/forhandsvisning/crm/bolag", `?svarspaket=${encodeURIComponent(v)}`), { slag: "ogiltig" }, v);
  }
  assert.deepEqual(svarspaketetsKalla("/forhandsvisning/crm/bolag", "?svarspaket=okant"), { slag: "ogiltig" });
});

test("koden för ett paket som inte gick att ladda", () => {
  assert.equal(SVARSPAKET_SAKNAS, "svarspaket_saknas");
});

test("ett paket som inte gick att ladda svarar 503 med koden, på båda språken", async () => {
  const svar = svarspaketSaknasSvar(url("/api/snajp-support/crm/v1/companies"));
  assert.equal(svar.status, 503);
  const kropp = (JSON.parse(await svar.text())) as { kod: string; detail: { code: string; meddelande: string; message: string } };
  assert.equal(kropp.kod, SVARSPAKET_SAKNAS);
  assert.equal(kropp.detail.code, SVARSPAKET_SAKNAS);
  assert.match(kropp.detail.meddelande, /Svarspaketet gick inte att ladda/);
  assert.match(kropp.detail.message, /could not be loaded/);
});

// ---- Sidan Bolag mot de inbyggda exemplen ------------------------------------------------------

/**
 * Anropen sidan Bolag gör när den laddas, lästa ur sidans egen kod (components/crm/app/BolagVy.tsx)
 * och ur `crmAnrop` (lib/crm/api.ts): listan med sidans storlek och första sortering, och översikten.
 * Ändras sidans anrop fäller provet här, och exemplen byggs om (scripts/ka_svarspaket_exempel.py).
 */
function bolagssidansAnrop(): string[] {
  const vy = readFileSync(new URL("../../components/crm/app/BolagVy.tsx", import.meta.url), "utf8");
  const api = readFileSync(new URL("./api.ts", import.meta.url), "utf8");
  const prefix = /fetch\(`([^`$]+)\$\{vag\}`/.exec(api)?.[1];
  const sidstorlek = /const SIDSTORLEK = (\d+);/.exec(vy)?.[1];
  const sortering = /useState<Ordning>\("([^"]+)"\)/.exec(vy)?.[1];
  assert.ok(prefix && sidstorlek && sortering, "sidans anrop gick inte att läsa ur koden");
  assert.match(vy, /new URLSearchParams\(\{ limit: String\(SIDSTORLEK\), sort: sortering \}\)/);
  assert.match(vy, /crmAnrop<Svarssida<Bolag>>\(`\/v1\/companies\?\$\{q\}`\)/);
  assert.match(vy, /crmAnrop<Oversikt>\("\/oversikt"\)/);
  const q = new URLSearchParams({ limit: sidstorlek, sort: sortering });
  return [`${prefix}/v1/companies?${q}`, `${prefix}/oversikt`];
}

async function sidansSvar(namn: (typeof SVARSPAKET_EXEMPEL)[number], vy: "bred" | "telefon") {
  const p = lasSvarspaket(SVARSPAKETSEXEMPEL[namn]);
  assert.ok(p, `${namn} gick inte att läsa`);
  const anvanda = new Set<number>();
  const [lista, oversikt] = bolagssidansAnrop().map((vag) => {
    const svar = besvara(p, { metod: "GET", url: url(vag) }, vy, anvanda, ORIGIN);
    // Varje anrop sidan gör när den laddas besvaras ur paketet, inget går vidare till förhandsvisningens egna svar.
    assert.ok(svar && svar.svar instanceof Response, `${namn} (${vy}) besvarar inte ${vag}`);
    anvanda.add(svar.index);
    return svar.svar;
  });
  return { lista, oversikt: JSON.parse(await oversikt.text()) as { bolag: Record<string, number> } };
}

test("sidan Bolags anrop är de sidan faktiskt skickar", () => {
  assert.deepEqual(bolagssidansAnrop(), ["/api/snajp-support/crm/v1/companies?limit=50&sort=-updated", "/api/snajp-support/crm/oversikt"]);
});

test("exempel: sidan får paketets fyra bolag, och räknarna stämmer med raderna", async () => {
  for (const vy of ["bred", "telefon"] as const) {
    const { lista, oversikt } = await sidansSvar("exempel", vy);
    assert.equal(lista.status, 200);
    const rader = (JSON.parse(await lista.text()) as { data: { relation: string }[] }).data;
    assert.equal(rader.length, 4);
    assert.equal(oversikt.bolag.alla, rader.length);
    // Räknenycklarna sidan läser (BolagVy.tsx: RAKNENYCKEL) mot raderna sidan visar.
    const per = (relation: string) => rader.filter((r) => r.relation === relation).length;
    assert.equal(oversikt.bolag.kund, per("customer"));
    assert.equal(oversikt.bolag.prospekt, per("prospect"));
    assert.equal(oversikt.bolag.partner, per("partner"));
  }
});

test("exempel-tom: sidan får en tom lista och tomma räknare", async () => {
  for (const vy of ["bred", "telefon"] as const) {
    const { lista, oversikt } = await sidansSvar("exempel-tom", vy);
    assert.equal(lista.status, 200);
    assert.deepEqual((JSON.parse(await lista.text()) as { data: unknown[] }).data, []);
    assert.equal(oversikt.bolag.alla, 0);
  }
});

test("exempel-fel: listan svarar med inspelningens fel", async () => {
  for (const vy of ["bred", "telefon"] as const) {
    const { lista, oversikt } = await sidansSvar("exempel-fel", vy);
    assert.equal(lista.status, 500);
    assert.equal(oversikt.bolag.alla, 0);
  }
});

test("ett paket med en annan sortering än sidans besvarar inte sidans lista", () => {
  // Felet i läsarens första exempel: paketet bar sort=updated, sidan skickar sort=-updated, och
  // listan gick vidare till förhandsvisningens egna svar medan räknarna kom ur paketet.
  const p = lasSvarspaket(SVARSPAKETSEXEMPEL.exempel)!;
  const annan: Svarspaket = { ...p, svar: p.svar.map((post) => ({ ...post, url: post.url.replace("sort=-updated", "sort=updated") })) };
  const [lista] = bolagssidansAnrop();
  assert.equal(besvara(annan, { metod: "GET", url: url(lista) }, "bred", new Set(), ORIGIN), null);
});
