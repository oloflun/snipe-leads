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
import { sparaKundprofil } from "@/lib/actions/agentinstruktioner";
import { sattKundAktiv } from "@/lib/actions/avstangning";
import { flyttaTillMain, hamtaFlyttbart } from "@/lib/actions/flytt";
import { provaKb } from "@/lib/actions/insyn";
import { konverteraTestkund } from "@/lib/actions/konvertera";
import { skapaKontakt, sparaKunddata, taBortKontakt, uppdateraKontakt } from "@/lib/actions/kunddata";
import { hamtaTillagg, sattTillagg } from "@/lib/actions/tillagg";
import { hamtaYta, sattYta } from "@/lib/actions/yta";

export type Adminkundkalla = {
  /** AD-043 till AD-047: ett fält i taget (lib/actions/agentinstruktioner.ts). */
  sparaProfil: typeof sparaKundprofil;
  /** AD-049: läses ur databasen (`admin_workspace_addons`), inte ur backenden. */
  hamtaTillagg: typeof hamtaTillagg;
  sattTillagg: typeof sattTillagg;
  /** X-13 (steg 6.1): kundens gränssnitt, `avstangd` med CRM_FOR_KUNDER av. */
  hamtaYta: typeof hamtaYta;
  sattYta: typeof sattYta;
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
};

export const ADMINKUNDKALLA: Adminkundkalla = {
  sparaProfil: sparaKundprofil,
  hamtaTillagg,
  sattTillagg,
  hamtaYta,
  sattYta,
  sattAktiv: sattKundAktiv,
  konvertera: konverteraTestkund,
  sparaKunddata,
  skapaKontakt,
  uppdateraKontakt,
  taBortKontakt,
  provaKb,
  flyttbart: hamtaFlyttbart,
  flytta: flyttaTillMain
};
