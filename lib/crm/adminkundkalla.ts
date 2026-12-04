/**
 * Kundsidans skrivvägar i Snajp CRM (steg 5.15): SAMMA server actions som dagens
 * adminsidor under `/admin/kunder`, inga nya ändpunkter och ingen väg genom kundproxyn.
 * Vyerna tar källan som ett värde, så att förhandsvisningen kan svara ur minnet med
 * exakt samma form (som plattformens, lib/crm/plattformkalla.ts).
 *
 * Läsningarna går genom adminproxyns GET (lib/crm/adminanrop.ts). Hit hör det proxyn
 * inte bär: skrivningarna (proxyn är GET-only med flit) och det som läses ur databasen
 * eller kräver serverns miljö (tilläggen, flyttvägen).
 *
 * Grinden sitter i varje action, inte i vyn: `getPlatformAdmin()` först, sedan
 * master-nyckeln, och backendens `/api/admin/*` kräver själv master-nyckeln.
 * Tilläggens databasfunktioner kontrollerar dessutom `platform_admins` själva.
 */
import { andraInloggningsmejl, hamtaKonton, skapaLosenordslank } from "@/lib/actions/adminkonton";
import { sparaKundprofil } from "@/lib/actions/agentinstruktioner";
import { sattKundAktiv } from "@/lib/actions/avstangning";
import { flyttaTillMain, hamtaFlyttbart } from "@/lib/actions/flytt";
import { provaKb } from "@/lib/actions/insyn";
import { konverteraTestkund } from "@/lib/actions/konvertera";
import { skapaKontakt, sparaKunddata, taBortKontakt, uppdateraKontakt } from "@/lib/actions/kunddata";
import { hamtaTillagg, sattTillagg } from "@/lib/actions/tillagg";

export type Adminkundkalla = {
  /** AD-043 till AD-047: ett fält i taget (lib/actions/agentinstruktioner.ts). */
  sparaProfil: typeof sparaKundprofil;
  /** AD-049: läses ur databasen (`admin_workspace_addons`), inte ur backenden. */
  hamtaTillagg: typeof hamtaTillagg;
  sattTillagg: typeof sattTillagg;
  /** AD-051. */
  sattAktiv: typeof sattKundAktiv;
  /** AD-050: torrkörning och skrivning. */
  konvertera: typeof konverteraTestkund;
  /** AD-061 till AD-066. */
  sparaKunddata: typeof sparaKunddata;
  skapaKontakt: typeof skapaKontakt;
  uppdateraKontakt: typeof uppdateraKontakt;
  taBortKontakt: typeof taBortKontakt;
  /** AD-077 (POST, skriver inget). */
  provaKb: typeof provaKb;
  /** AD-053: `null` utanför development eller när databasen inte är en spegel. */
  flyttbart: typeof hamtaFlyttbart;
  flytta: typeof flyttaTillMain;
  /** Kundens inloggningar (Anton 2026-12-04): konton, inloggningsmejl och lösenordslänk. */
  hamtaKonton: typeof hamtaKonton;
  andraInloggningsmejl: typeof andraInloggningsmejl;
  skapaLosenordslank: typeof skapaLosenordslank;
};

export const ADMINKUNDKALLA: Adminkundkalla = {
  sparaProfil: sparaKundprofil,
  hamtaTillagg,
  sattTillagg,
  sattAktiv: sattKundAktiv,
  konvertera: konverteraTestkund,
  sparaKunddata,
  skapaKontakt,
  uppdateraKontakt,
  taBortKontakt,
  provaKb,
  flyttbart: hamtaFlyttbart,
  flytta: flyttaTillMain,
  hamtaKonton,
  andraInloggningsmejl,
  skapaLosenordslank
};
