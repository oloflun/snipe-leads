/**
 * Förhandsvisningens inbyggda svarspaket (planen för den autonoma supportagenten, uppgift 3.4):
 * `?svarspaket=exempel`, `exempel-tom` och `exempel-fel` på sidan Bolag. Byggda av
 * `snajp-support/app/granskare/svarspaket.py` ur påhittade inspelningar av sidan: fyra bolag,
 * en tom lista och ett fel i listan. Varje värde är påhittat två gånger om. Läses av
 * svar/svarspaket.ts.
 *
 * Skriv inte för hand: filen byggs av `python scripts/ka_svarspaket_exempel.py`.
 */
import type { Svarspaketsexempel } from "@/lib/crm/svarspaket";

export const SVARSPAKETSEXEMPEL: Record<Svarspaketsexempel, unknown> = {
  "exempel": {
    "version": 1,
    "adress": "/dashboard/bolag",
    "status": {
      "bred": 200,
      "telefon": 200
    },
    "svar": [
      {
        "vy": "bred",
        "metod": "GET",
        "url": "/api/snajp-support/crm/v1/companies?limit=&sort=-updated",
        "typ": "fetch",
        "status": 200,
        "innehallstyp": "application/json",
        "kropp": "{\"data\":[{\"id\":\"00000000-0000-4000-8000-000000000001\",\"name\":\"Exempel 1\",\"org_number\":\"5599000001\",\"vat_number\":\"5599000002\",\"legal_form\":\"\",\"sni_code\":\"\",\"website\":\"https://exempel1.test/\",\"domain\":\"exempel1.test\",\"email\":\"kontakt1@exempel1.test\",\"phone\":\"+46700000001\",\"employees\":2,\"revenue_sek\":3,\"relation\":\"customer\",\"customer_since\":\"2026-01-05\",\"contract_end\":null,\"owner\":\"Kim Exempel 1\",\"do_not_contact\":false,\"sole_proprietor\":false,\"private_person\":false,\"address\":{\"street\":\"Exempelgatan 1\",\"co\":null,\"postal_code\":\"123 45\",\"city\":\"Exempelstad\",\"country\":\"\"},\"registry_status\":\"active\",\"registry_checked_at\":\"2026-01-05T23:02:00+00:00\",\"source\":\"\",\"external_ids\":[{\"connection\":\"\",\"id\":\"900002\",\"last_seen_at\":\"2026-01-06T06:03:00+00:00\"}],\"created_at\":\"2026-01-06T13:04:00+00:00\",\"updated_at\":\"2026-01-06T20:05:00+00:00\",\"deleted_at\":null},{\"id\":\"00000000-0000-4000-8000-000000000003\",\"name\":\"Exempel 2\",\"org_number\":\"5599000003\",\"vat_number\":\"5599000004\",\"legal_form\":\"\",\"sni_code\":\"\",\"website\":\"https://exempel2.test/\",\"domain\":\"exempel2.test\",\"email\":\"kontakt2@exempel2.test\",\"phone\":\"+46700000002\",\"employees\":4,\"revenue_sek\":5,\"relation\":\"customer\",\"customer_since\":\"2026-01-07\",\"contract_end\":null,\"owner\":\"Kim Exempel 1\",\"do_not_contact\":false,\"sole_proprietor\":false,\"private_person\":false,\"address\":{\"street\":\"Exempelgatan 2\",\"co\":null,\"postal_code\":\"123 45\",\"city\":\"Exempelstad\",\"country\":\"\"},\"registry_status\":null,\"registry_checked_at\":null,\"source\":\"\",\"external_ids\":[{\"connection\":\"\",\"id\":\"900004\",\"last_seen_at\":\"2026-01-06T06:03:00+00:00\"}],\"created_at\":\"2026-01-07T10:07:00+00:00\",\"updated_at\":\"2026-01-07T17:08:00+00:00\",\"deleted_at\":null},{\"id\":\"00000000-0000-4000-8000-000000000005\",\"name\":\"Exempel 3\",\"org_number\":\"5599000005\",\"vat_number\":\"5599000006\",\"legal_form\":\"\",\"sni_code\":\"\",\"website\":\"https://exempel3.test/\",\"domain\":\"exempel3.test\",\"email\":\"kontakt3@exempel3.test\",\"phone\":\"+46700000003\",\"employees\":6,\"revenue_sek\":7,\"relation\":\"prospect\",\"customer_since\":null,\"contract_end\":null,\"owner\":null,\"do_not_contact\":true,\"sole_proprietor\":false,\"private_person\":false,\"address\":{\"street\":\"Exempelgatan 3\",\"co\":null,\"postal_code\":\"123 45\",\"city\":\"Exempelstad\",\"country\":\"\"},\"registry_status\":\"active\",\"registry_checked_at\":\"2026-01-05T23:02:00+00:00\",\"source\":\"\",\"external_ids\":[{\"connection\":\"\",\"id\":\"900006\",\"last_seen_at\":\"2026-01-06T06:03:00+00:00\"}],\"created_at\":\"2026-01-08T00:09:00+00:00\",\"updated_at\":\"2026-01-08T07:10:00+00:00\",\"deleted_at\":null},{\"id\":\"00000000-0000-4000-8000-000000000007\",\"name\":\"Exempel 4\",\"org_number\":\"5599000007\",\"vat_number\":\"5599000008\",\"legal_form\":\"\",\"sni_code\":\"\",\"website\":null,\"domain\":null,\"email\":null,\"phone\":\"+46700000004\",\"employees\":8,\"revenue_sek\":9,\"relation\":\"partner\",\"customer_since\":null,\"contract_end\":null,\"owner\":\"Kim Exempel 1\",\"do_not_contact\":false,\"sole_proprietor\":false,\"private_person\":false,\"address\":{\"street\":\"Exempelgatan 4\",\"co\":null,\"postal_code\":\"123 45\",\"city\":\"Exempelstad\",\"country\":\"\"},\"registry_status\":null,\"registry_checked_at\":null,\"source\":\"\",\"external_ids\":[{\"connection\":\"\",\"id\":\"900008\",\"last_seen_at\":\"2026-01-06T06:03:00+00:00\"}],\"created_at\":\"2026-01-08T14:11:00+00:00\",\"updated_at\":\"2026-01-08T21:12:00+00:00\",\"deleted_at\":null}],\"next_cursor\":null}"
      },
      {
        "vy": "bred",
        "metod": "GET",
        "url": "/api/snajp-support/crm/oversikt",
        "typ": "fetch",
        "status": 200,
        "innehallstyp": "application/json",
        "kropp": "{\"bolag\":{\"alla\":4,\"kund\":2,\"prospekt\":1,\"partner\":1},\"personer\":3,\"anslutningar\":2,\"korningar\":[],\"senast_hos_kunderna\":[]}"
      },
      {
        "vy": "telefon",
        "metod": "GET",
        "url": "/api/snajp-support/crm/v1/companies?limit=&sort=-updated",
        "typ": "fetch",
        "status": 200,
        "innehallstyp": "application/json",
        "kropp": "{\"data\":[{\"id\":\"00000000-0000-4000-8000-000000000001\",\"name\":\"Exempel 1\",\"org_number\":\"5599000001\",\"vat_number\":\"5599000002\",\"legal_form\":\"\",\"sni_code\":\"\",\"website\":\"https://exempel1.test/\",\"domain\":\"exempel1.test\",\"email\":\"kontakt1@exempel1.test\",\"phone\":\"+46700000001\",\"employees\":2,\"revenue_sek\":3,\"relation\":\"customer\",\"customer_since\":\"2026-01-05\",\"contract_end\":null,\"owner\":\"Kim Exempel 1\",\"do_not_contact\":false,\"sole_proprietor\":false,\"private_person\":false,\"address\":{\"street\":\"Exempelgatan 1\",\"co\":null,\"postal_code\":\"123 45\",\"city\":\"Exempelstad\",\"country\":\"\"},\"registry_status\":\"active\",\"registry_checked_at\":\"2026-01-05T23:02:00+00:00\",\"source\":\"\",\"external_ids\":[{\"connection\":\"\",\"id\":\"900002\",\"last_seen_at\":\"2026-01-06T06:03:00+00:00\"}],\"created_at\":\"2026-01-06T13:04:00+00:00\",\"updated_at\":\"2026-01-06T20:05:00+00:00\",\"deleted_at\":null},{\"id\":\"00000000-0000-4000-8000-000000000003\",\"name\":\"Exempel 2\",\"org_number\":\"5599000003\",\"vat_number\":\"5599000004\",\"legal_form\":\"\",\"sni_code\":\"\",\"website\":\"https://exempel2.test/\",\"domain\":\"exempel2.test\",\"email\":\"kontakt2@exempel2.test\",\"phone\":\"+46700000002\",\"employees\":4,\"revenue_sek\":5,\"relation\":\"customer\",\"customer_since\":\"2026-01-07\",\"contract_end\":null,\"owner\":\"Kim Exempel 1\",\"do_not_contact\":false,\"sole_proprietor\":false,\"private_person\":false,\"address\":{\"street\":\"Exempelgatan 2\",\"co\":null,\"postal_code\":\"123 45\",\"city\":\"Exempelstad\",\"country\":\"\"},\"registry_status\":null,\"registry_checked_at\":null,\"source\":\"\",\"external_ids\":[{\"connection\":\"\",\"id\":\"900004\",\"last_seen_at\":\"2026-01-06T06:03:00+00:00\"}],\"created_at\":\"2026-01-07T10:07:00+00:00\",\"updated_at\":\"2026-01-07T17:08:00+00:00\",\"deleted_at\":null},{\"id\":\"00000000-0000-4000-8000-000000000005\",\"name\":\"Exempel 3\",\"org_number\":\"5599000005\",\"vat_number\":\"5599000006\",\"legal_form\":\"\",\"sni_code\":\"\",\"website\":\"https://exempel3.test/\",\"domain\":\"exempel3.test\",\"email\":\"kontakt3@exempel3.test\",\"phone\":\"+46700000003\",\"employees\":6,\"revenue_sek\":7,\"relation\":\"prospect\",\"customer_since\":null,\"contract_end\":null,\"owner\":null,\"do_not_contact\":true,\"sole_proprietor\":false,\"private_person\":false,\"address\":{\"street\":\"Exempelgatan 3\",\"co\":null,\"postal_code\":\"123 45\",\"city\":\"Exempelstad\",\"country\":\"\"},\"registry_status\":\"active\",\"registry_checked_at\":\"2026-01-05T23:02:00+00:00\",\"source\":\"\",\"external_ids\":[{\"connection\":\"\",\"id\":\"900006\",\"last_seen_at\":\"2026-01-06T06:03:00+00:00\"}],\"created_at\":\"2026-01-08T00:09:00+00:00\",\"updated_at\":\"2026-01-08T07:10:00+00:00\",\"deleted_at\":null},{\"id\":\"00000000-0000-4000-8000-000000000007\",\"name\":\"Exempel 4\",\"org_number\":\"5599000007\",\"vat_number\":\"5599000008\",\"legal_form\":\"\",\"sni_code\":\"\",\"website\":null,\"domain\":null,\"email\":null,\"phone\":\"+46700000004\",\"employees\":8,\"revenue_sek\":9,\"relation\":\"partner\",\"customer_since\":null,\"contract_end\":null,\"owner\":\"Kim Exempel 1\",\"do_not_contact\":false,\"sole_proprietor\":false,\"private_person\":false,\"address\":{\"street\":\"Exempelgatan 4\",\"co\":null,\"postal_code\":\"123 45\",\"city\":\"Exempelstad\",\"country\":\"\"},\"registry_status\":null,\"registry_checked_at\":null,\"source\":\"\",\"external_ids\":[{\"connection\":\"\",\"id\":\"900008\",\"last_seen_at\":\"2026-01-06T06:03:00+00:00\"}],\"created_at\":\"2026-01-08T14:11:00+00:00\",\"updated_at\":\"2026-01-08T21:12:00+00:00\",\"deleted_at\":null}],\"next_cursor\":null}"
      },
      {
        "vy": "telefon",
        "metod": "GET",
        "url": "/api/snajp-support/crm/oversikt",
        "typ": "fetch",
        "status": 200,
        "innehallstyp": "application/json",
        "kropp": "{\"bolag\":{\"alla\":4,\"kund\":2,\"prospekt\":1,\"partner\":1},\"personer\":3,\"anslutningar\":2,\"korningar\":[],\"senast_hos_kunderna\":[]}"
      }
    ]
  },
  "exempel-tom": {
    "version": 1,
    "adress": "/dashboard/bolag",
    "status": {
      "bred": 200,
      "telefon": 200
    },
    "svar": [
      {
        "vy": "bred",
        "metod": "GET",
        "url": "/api/snajp-support/crm/v1/companies?limit=&sort=-updated",
        "typ": "fetch",
        "status": 200,
        "innehallstyp": "application/json",
        "kropp": "{\"data\":[],\"next_cursor\":null}"
      },
      {
        "vy": "bred",
        "metod": "GET",
        "url": "/api/snajp-support/crm/oversikt",
        "typ": "fetch",
        "status": 200,
        "innehallstyp": "application/json",
        "kropp": "{\"bolag\":{\"alla\":0},\"personer\":0,\"anslutningar\":0,\"korningar\":[],\"senast_hos_kunderna\":[]}"
      },
      {
        "vy": "telefon",
        "metod": "GET",
        "url": "/api/snajp-support/crm/v1/companies?limit=&sort=-updated",
        "typ": "fetch",
        "status": 200,
        "innehallstyp": "application/json",
        "kropp": "{\"data\":[],\"next_cursor\":null}"
      },
      {
        "vy": "telefon",
        "metod": "GET",
        "url": "/api/snajp-support/crm/oversikt",
        "typ": "fetch",
        "status": 200,
        "innehallstyp": "application/json",
        "kropp": "{\"bolag\":{\"alla\":0},\"personer\":0,\"anslutningar\":0,\"korningar\":[],\"senast_hos_kunderna\":[]}"
      }
    ]
  },
  "exempel-fel": {
    "version": 1,
    "adress": "/dashboard/bolag",
    "status": {
      "bred": 200,
      "telefon": 200
    },
    "svar": [
      {
        "vy": "bred",
        "metod": "GET",
        "url": "/api/snajp-support/crm/v1/companies?limit=&sort=-updated",
        "typ": "fetch",
        "status": 500,
        "innehallstyp": "application/json",
        "kropp": "{\"detail\":\"Påhittad text 1.\"}"
      },
      {
        "vy": "bred",
        "metod": "GET",
        "url": "/api/snajp-support/crm/oversikt",
        "typ": "fetch",
        "status": 200,
        "innehallstyp": "application/json",
        "kropp": "{\"bolag\":{\"alla\":0},\"personer\":0,\"anslutningar\":0,\"korningar\":[],\"senast_hos_kunderna\":[]}"
      },
      {
        "vy": "telefon",
        "metod": "GET",
        "url": "/api/snajp-support/crm/v1/companies?limit=&sort=-updated",
        "typ": "fetch",
        "status": 500,
        "innehallstyp": "application/json",
        "kropp": "{\"detail\":\"Påhittad text 1.\"}"
      },
      {
        "vy": "telefon",
        "metod": "GET",
        "url": "/api/snajp-support/crm/oversikt",
        "typ": "fetch",
        "status": 200,
        "innehallstyp": "application/json",
        "kropp": "{\"bolag\":{\"alla\":0},\"personer\":0,\"anslutningar\":0,\"korningar\":[],\"senast_hos_kunderna\":[]}"
      }
    ]
  }
};
