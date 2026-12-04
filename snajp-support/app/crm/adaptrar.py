"""Källsystemens format in till den kanoniska modellen.

Varje anslutning pekar ut ett system (HubSpot, Pipedrive, Lime, Upsales,
Salesforce, Twenty med flera, eller `generisk`) och får dess standardmappning.
Kunden kan lägga en egen mappning ovanpå, fält för fält: det som står i
anslutningens `mappning` går före standarden, resten ärvs.

## Mappningens form

    {"bolag":  {<målfält>: <källa>, ...},
     "person": {<målfält>: <källa>, ...}}

En källa är en av:

- en sökväg: `"properties.name"`
- en lista av sökvägar, där den första som har ett värde gäller
- ett objekt: `{"fran": <sökväg eller lista>, "uppslag": {...}, "standard": ...,
  "fast": ..., "sammanfoga": [<sökvägar>], "skilje": " ", "faktor": 1000}`.
  `faktor` räknar om ett tal: en omsättning i tusental kronor får `1000`.

Sökvägen går med punkt genom objekt och listor: `addresses.0.city`. En lista
kan filtreras på ett fält: `addresses[type=Visit].city`,
`emails[primary=true].value`. Nycklar jämförs utan hänsyn till skiftläge när
den exakta nyckeln saknas, så att en CSV-rubrik `Organisationsnummer` träffar.
Träffar inte det heller jämförs namnen utan skiljetecken och utan å, ä och ö:
`companyName`, `Company Name`, `COMPANY_NAME` och `company_name` är samma fält,
liksom `Antal anställda` och `ANTAL_ANSTALLDA` (2026-11-30, handoffen § 5).

Det som inte lästes av någon regel räknas upp i svaret (`Mappad.oanvanda`,
API:ts `unmapped_fields`), så att en kolumn aldrig faller bort utan besked.

Hur värdet tolkas avgörs av MÅLFÄLTET, inte av mappningen: `orgnr` går alltid
genom `falt.orgnr`, `telefon` alltid genom `falt.telefon`. Kunden kan alltså
peka om ett fält men inte stänga av kontrollen.

`extra` är kundens egna fält: `{"extra": {"bransch": "properties.industry"}}`.
Bara det som räknas upp följer med (dataminimering, beslut 2026-11-23).

Standardmappningarna är skrivna efter leverantörernas dokumentation och är
avsedda att justeras: organisationsnumret är ett eget fält i de flesta
utländska system, och heter olika hos varje kund.
"""

from __future__ import annotations

import csv
import functools
import io
import logging
import re
from dataclasses import dataclass, field
from typing import Any

from . import falt

_logg = logging.getLogger("snajp-support")

SYSTEM = (
    "generisk", "hubspot", "pipedrive", "lime", "lime_go", "upsales", "salesforce",
    "twenty", "superoffice", "dynamics", "fortnox", "visma",
)
OBJEKT = ("bolag", "person")
#: `ej_aktuell` (migration 165) är ett bolag som sagt nej eller inte passar.
#: Det är inte fritt för Iris, till skillnad från `tidigare_kund`.
RELATIONER = ("kund", "tidigare_kund", "prospekt", "partner", "leverantor", "ovrigt", "ej_aktuell")
RATTSLIGA_GRUNDER = ("avtal", "berattigat_intresse", "samtycke")
#: Varifrån uppgiften om en person först kom (GDPR art. 14.2 f, migration 165),
#: med API:ts namn. `kunden` är att kunden själv lämnat uppgiften.
KALLTYPER = {"bolagets_webbplats": "company_website", "register": "registry", "kunden": "customer_provided",
             "synk": "sync", "manuell": "manual", "annan": "other",
             # Migration 175: personen svarade på ett mejl från Iris (app/leads/svarsadress.py).
             "svar_pa_mejl": "email_reply"}

#: Styrfält som inte lagras på posten.
_STYRFALT = ("externt_id", "uppdaterad", "raderad", "hoppa_over")

BOLAGSFALT = (
    "namn", "orgnr", "momsnr", "bolagsform", "sni", "webbplats", "epost", "telefon",
    "gatuadress", "co", "postnr", "postort", "land", "anstallda", "omsattning",
    "relation", "kund_sedan", "avtalsslut", "ansvarig", "kontakta_inte", "privatperson",
)
PERSONFALT = (
    "fornamn", "efternamn", "namn", "titel", "epost", "telefon", "mobil",
    "bolag_externt_id", "bolag_orgnr", "rattslig_grund", "kontakta_inte",
    "kalla_typ", "kalla_namn", "insamlad_at",
)
MALFALT = {"bolag": BOLAGSFALT, "person": PERSONFALT}

# -- Standardmappningar ------------------------------------------------------

_RELATION_ALLMAN = {
    "kund": "kund", "customer": "kund", "client": "kund", "aktiv": "kund", "active": "kund",
    "tidigare_kund": "tidigare_kund", "tidigare kund": "tidigare_kund",
    "former_customer": "tidigare_kund", "former customer": "tidigare_kund",
    "lost customer": "tidigare_kund", "churned": "tidigare_kund", "avslutad": "tidigare_kund",
    "prospekt": "prospekt", "prospect": "prospekt", "lead": "prospekt",
    "partner": "partner", "leverantor": "leverantor", "leverantör": "leverantor",
    "supplier": "leverantor", "vendor": "leverantor",
    "ovrigt": "ovrigt", "övrigt": "ovrigt", "other": "ovrigt",
    "ej_aktuell": "ej_aktuell", "ej aktuell": "ej_aktuell", "inte aktuell": "ej_aktuell",
    "not_relevant": "ej_aktuell", "not relevant": "ej_aktuell",
    # Fler skrivsätt ur kunders listor (2026-11-30).
    "aktiv kund": "kund", "befintlig kund": "kund", "existing customer": "kund", "kunder": "kund",
    "f.d. kund": "tidigare_kund", "fd kund": "tidigare_kund", "ex-kund": "tidigare_kund",
    "inaktiv": "tidigare_kund", "inactive": "tidigare_kund", "uppsagd": "tidigare_kund",
    "potentiell kund": "prospekt", "prospects": "prospekt", "leads": "prospekt",
    "samarbetspartner": "partner", "leverantörer": "leverantor",
}
#: Ett aktiv-fält till "raderad". Ord ur exporter och mellanlager räknas också:
#: förut lästes "Nej" inte alls, och en inaktiv kund synkades som aktiv.
_INTE_AKTIV = {"false": True, "0": True, "true": False, "1": False,
               "nej": True, "no": True, "falskt": True, "ja": False, "yes": False, "sant": False}

STANDARD: dict[str, dict[str, dict[str, Any]]] = {
    "generisk": {
        "bolag": {
            "externt_id": ["external_id", "externt_id", "id", "kundnummer", "customer_number", "kundnr", "kund_id",
                           "customer_id", "customer_no", "account_id", "account_number"],
            "uppdaterad": ["updated_at", "uppdaterad", "modified", "andrad"],
            # En kolumn som säger att kunden INTE är aktiv ("Aktiv: Nej", Excels FALSKT) gör posten
            # raderad, som hos Fortnox och Visma. Förut skapades inaktiva kunder ur en egen export.
            "raderad": ["deleted", "raderad", "archived",
                        {"fran": "active", "uppslag": _INTE_AKTIV}, {"fran": "aktiv", "uppslag": _INTE_AKTIV},
                        {"fran": "is_active", "uppslag": _INTE_AKTIV}],
            "namn": ["name", "namn", "company_name", "company", "foretag", "företag",
                     "foretagsnamn", "företagsnamn", "bolagsnamn", "kundnamn", "kund",
                     "firma", "firmanamn", "bolag", "account_name", "organisation", "organization"],
            "orgnr": ["org_number", "orgnr", "org_nr", "organisationsnummer",
                      "organization_number", "organisation_number", "registration_number",
                      "organisationsnr", "org_no", "organisation_no", "organization_no",
                      "company_registration_number", "registration_no", "reg_no"],
            "momsnr": ["vat_number", "momsnr", "momsregistreringsnummer", "vat", "momsregnr", "momsnummer",
                       "vat_no", "vat_nummer", "vat_id"],
            "bolagsform": ["legal_form", "bolagsform", "juridisk_form", "foretagsform", "company_type"],
            "sni": ["sni_code", "sni", "sni_kod", "branschkod"],
            "webbplats": ["website", "webbplats", "hemsida", "url", "domain", "doman", "domän", "webbadress",
                          "webb", "web", "www", "homepage", "webbsida", "website_url"],
            "epost": ["email", "epost", "e_post", "e_mail", "mejl", "epostadress", "mejladress", "mailadress",
                      "mail", "email_address"],
            "telefon": ["phone", "telefon", "telefonnummer", "tel", "telefonnr", "phone_number", "telephone",
                        "tfn", "vaxel", "vaxelnummer"],
            "gatuadress": ["address.street", "street", "gatuadress", "adress", "address", "besoksadress",
                           "street_address", "address1", "address_line_1", "adress1", "gata",
                           "utdelningsadress", "visiting_address"],
            "co": ["address.co", "co", "c_o"],
            "postnr": ["address.postal_code", "postal_code", "postnr", "postnummer", "zip", "zipcode",
                       "postcode", "postal"],
            "postort": ["address.city", "city", "postort", "ort", "stad", "town", "locality"],
            "land": ["address.country", "country", "land", "landskod", "country_code"],
            "anstallda": ["employees", "anstallda", "anställda", "antal_anstallda", "antal_anställda",
                          "number_of_employees", "employee_count", "num_employees", "antal_anst"],
            "omsattning": ["revenue_sek", "revenue", "omsattning", "omsättning", "omsattning_kr",
                           "omsattning_sek", "turnover", "annual_revenue", "arsomsattning", "nettoomsattning",
                           # Svenska bokslut och register skriver tusental kronor.
                           {"fran": ["omsattning_tkr", "oms_tkr", "nettoomsattning_tkr", "revenue_ksek",
                                     "revenue_tsek", "omsattning_ksek"], "faktor": 1000}],
            "relation": {"fran": ["relation", "type", "typ", "status", "kundstatus", "kundtyp", "customer_type"],
                         "uppslag": _RELATION_ALLMAN},
            "kund_sedan": ["customer_since", "kund_sedan", "kund_fran", "startdatum", "start_date", "avtalsstart"],
            "avtalsslut": ["contract_end", "avtalsslut", "avtal_slutar", "bindningstid_slut", "avtal_tom",
                           "avtal_slut", "contract_end_date", "slutdatum", "end_date", "avtalet_loper_ut"],
            "ansvarig": ["owner", "ansvarig", "saljare", "säljare", "kundansvarig", "ansvarig_saljare",
                         "account_manager", "account_owner", "sales_rep", "saljansvarig"],
            "kontakta_inte": ["do_not_contact", "kontakta_inte"],
            "privatperson": ["is_private_person", "private_person", "privatperson"],
            "extra": {"*": "custom"},
        },
        "person": {
            "externt_id": ["external_id", "externt_id", "id", "kontakt_id", "contact_id", "person_id"],
            "uppdaterad": ["updated_at", "uppdaterad", "modified"],
            # En kolumn som säger att kunden INTE är aktiv ("Aktiv: Nej", Excels FALSKT) gör posten
            # raderad, som hos Fortnox och Visma. Förut skapades inaktiva kunder ur en egen export.
            "raderad": ["deleted", "raderad", "archived",
                        {"fran": "active", "uppslag": _INTE_AKTIV}, {"fran": "aktiv", "uppslag": _INTE_AKTIV},
                        {"fran": "is_active", "uppslag": _INTE_AKTIV}],
            "fornamn": ["first_name", "fornamn", "förnamn", "given_name", "tilltalsnamn"],
            "efternamn": ["last_name", "efternamn", "surname", "family_name"],
            "namn": ["name", "namn", "full_name", "kontaktperson", "kontakt", "kontaktnamn", "contact",
                     "contact_name", "contact_person"],
            "titel": ["title", "titel", "job_title", "befattning", "roll", "position", "yrkestitel", "jobbtitel"],
            "epost": ["email", "epost", "e_post", "e_mail", "mejl", "epostadress", "mejladress", "mailadress",
                      "mail", "email_address"],
            "telefon": ["phone", "telefon", "direktnummer", "telefonnr", "telefonnummer", "phone_number",
                        "direkttelefon", "direct_phone", "tfn", "tel"],
            "mobil": ["mobile", "mobil", "mobiltelefon", "mobilnummer", "mobile_phone", "mobilnr", "cell",
                      "cell_phone", "mobiltelefonnummer"],
            "bolag_externt_id": ["company_external_id", "company_id", "bolag_externt_id", "kundnummer", "kundnr",
                                 "kund_id", "customer_number", "customer_id", "account_id",
                                 "organization_id", "organisation_id"],
            "bolag_orgnr": ["company_org_number", "org_number", "orgnr", "organisationsnummer", "organisationsnr",
                            "organization_number", "company_orgnr", "bolagets_orgnr"],
            "rattslig_grund": ["legal_basis", "rattslig_grund"],
            "kontakta_inte": ["do_not_contact", "kontakta_inte"],
            "extra": {"*": "custom"},
        },
    },
    "hubspot": {
        "bolag": {
            "externt_id": "id",
            "uppdaterad": ["updatedAt", "properties.hs_lastmodifieddate"],
            "raderad": "archived",
            "namn": "properties.name",
            "orgnr": ["properties.orgnr", "properties.organisationsnummer", "properties.org_number",
                      "properties.organization_number", "properties.org_nr"],
            "momsnr": ["properties.vat_number", "properties.momsnr"],
            "webbplats": ["properties.website", "properties.domain"],
            "telefon": "properties.phone",
            "gatuadress": "properties.address",
            "co": "properties.address2",
            "postnr": "properties.zip",
            "postort": "properties.city",
            "land": "properties.country",
            "anstallda": "properties.numberofemployees",
            "omsattning": "properties.annualrevenue",
            "relation": {"fran": "properties.lifecyclestage", "uppslag": {
                "customer": "kund", "evangelist": "kund", "subscriber": "prospekt", "lead": "prospekt",
                "marketingqualifiedlead": "prospekt", "salesqualifiedlead": "prospekt",
                "opportunity": "prospekt", "other": "ovrigt"}},
            "ansvarig": "properties.hubspot_owner_id",
        },
        "person": {
            "externt_id": "id",
            "uppdaterad": ["updatedAt", "properties.lastmodifieddate"],
            "raderad": "archived",
            "fornamn": "properties.firstname",
            "efternamn": "properties.lastname",
            "titel": "properties.jobtitle",
            "epost": "properties.email",
            "telefon": "properties.phone",
            "mobil": "properties.mobilephone",
            # v3 med `associations=companies` bär bolaget där; egenskapen kommer bara när den begärs.
            "bolag_externt_id": ["properties.associatedcompanyid",
                                 "associations.companies.results[type=contact_to_company].id",
                                 "associations.companies.results.0.id"],
            "kontakta_inte": "properties.hs_email_optout",
        },
    },
    "pipedrive": {
        "bolag": {
            "externt_id": "id",
            "uppdaterad": "update_time",
            "raderad": ["is_deleted", {"fran": "active_flag", "uppslag": _INTE_AKTIV}],
            "namn": "name",
            "webbplats": "website",
            # v2 har gatan och numret var för sig, v1 har dem som egna fält eller en rad.
            "gatuadress": [{"sammanfoga": ["address.route", "address.street_number"], "skilje": " "},
                           {"sammanfoga": ["address_route", "address_street_number"], "skilje": " "},
                           "address.value", "address"],
            "postnr": ["address.postal_code", "address_postal_code"],
            "postort": ["address.locality", "address_locality"],
            "land": ["address.country", "address_country"],
            "ansvarig": ["owner_id.name", "owner_name", "owner_id"],
            "anstallda": "employee_count",
            "omsattning": "annual_revenue",
        },
        "person": {
            "externt_id": "id",
            "uppdaterad": "update_time",
            "raderad": ["is_deleted", {"fran": "active_flag", "uppslag": _INTE_AKTIV}],
            "fornamn": "first_name",
            "efternamn": "last_name",
            "namn": "name",
            "titel": "job_title",
            "epost": ["emails[primary=true].value", "email[primary=true].value",
                      "emails.0.value", "email.0.value", "primary_email"],
            "telefon": ["phones[primary=true].value", "phone[primary=true].value",
                        "phones.0.value", "phone.0.value"],
            "bolag_externt_id": ["org_id.value", "org_id"],
        },
    },
    "lime": {
        "bolag": {
            "externt_id": ["_id", "id"],
            "uppdaterad": "_timestamp",
            "namn": "name",
            "orgnr": ["registrationno", "corporateidentitynumber", "orgnr"],
            "momsnr": "vatno",
            "telefon": "phone",
            "webbplats": ["www", "website"],
            "epost": "email",
            "gatuadress": ["visitingaddress1", "postaladdress1"],
            "postnr": ["visitingzipcode", "postalzipcode"],
            "postort": ["visitingcity", "postalcity"],
            "land": "country",
            "relation": {"fran": ["buyingstatus.key", "buyingstatus"], "uppslag": {
                "active": "kund", "customer": "kund", "excustomer": "tidigare_kund",
                "prospect": "prospekt", "notinterested": "ej_aktuell", "declined": "ej_aktuell",
                "none": "ovrigt"}},
            "ansvarig": ["coworker.name", "coworker"],
        },
        "person": {
            "externt_id": ["_id", "id"],
            "uppdaterad": "_timestamp",
            "fornamn": "firstname",
            "efternamn": "lastname",
            "namn": "name",
            "titel": "position",
            "epost": "email",
            "telefon": "phone",
            "mobil": "mobilephone",
            "bolag_externt_id": ["company._id", "company.id", "company"],
        },
    },
    "lime_go": {
        "bolag": {
            "externt_id": "id",
            "namn": "name",
            "orgnr": "registrationNumber",
            "telefon": "phone",
            "epost": "email",
            "webbplats": "webSite",
            "gatuadress": ["visitingAddress.street", "postalAddress.street"],
            "postnr": ["visitingAddress.zipCode", "postalAddress.zipCode"],
            "postort": ["visitingAddress.city", "postalAddress.city"],
            "land": ["visitingAddress.countryCode", "postalAddress.countryCode"],
            # Vid läsning är relationen ett tal vars betydelse Lime inte dokumenterar;
            # namnen är de API:t tar emot vid skrivning. Kunden pekar om vid behov.
            "relation": {"fran": "relation", "uppslag": {
                "isacustomer": "kund", "wasacustomer": "tidigare_kund", "workingonit": "prospekt",
                "beenintouch": "prospekt", "norelation": "ovrigt"}},
            "ansvarig": "responsibleCoworker",
            "extra": {"kundnummer_i_affarssystemet": "erpCustomerNumber"},
        },
        "person": {},
    },
    "upsales": {
        "bolag": {
            "externt_id": "id",
            "uppdaterad": "modDate",
            "raderad": {"fran": "active", "uppslag": _INTE_AKTIV},
            "namn": "name",
            "orgnr": "orgNo",
            "telefon": "phone",
            "webbplats": "webpage",
            "sni": "sniCode",
            "gatuadress": ["addresses[type=Visit].address", "addresses[type=Mail].address",
                           "addresses.0.address"],
            "postnr": ["addresses[type=Visit].zipcode", "addresses[type=Mail].zipcode",
                       "addresses.0.zipcode"],
            "postort": ["addresses[type=Visit].city", "addresses[type=Mail].city", "addresses.0.city"],
            "land": ["addresses[type=Visit].country", "addresses[type=Mail].country",
                     "addresses.0.country"],
            "anstallda": "noEmployees",
            "omsattning": "turnover",
            "relation": {"fran": "journeyStep", "uppslag": {
                "customer": "kund", "lost_customer": "tidigare_kund", "lead": "prospekt",
                "mql": "prospekt", "assigned": "prospekt", "sql": "prospekt",
                "pipeline": "prospekt", "lost_opportunity": "prospekt", "disqualified": "ej_aktuell"}},
            "ansvarig": ["users.0.name", "users.0.id"],
        },
        "person": {
            "externt_id": "id",
            "uppdaterad": "modDate",
            "raderad": {"fran": "active", "uppslag": _INTE_AKTIV},
            "fornamn": "firstName",
            "efternamn": "lastName",
            "namn": "name",
            "titel": "title",
            "epost": "email",
            "telefon": "phone",
            "mobil": "cellPhone",
            "bolag_externt_id": ["client.id", "client"],
        },
    },
    "salesforce": {
        "bolag": {
            "externt_id": "Id",
            "uppdaterad": ["LastModifiedDate", "SystemModstamp"],
            "raderad": "IsDeleted",
            "namn": "Name",
            "orgnr": ["Organization_Number__c", "Organisationsnummer__c", "OrgNumber__c", "Org_nr__c"],
            "momsnr": ["VAT_Number__c", "VATNumber__c"],
            "webbplats": "Website",
            "telefon": "Phone",
            "gatuadress": ["BillingStreet", "BillingAddress.street", "ShippingStreet"],
            "postnr": ["BillingPostalCode", "BillingAddress.postalCode", "ShippingPostalCode"],
            "postort": ["BillingCity", "BillingAddress.city", "ShippingCity"],
            "land": ["BillingCountryCode", "BillingCountry", "BillingAddress.country"],
            "anstallda": "NumberOfEmployees",
            "omsattning": "AnnualRevenue",
            "relation": {"fran": "Type", "uppslag": {
                "customer": "kund", "customer - direct": "kund", "customer - channel": "kund",
                "prospect": "prospekt", "partner": "partner",
                "channel partner / reseller": "partner", "installation partner": "partner",
                "technology partner": "partner", "former customer": "tidigare_kund",
                "other": "ovrigt"}},
            "ansvarig": ["Owner.Name", "OwnerId"],
        },
        "person": {
            "externt_id": "Id",
            "uppdaterad": ["LastModifiedDate", "SystemModstamp"],
            "raderad": "IsDeleted",
            "fornamn": "FirstName",
            "efternamn": "LastName",
            "titel": "Title",
            "epost": "Email",
            "telefon": "Phone",
            "mobil": "MobilePhone",
            "bolag_externt_id": "AccountId",
            "kontakta_inte": "HasOptedOutOfEmail",
        },
    },
    "twenty": {
        "bolag": {
            "externt_id": "id",
            "uppdaterad": "updatedAt",
            "raderad": "deletedAt",
            "namn": "name",
            "orgnr": ["orgnr", "organisationsnummer", "orgNumber"],
            "webbplats": ["domainName.primaryLinkUrl", "domainName"],
            "gatuadress": "address.addressStreet1",
            "co": "address.addressStreet2",
            "postnr": "address.addressPostcode",
            "postort": "address.addressCity",
            "land": "address.addressCountry",
            "anstallda": "employees",
            "ansvarig": ["accountOwner.name.firstName", "accountOwnerId"],
        },
        "person": {
            "externt_id": "id",
            "uppdaterad": "updatedAt",
            "raderad": "deletedAt",
            "fornamn": "name.firstName",
            "efternamn": "name.lastName",
            "titel": "jobTitle",
            "epost": "emails.primaryEmail",
            "telefon": {"sammanfoga": ["phones.primaryPhoneCallingCode", "phones.primaryPhoneNumber"]},
            "bolag_externt_id": ["companyId", "company.id"],
        },
    },
    "superoffice": {
        "bolag": {
            "externt_id": "ContactId",
            "uppdaterad": "UpdatedDate",
            "namn": "Name",
            "orgnr": "OrgNr",
            "webbplats": "Urls.0.Value",
            "telefon": "Phones.0.Value",
            "epost": "Emails.0.Value",
            "gatuadress": ["Address.Street.Address1", "Address.Postal.Address1"],
            "postnr": ["Address.Street.Zipcode", "Address.Postal.Zipcode"],
            "postort": ["Address.Street.City", "Address.Postal.City"],
            "land": "Country.TwoLetterISOCountry",
            "raderad": "Deleted",
            "relation": {"fran": "Category.Value", "uppslag": {
                "customer": "kund", "kund": "kund", "a-customer": "kund", "b-customer": "kund",
                "lost customer": "tidigare_kund", "prospect": "prospekt", "potential customer": "prospekt",
                "partner": "partner", "supplier": "leverantor", "leverantör": "leverantor"}},
            "ansvarig": "Associate.FullName",
        },
        "person": {
            "externt_id": "PersonId",
            "uppdaterad": "UpdatedDate",
            "fornamn": "Firstname",
            "efternamn": "Lastname",
            "titel": "Title",
            "epost": "Emails.0.Value",
            "telefon": "OfficePhones.0.Value",
            "mobil": "MobilePhones.0.Value",
            "bolag_externt_id": "Contact.ContactId",
            "kontakta_inte": "NoMailing",
        },
    },
    "dynamics": {
        "bolag": {
            "externt_id": "accountid",
            "uppdaterad": "modifiedon",
            "raderad": {"fran": "statecode", "uppslag": {"1": True, "0": False}},
            "namn": "name",
            "webbplats": "websiteurl",
            "telefon": "telephone1",
            "epost": "emailaddress1",
            "gatuadress": "address1_line1",
            "co": "address1_line2",
            "postnr": "address1_postalcode",
            "postort": "address1_city",
            "land": "address1_country",
            "anstallda": "numberofemployees",
            "omsattning": "revenue",
            "relation": {"fran": "customertypecode", "uppslag": {
                "3": "kund", "8": "prospekt", "5": "partner", "9": "partner",
                "10": "leverantor", "11": "leverantor", "12": "ovrigt"}},
            "ansvarig": "_ownerid_value",
        },
        "person": {
            "externt_id": "contactid",
            "uppdaterad": "modifiedon",
            "raderad": {"fran": "statecode", "uppslag": {"1": True, "0": False}},
            "fornamn": "firstname",
            "efternamn": "lastname",
            "titel": "jobtitle",
            "epost": "emailaddress1",
            "telefon": "telephone1",
            "mobil": "mobilephone",
            "bolag_externt_id": "_parentcustomerid_value",
            "kontakta_inte": "donotemail",
        },
    },
    "fortnox": {
        "bolag": {
            "externt_id": "CustomerNumber",
            "raderad": {"fran": "Active", "uppslag": _INTE_AKTIV},
            # Privatkunder hoppas över om anslutningen inte slår på dem (synk.py).
            "privatperson": {"fran": "Type", "uppslag": {"private": True, "company": False}},
            "namn": "Name",
            "orgnr": "OrganisationNumber",
            "momsnr": "VATNumber",
            "epost": "Email",
            # Listan (GET /3/customers) har `Phone`, den enskilda kunden Phone1 och Phone2.
            "telefon": ["Phone1", "Phone", "Phone2"],
            "webbplats": "WWW",
            "gatuadress": "Address1",
            "co": "Address2",
            "postnr": "ZipCode",
            "postort": "City",
            "land": "CountryCode",
            "ansvarig": "OurReference",
            "relation": {"fast": "kund"},
        },
        "person": {},
    },
    "visma": {
        "bolag": {
            "externt_id": ["Id", "CustomerNumber"],
            "uppdaterad": "ChangedUtc",
            "raderad": {"fran": "IsActive", "uppslag": _INTE_AKTIV},
            "privatperson": "IsPrivatePerson",
            "namn": "Name",
            "orgnr": "CorporateIdentityNumber",
            "momsnr": "VatNumber",
            "epost": "EmailAddress",
            "telefon": ["Telephone", "MobilePhone"],
            "webbplats": "WwwAddress",
            "gatuadress": "InvoiceAddress1",
            "co": "InvoiceAddress2",
            "postnr": "InvoicePostalCode",
            "postort": "InvoiceCity",
            "land": "InvoiceCountryCode",
            "relation": {"fast": "kund"},
        },
        "person": {},
    },
}


class MappningsFel(ValueError):
    """Kundens mappning går inte att använda. Texten säger var."""


def validera_mappning(mappning: Any) -> dict[str, dict[str, Any]]:
    """En mappning ur API:t, kontrollerad till formen. Höjer `MappningsFel`."""
    if mappning in (None, {}):
        return {}
    if not isinstance(mappning, dict):
        raise MappningsFel("mappning ska vara ett objekt med nycklarna bolag och person.")
    ut: dict[str, dict[str, Any]] = {}
    for objekt, falten in mappning.items():
        if objekt not in OBJEKT:
            raise MappningsFel(f"okänt objekt {objekt!r}; välj bolag eller person.")
        if not isinstance(falten, dict):
            raise MappningsFel(f"{objekt} ska vara ett objekt med målfält som nycklar.")
        tillatna = set(MALFALT[objekt]) | set(_STYRFALT) | {"extra"}
        for mal, kalla in falten.items():
            if mal not in tillatna:
                raise MappningsFel(f"{objekt}.{mal} är inget fält. Fälten är: {', '.join(sorted(tillatna))}.")
            if mal == "extra":
                if not isinstance(kalla, dict) or not all(
                    isinstance(k, str) and isinstance(v, str) for k, v in kalla.items()
                ):
                    raise MappningsFel(f"{objekt}.extra ska vara ett objekt: eget fältnamn till sökväg.")
                if len(kalla) > 50:
                    raise MappningsFel(f"{objekt}.extra får ha högst 50 fält.")
                continue
            _validera_kalla(f"{objekt}.{mal}", kalla)
        ut[objekt] = falten
    return ut


def _validera_kalla(var: str, kalla: Any, *, djup: int = 0) -> None:
    if kalla is None or isinstance(kalla, str):
        return
    if isinstance(kalla, list) and djup == 0:
        for del_ in kalla:
            _validera_kalla(var, del_, djup=1)
        return
    if isinstance(kalla, dict) and isinstance(kalla.get("fran"), list):
        for del_ in kalla["fran"]:
            if not isinstance(del_, str):
                raise MappningsFel(f"{var}: fran är en sökväg eller en lista av sökvägar.")
    if isinstance(kalla, dict):
        okanda = set(kalla) - {"fran", "uppslag", "standard", "fast", "sammanfoga", "skilje", "faktor"}
        if okanda:
            raise MappningsFel(f"{var}: okända nycklar {sorted(okanda)}.")
        faktor = kalla.get("faktor")
        if faktor is not None and (isinstance(faktor, bool) or not isinstance(faktor, (int, float)) or not faktor):
            raise MappningsFel(f"{var}: faktor ska vara ett tal skilt från noll.")
        if "uppslag" in kalla and not isinstance(kalla["uppslag"], dict):
            raise MappningsFel(f"{var}: uppslag ska vara ett objekt.")
        return
    raise MappningsFel(f"{var}: en källa är en sökväg, en lista av sökvägar eller ett objekt.")


def gallande_mappning(system: str, egen: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    """Standardmappningen för systemet med kundens egen ovanpå, fält för fält."""
    grund = STANDARD.get(system) or STANDARD["generisk"]
    # Ett system utan egen mappning för objektet (personer i Lime Go, Fortnox och
    # Visma) får den generiska. Förut tolkades ingenting: ingen extern id, inget namn.
    ut = {objekt: dict(grund.get(objekt) or STANDARD["generisk"][objekt]) for objekt in OBJEKT}
    for objekt, falten in (egen or {}).items():
        if objekt not in ut:
            continue
        for mal, kalla in falten.items():
            if mal == "extra":
                ut[objekt]["extra"] = {**{k: v for k, v in (ut[objekt].get("extra") or {}).items() if k != "*"},
                                       **kalla}
            elif kalla is None:
                ut[objekt].pop(mal, None)
            else:
                ut[objekt][mal] = kalla
    return ut


# -- Sökvägar ----------------------------------------------------------------

_DEL = re.compile(r"^([^\[\]]*)(?:\[([^=\]]+)=([^\]]*)\])?$")
_SAKNAS = object()


_SLAT = str.maketrans({"å": "a", "ä": "a", "ö": "o", "é": "e", "ü": "u", "æ": "a", "ø": "o"})


#: Normaliseringen av ett namn sparas, eftersom samma rubriker kommer på varje
#: rad. Bara korta namn: nycklarna är kundens data, och ett minne som räknar
#: poster och inte byte får inte kunna fyllas med megabyte per nyckel.
_MAX_MINNESNAMN = 80


def _slat(namn: str) -> str:
    """Namnet utan skiljetecken, skiftläge och svenska tecken: `Antal anställda`,
    `ANTAL_ANSTALLDA` och `antalAnstallda` blir alla `antalanstallda`."""
    return _slat_minne(namn) if len(namn) <= _MAX_MINNESNAMN else _slat_ra(namn)


def _slat_ra(namn: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", namn.casefold().translate(_SLAT))


_slat_minne = functools.lru_cache(maxsize=8192)(_slat_ra)


def _hitta(objekt: dict, namn: str) -> Any:
    """Postens egen nyckel för `namn`, eller `_SAKNAS`. Exakt först, sedan utan
    hänsyn till skiftläge och skiljetecken i rubriken, sist helt slätt."""
    if namn in objekt:
        return namn
    lagt = namn.casefold()
    for k in objekt:
        if isinstance(k, str) and _rubrik(k) == lagt:
            return k
    slatt = _slat(namn)
    if slatt:
        for k in objekt:
            # En rubrik som är en fråga ("Kund?", "Företag?") är en ja/nej-kolumn och
            # träffar aldrig löst: annars blev svaret "Ja" bolagets namn.
            if isinstance(k, str) and "?" not in k and _slat(k) == slatt:
                return k
    return _SAKNAS


def _nyckel(objekt: dict, namn: str) -> Any:
    k = _hitta(objekt, namn)
    return _SAKNAS if k is _SAKNAS else objekt[k]


def _rubrik(namn: str) -> str:
    """`Org.nr`, `E-post` och `Antal anställda` blir `org_nr`, `e_post`, `antal_anställda`."""
    return _rubrik_minne(namn) if len(namn) <= _MAX_MINNESNAMN else _rubrik_ra(namn)


def _rubrik_ra(namn: str) -> str:
    return re.sub(r"[\s.\-/]+", "_", namn.strip()).strip("_").casefold()


_rubrik_minne = functools.lru_cache(maxsize=8192)(_rubrik_ra)


def las(post: Any, sokvag: str, sedda: set[tuple[str, ...]] | None = None) -> Any:
    """Värdet på sökvägen, eller None. Kastar aldrig. `sedda` får stigen av
    postens egna nycklar som lästes, så långt den gick genom objekt: det är
    underlaget för vilka fält som aldrig användes (`Mappad.oanvanda`)."""
    nu: Any = post
    stig: list[str] = []
    i_objekt = True

    def klar(varde: Any) -> Any:
        if sedda is not None and stig:
            sedda.add(tuple(stig))
        return varde

    for del_ in sokvag.split("."):
        traff = _DEL.match(del_)
        if not traff:
            return klar(None)
        namn, filterfalt, filtervarde = traff.groups()
        if namn:
            if isinstance(nu, list):
                i_objekt = False
                if namn.isdigit():
                    nu = nu[int(namn)] if int(namn) < len(nu) else None
                else:
                    nu = next((p for p in nu if isinstance(p, dict)), None)
                    nu = _nyckel(nu, namn) if isinstance(nu, dict) else None
            elif isinstance(nu, dict):
                k = _hitta(nu, namn)
                if k is _SAKNAS:
                    return klar(None)
                if i_objekt:
                    stig.append(k)
                nu = nu[k]
            else:
                return klar(None)
            if nu is _SAKNAS or nu is None:
                return klar(None)
        if filterfalt:
            i_objekt = False
            if not isinstance(nu, list):
                return klar(None)
            nu = next(
                (p for p in nu if isinstance(p, dict)
                 and str(_nyckel(p, filterfalt)).casefold() == filtervarde.casefold()),
                None,
            )
            if nu is None:
                return klar(None)
    return klar(nu)


#: Det ett kalkylblad eller ett skript skriver i en tom cell. Jämförs som hela
#: värdet, aldrig som en del av det: ett bolag kan heta "Null & Intet AB".
_PLATSHALLARE = frozenset({
    "-", "--", "---", "\u2013", "\u2014", "n/a", "#n/a", "#saknas!", "#saknas", "null", "none", "nan", "nil",
    "undefined", "(tom)", "(blank)", "#värdefel!", "#value!", "#ref!", "#referens!", "#namn?", "#name?", "#div/0!",
    "#division/0!",
    # Det webbens listimport räknar som tomt (lib/leads/importvarden.ts: TOMT), så att
    # samma fil ger samma utfall. Med ett undantag: `x` är tomt där men står kvar här,
    # eftersom ett kryss i en ja/nej-kolumn (kontakta inte) betyder ja.
    "?", "??", "???", "na", "saknas", "ingen", "inget", "okänd", "okant", "unknown", "ej angivet", "ej angiven",
})


def _tomt(varde: Any) -> bool:
    """Ingenting att spara: null, tomt, NaN (pandas lucka) eller en platshållare
    som `-`, `N/A` och `#SAKNAS!`. Förut blev `-` ett bolagsnamn och `nan` en postort."""
    if varde is None or varde == [] or varde == {}:
        return True
    if isinstance(varde, float):
        return varde != varde
    if isinstance(varde, str):
        ren = varde.strip()
        return not ren or ren.casefold() in _PLATSHALLARE
    return False


def _los(post: Any, kalla: Any, sedda: set[tuple[str, ...]] | None = None) -> Any:
    """Källans värde ur posten, eller None."""
    if kalla is None:
        return None
    if isinstance(kalla, str):
        varde = las(post, kalla, sedda)
        return None if _tomt(varde) else varde
    if isinstance(kalla, list):
        funnet = None
        for del_ in kalla:
            varde = _los(post, del_, sedda)
            # Alla källor läses även efter en träff: en kolumn som regeln känner
            # till är inte "oanvänd" bara för att en annan kolumn hann före.
            if funnet is None and not _tomt(varde):
                funnet = varde
                if sedda is None:
                    break
        return funnet
    if "fast" in kalla:
        return kalla["fast"]
    if "sammanfoga" in kalla:
        delar = [las(post, s, sedda) for s in kalla["sammanfoga"]]
        text = str(kalla.get("skilje") or "").join(
            str(d) for d in delar if not _tomt(d) and not isinstance(d, (dict, list)))
        varde: Any = text or None
    else:
        varde = _los(post, kalla.get("fran"), sedda)
    uppslag = kalla.get("uppslag")
    if uppslag is not None and not _tomt(varde) and not isinstance(varde, (dict, list)):
        nyckel = _uppslagsnyckel(varde)
        traff = next((v for k, v in uppslag.items() if str(k).casefold() == nyckel), _SAKNAS)
        varde = None if traff is _SAKNAS else traff
    faktor = kalla.get("faktor")
    if faktor is not None and not _tomt(varde) and not isinstance(varde, (dict, list, bool)):
        try:
            tal = falt.decimaltal(varde)
        except falt.FaltFel:
            pass                                     # målfältets tolk säger vad som är fel med värdet
        else:
            if tal is not None:
                produkt = round(tal * faktor, 6)
                varde = int(produkt) if float(produkt).is_integer() else produkt
    return kalla.get("standard") if _tomt(varde) else varde


def _uppslagsnyckel(varde: Any) -> str:
    """Värdet som uppslaget jämför med: utan skiftläge, ja/nej som `true`/`false`,
    och statuskoden 1.0 ur pandas som koden 1."""
    if isinstance(varde, bool):
        return "true" if varde else "false"
    if isinstance(varde, float) and varde.is_integer():
        return str(int(varde))
    return str(varde).strip().casefold()


def _sann(varde: Any) -> bool:
    """Ett ifyllt värde är sant om det inte uttryckligen säger nej. En
    tidpunkt i `deletedAt` betyder alltså raderad."""
    if isinstance(varde, str):
        # FALSKT och SANT är svensk Excels ja och nej. Förut var FALSKT ett ja: en
        # rad med `deleted: FALSKT` raderades och `kontakta_inte: FALSKT` spärrades.
        return varde.strip().casefold() not in ("", "false", "0", "nej", "no", "n", "f", "null", "none",
                                                "falskt", "falsk", "off", "ej")
    return bool(varde)


def _nagon_sann(post: Any, kalla: Any, sedda: set[tuple[str, ...]] | None = None) -> bool:
    """För `raderad` och `hoppa_over`: det räcker att EN av källorna säger ja.
    Annars hade ett `is_deleted: false` dolt ett `active_flag: false` bredvid."""
    if isinstance(kalla, list):
        return any([_sann(_skalar(_los(post, del_, sedda))) for del_ in kalla])
    return _sann(_skalar(_los(post, kalla, sedda)))


# -- Mappning av en post -----------------------------------------------------


@dataclass
class Mappad:
    """En källpost tolkad till den kanoniska modellen."""

    falt: dict[str, Any] = field(default_factory=dict)
    extra: dict[str, Any] = field(default_factory=dict)
    externt_id: str | None = None
    uppdaterad: str | None = None
    raderad: bool = False
    hoppa_over: bool = False
    #: Fält som inte gick att tolka: [{"falt", "kod", "varde"}]. Posten synkas ändå.
    fel: list[dict[str, Any]] = field(default_factory=list)
    #: Källans fält med ett värde som ingen regel läste, som sökvägar (`nyckeltal.oms_tkr`).
    #: Bara namnen, aldrig värdena.
    oanvanda: list[str] = field(default_factory=list)
    #: Värden som målfältets uppslag inte kände: [(målfält, värde)]. Fältet fick
    #: då inget värde ur källan (för relationen: anslutningens standardrelation).
    okanda: list[tuple[str, str]] = field(default_factory=list)
    #: Datumfältens råa text, som underlag för satsens datumordning (`mappa_sats`).
    datum_ra: dict[str, str] = field(default_factory=dict)


def _skalar(varde: Any) -> Any:
    """Ett objekt eller en lista är aldrig ett fältvärde."""
    return None if isinstance(varde, (dict, list)) else varde


def _eget_falt(extra: dict[str, Any], namn: str, varde: Any) -> None:
    """Ett eget fält som går att lagra som jsonb: tal och ja/nej som de är, allt
    annat som text utan NUL och halva tecken. Oändligt och för stora tal sparas
    som text, eftersom JSON inte har dem."""
    nyckel = falt.rensa(namn)[:60]
    if not nyckel:
        return
    if isinstance(varde, bool) or (isinstance(varde, int) and abs(varde) < 10**18):
        extra[nyckel] = varde
    elif isinstance(varde, float) and varde == varde and varde not in (float("inf"), float("-inf")):
        extra[nyckel] = varde
    else:
        text = falt.rensa(str(varde))[:500]
        if text:
            extra[nyckel] = text


#: Så många oanvända fält räknas upp per post, och så djupt går genomgången.
_MAX_OANVANDA, _MAX_DJUP = 50, 3


def _blad(post: dict, stig: tuple[str, ...] = ()):
    """Stigarna till postens värden. Ett objekt gås igenom, en lista är ett värde."""
    for k, v in post.items():
        if not isinstance(k, str):
            continue
        if isinstance(v, dict) and v and len(stig) + 1 < _MAX_DJUP:
            yield from _blad(v, stig + (k,))
        elif not _tomt(v):
            yield stig + (k,)


def _oanvanda(post: dict, sedda: set[tuple[str, ...]]) -> list[str]:
    """Fälten med värde som ingen regel läste. En regel som läst ett objekt
    eller en lista har läst allt under det."""
    ut: list[str] = []
    for stig in _blad(post):
        if any(stig[:len(s)] == s or s[:len(stig)] == stig for s in sedda):
            continue
        namn = falt.rensa(".".join(stig))[:200]
        if namn:
            ut.append(namn)
        if len(ut) >= _MAX_OANVANDA:
            break
    return ut


#: Bolagets datumfält, vars ordning (dag eller månad först) avgörs för hela satsen.
DATUMFALT = ("kund_sedan", "avtalsslut")


def mappa_sats(poster: list[Any], objekt: str, mappning: dict[str, dict[str, Any]]) -> list[Mappad]:
    """Tolkar en hel sats. Datumens ordning avgörs av kolumnen, som i webbens
    listimport: står månaden först någonstans (`3/25/2027`) läses hela kolumnen
    så, också `4/5/2027`, som annars hade blivit den 4 maj. En sats utan ett
    sådant värde läses dag först, som svenska filer skrivs."""
    mappade = [mappa(p, objekt, mappning) for p in poster]
    ordningar = {mal: "md" for mal in DATUMFALT
                 if falt.datumordning([m.datum_ra.get(mal) for m in mappade]) == "md"}
    if ordningar:
        mappade = [mappa(p, objekt, mappning, datumordning=ordningar) for p in poster]
    return mappade


def mappa(post: Any, objekt: str, mappning: dict[str, dict[str, Any]], *,
          datumordning: dict[str, str] | None = None) -> Mappad:
    """Tolkar en källpost. Kastar aldrig: fel hamnar i `Mappad.fel`."""
    ut = Mappad()
    ordningar = datumordning or {}
    if not isinstance(post, dict):
        ut.fel.append({"falt": "*", "kod": "post_inte_objekt"})
        ut.hoppa_over = True
        return ut
    regler = mappning.get(objekt) or {}
    post = _packa_upp(post, regler)
    sedda: set[tuple[str, ...]] = set()

    eid = _skalar(_los(post, regler.get("externt_id"), sedda))
    ut.externt_id = falt.text(eid, max_langd=200)
    ut.raderad = _nagon_sann(post, regler.get("raderad"), sedda)
    ut.hoppa_over = _nagon_sann(post, regler.get("hoppa_over"), sedda)
    try:
        ut.uppdaterad = falt.tidpunkt(_skalar(_los(post, regler.get("uppdaterad"), sedda)))
    except falt.FaltFel:
        ut.uppdaterad = None

    ra = {mal: _skalar(_los(post, regler.get(mal), sedda)) for mal in MALFALT[objekt]}
    # Ett värde som uppslaget inte känner: förut föll det bort utan besked, och en
    # okänd status blev tyst anslutningens standardrelation. Det är inget fel
    # (leverantörernas standardmappningar räknar med okända kategorier, och ett
    # fältfel på varje rad hade gett en supportrapport per synk), men det sägs:
    # värdet står i svaret, så att kunden kan lägga det i sitt uppslag.
    for mal, regel in regler.items():
        if (mal in ra and isinstance(regel, dict) and isinstance(regel.get("uppslag"), dict)
                and "standard" not in regel and "fast" not in regel):
            okant = _skalar(_los(post, {k: v for k, v in regel.items() if k in ("fran", "sammanfoga", "skilje")}))
            if not _tomt(okant) and _uppslagsnyckel(okant) not in {str(k).casefold() for k in regel["uppslag"]}:
                ut.okanda.append((mal, falt.rensa(str(okant)).strip()[:40]))
    land = (falt.text(ra.get("land"), max_langd=60) or "SE") if objekt == "bolag" else "SE"
    land = _landskod(land)

    def satt(mal: str, tolk) -> None:
        if _tomt(ra.get(mal)):
            return
        try:
            varde = tolk(ra[mal])
        except falt.FaltFel as fel:
            ut.fel.append({"falt": mal, "kod": fel.kod, "varde": falt.rensa(str(fel.varde))[:80]})
            return
        except Exception:  # noqa: BLE001 - mappa kastar aldrig: ett värde får inte fälla hela satsen
            _logg.exception("crm: tolken för %s kastade ett oväntat undantag", mal)
            ut.fel.append({"falt": mal, "kod": "varde_ogiltigt"})
            return
        if varde is not None:
            ut.falt[mal] = varde

    if objekt == "bolag":
        # Landet skrivs bara när källan anger det; annars gäller postens eget
        # (Sverige för en ny post). Tolkningen av telefon och postnummer
        # utgår ändå från Sverige.
        if not _tomt(ra.get("land")):
            ut.falt["land"] = land
        satt("namn", lambda v: falt.text(v, max_langd=300))
        # Källan säger att kunden är en privatperson. Synken avgör sedan om
        # posten sparas alls (anslutningens `privatpersoner`). Numret är då ett
        # personnummer och sparas aldrig, och posten är ingen enskild firma.
        privat = not _tomt(ra.get("privatperson")) and _sann(ra["privatperson"])
        if not _tomt(ra.get("privatperson")):
            ut.falt["privatperson"] = privat
        if privat:
            ra["orgnr"] = ra["momsnr"] = None
        if not _tomt(ra.get("orgnr")):
            try:
                visning, nyckel, enskild = falt.orgnr(ra["orgnr"])
            except falt.FaltFel as fel:
                # Ett utländskt bolags registreringsnummer är inget fel, bara inget svenskt orgnr.
                # Värdet sparas inte i felloggen: ett felskrivet nummer kan vara ett personnummer.
                if land == "SE":
                    ut.fel.append({"falt": "orgnr", "kod": fel.kod})
            except Exception:  # noqa: BLE001 - som i satt: ett värde får inte fälla hela satsen
                _logg.exception("crm: tolken för orgnr kastade ett oväntat undantag")
                ut.fel.append({"falt": "orgnr", "kod": "varde_ogiltigt"})
            else:
                if enskild:
                    # En enskild firmas organisationsnummer är ägarens personnummer, och
                    # personnummer sparas inte (docs/BESLUT.md 2026-11-23). Bolaget märks
                    # som enskild firma och känns igen på domän eller namn i stället.
                    ut.falt["enskild_firma"] = True
                    ut.fel.append({"falt": "orgnr", "kod": "orgnr_ar_personnummer", "varde": "(sparas inte)"})
                else:
                    ut.falt.update(orgnr=visning, orgnr_nyckel=nyckel, enskild_firma=False)
        satt("momsnr", falt.momsnr)
        satt("bolagsform", falt.bolagsform)
        satt("sni", falt.sni)
        if not _tomt(ra.get("webbplats")):
            try:
                url, doman = falt.webbplats(ra["webbplats"])
            except falt.FaltFel as fel:
                ut.fel.append({"falt": "webbplats", "kod": fel.kod, "varde": falt.rensa(str(fel.varde))[:80]})
            except Exception:  # noqa: BLE001 - som i satt: ett värde får inte fälla hela satsen
                _logg.exception("crm: tolken för webbplats kastade ett oväntat undantag")
                ut.fel.append({"falt": "webbplats", "kod": "varde_ogiltigt"})
            else:
                ut.falt.update(webbplats=url, doman=doman)
        satt("epost", falt.epost)
        satt("telefon", lambda v: falt.telefon(v, land=land))
        satt("gatuadress", lambda v: falt.text(v, max_langd=300))
        satt("co", lambda v: falt.text(v, max_langd=200))
        satt("postnr", lambda v: falt.postnr(v, land=land))
        satt("postort", lambda v: falt.text(v, max_langd=120))
        satt("anstallda", lambda v: falt.heltal(v, lagst=0, hogst=falt.STORSTA_ANTAL))
        satt("omsattning", falt.belopp)
        satt("relation", _relation)
        for mal in DATUMFALT:
            if isinstance(ra.get(mal), str):
                ut.datum_ra[mal] = ra[mal]
        satt("kund_sedan", lambda v: falt.datum(v, ordning=ordningar.get("kund_sedan", "dm")))
        satt("avtalsslut", lambda v: falt.datum(v, ordning=ordningar.get("avtalsslut", "dm")))
        satt("ansvarig", lambda v: falt.text(v, max_langd=200))
    else:
        satt("fornamn", lambda v: falt.text(v, max_langd=120))
        satt("efternamn", lambda v: falt.text(v, max_langd=120))
        if "fornamn" not in ut.falt and "efternamn" not in ut.falt and not _tomt(ra.get("namn")):
            namn = falt.text(ra["namn"], max_langd=240) or ""
            fore, komma, efter = (d.strip() for d in namn.partition(","))
            if komma and fore and efter and (" " not in fore or fore.split()[0].casefold() in _NAMNPREFIX):
                # "Berg, Anna" och "von Essen, Carl": efternamnet först. Förut blev förnamnet "Berg,".
                forst, sist = efter, fore
            else:
                # "Anna Berg, VD": namnet står före kommat, och resten är titeln när källan inte har någon.
                forst, _, sist = (fore or efter).partition(" ")
                if komma and fore and efter and _tomt(ra.get("titel")):
                    ra["titel"] = efter
            ut.falt["fornamn"] = forst
            if sist:
                ut.falt["efternamn"] = sist
        satt("titel", lambda v: falt.text(v, max_langd=200))
        satt("epost", falt.epost)
        satt("telefon", falt.telefon)
        satt("mobil", falt.telefon)
        satt("rattslig_grund", _rattslig_grund)
        satt("kalla_typ", _kalltyp)
        satt("kalla_namn", lambda v: falt.text(v, max_langd=300))
        satt("insamlad_at", falt.tidpunkt)
        satt("bolag_externt_id", lambda v: falt.text(v, max_langd=200))
        if not _tomt(ra.get("bolag_orgnr")):
            try:
                ut.falt["bolag_orgnr_nyckel"] = falt.orgnr(ra["bolag_orgnr"])[1]
            except falt.FaltFel:
                pass
    if not _tomt(ra.get("kontakta_inte")):
        ut.falt["kontakta_inte"] = _sann(ra["kontakta_inte"])
    if ut.falt.get("privatperson"):
        # En privatperson står aldrig som kontaktbar (migration 161).
        ut.falt["kontakta_inte"] = True

    for namn, sokvag in (regler.get("extra") or {}).items():
        varde = las(post, sokvag, sedda)
        if namn == "*":
            # Hela objektet på sökvägen, bara skalära värden och högst 50 fält.
            if isinstance(varde, dict):
                for k, v in list(varde.items())[:50]:
                    if isinstance(k, str) and not isinstance(v, (dict, list)) and not _tomt(v):
                        _eget_falt(ut.extra, k, v)
        elif not _tomt(varde) and not isinstance(varde, (dict, list)):
            _eget_falt(ut.extra, namn, varde)
    ut.oanvanda = _oanvanda(post, sedda)
    return ut


#: Omslag som ett API lägger runt en enskild post: Fortnox svarar GET
#: /3/customers/{nr} med `{"Customer": {...}}`. Jämförs utan skiftläge.
_OMSLAG = frozenset({"customer", "company", "account", "organization", "organisation", "contact", "person"})


def _sokvagar(kalla: Any):
    """Sökvägarna en regel (eller en hel mappning) läser."""
    if isinstance(kalla, str):
        yield kalla
    elif isinstance(kalla, list):
        for del_ in kalla:
            yield from _sokvagar(del_)
    elif isinstance(kalla, dict):
        for k, v in kalla.items():
            if k not in ("uppslag", "standard", "fast", "skilje", "faktor"):
                yield from _sokvagar(v)


def _packa_upp(post: dict, regler: dict[str, Any]) -> dict:
    """Posten inuti ett omslag med en enda nyckel, som `{"Customer": {...}}`.
    Förut blev en sådan post tom. Läser mappningen själv genom omslaget
    (`Customer.Name`) lämnas posten som den är."""
    if len(post) != 1:
        return post
    ((nyckel, inre),) = post.items()
    if not (isinstance(nyckel, str) and isinstance(inre, dict) and nyckel.casefold() in _OMSLAG):
        return post
    prefix = nyckel.casefold() + "."
    if any(s.casefold().startswith(prefix) for s in _sokvagar(regler)):
        return post
    return inre


#: Ord som inleder ett efternamn: "von Essen, Carl" är efternamnet först.
_NAMNPREFIX = frozenset({"von", "af", "de", "van", "der", "den", "del", "di", "da", "la", "le", "du", "ter", "ten"})


def _relation(varde: Any) -> str:
    nyckel = str(varde).strip().casefold()
    traff = _RELATION_ALLMAN.get(nyckel) or (nyckel if nyckel in RELATIONER else None)
    if not traff:
        raise falt.FaltFel("relation_okand", varde)
    return traff


def _rattslig_grund(varde: Any) -> str:
    nyckel = str(varde).strip().casefold().replace(" ", "_")
    nyckel = {"contract": "avtal", "legitimate_interest": "berattigat_intresse",
              "berättigat_intresse": "berattigat_intresse", "consent": "samtycke"}.get(nyckel, nyckel)
    if nyckel not in RATTSLIGA_GRUNDER:
        raise falt.FaltFel("rattslig_grund_okand", varde)
    return nyckel


_KALLTYP_IN = {**{en: sv for sv, en in KALLTYPER.items()}, **{sv: sv for sv in KALLTYPER},
               "bolagets webbplats": "bolagets_webbplats", "webbplats": "bolagets_webbplats",
               "website": "bolagets_webbplats", "registry": "register", "kund": "kunden"}


def _kalltyp(varde: Any) -> str:
    """Källans typ, på svenska eller med API:ts namn. Okänt värde är ett fel."""
    traff = _KALLTYP_IN.get(str(varde).strip().casefold())
    if not traff:
        raise falt.FaltFel("kalltyp_okand", varde)
    return traff


_LANDER = {
    "sverige": "SE", "sweden": "SE", "se": "SE", "swe": "SE",
    "norge": "NO", "norway": "NO", "danmark": "DK", "denmark": "DK",
    "finland": "FI", "suomi": "FI", "tyskland": "DE", "germany": "DE",
    "storbritannien": "GB", "united kingdom": "GB", "uk": "GB",
    "usa": "US", "united states": "US",
    # ISO 3166 alfa-3 och fler grannländer. Förut sparades "NOR" som land, och
    # telefon och postnummer tolkades inte som norska utan som okänt land.
    "nor": "NO", "dnk": "DK", "fin": "FI", "deu": "DE", "gbr": "GB", "isl": "IS", "est": "EE",
    "lva": "LV", "ltu": "LT", "pol": "PL", "nld": "NL", "bel": "BE", "fra": "FR", "esp": "ES",
    "ita": "IT", "che": "CH", "aut": "AT", "irl": "IE", "ala": "AX",
    "island": "IS", "iceland": "IS", "estland": "EE", "estonia": "EE", "lettland": "LV", "latvia": "LV",
    "litauen": "LT", "lithuania": "LT", "polen": "PL", "poland": "PL", "nederländerna": "NL",
    "netherlands": "NL", "holland": "NL", "belgien": "BE", "belgium": "BE", "frankrike": "FR",
    "france": "FR", "spanien": "ES", "spain": "ES", "italien": "IT", "italy": "IT", "schweiz": "CH",
    "switzerland": "CH", "österrike": "AT", "austria": "AT", "irland": "IE", "ireland": "IE",
    "åland": "AX", "aland": "AX", "deutschland": "DE",
}


def _landskod(land: str) -> str:
    ren = land.strip()
    if len(ren) == 2 and ren.isalpha():
        return ren.upper()
    return _LANDER.get(ren.casefold(), ren[:60])


# -- CSV ---------------------------------------------------------------------


#: Byten för å, ä, ö, Å, Ä och Ö i de kodningar svenska filer skrivs i.
_WINDOWS_BYTE = bytes([0xE5, 0xE4, 0xF6, 0xC5, 0xC4, 0xD6])
_MAC_BYTE = bytes([0x8C, 0x8A, 0x9A])
_DOS_BYTE = bytes([0x86, 0x84, 0x94, 0x8F, 0x8E, 0x99])
#: Citattecken, tankstreck och ellips i Windows-1252. I en DOS-fil är samma byte
#: bokstäver som svenskan inte har (æ, Æ, ô, û, ù, à), så de avgör åt andra hållet.
_WINDOWS_SKILJE = bytes([0x91, 0x92, 0x93, 0x96, 0x97, 0x85])


def avkoda(ra: bytes, teckenkodning: str | None = None) -> str:
    """Filens text, vilken teckenkodning kundens system än skrev den i.

    Samma ordning som listimporten i webben (`lib/leads/importfil.ts: avkoda`),
    så att samma fil läses lika på båda ställena: BOM avgör; utan BOM prövas
    UTF-16 (varannan byte noll), sedan strikt UTF-8. En fil som inte är UTF-8
    läses i den kodning avsändaren anger i `Content-Type`, om den går att läsa
    så, annars efter byten: Mac Roman har å, ä och ö på 0x8C, 0x8A och 0x9A,
    DOS-kodningen (CP850, Excels "CSV (MS-DOS)") på 0x86, 0x84 och 0x94, och
    Windows-1252 (svensk Excels "CSV (avgränsad)") på 0xE5, 0xE4 och 0xF6.

    UTF-8 prövas före avsändarens ord: ett `charset=iso-8859-1` på en fil som
    är UTF-8 gav annars `Ã¥` för å, och en riktig Latin-1-fil med å, ä eller ö
    är aldrig giltig UTF-8.
    """
    if ra[:3] == b"\xef\xbb\xbf":
        return ra[3:].decode("utf-8", errors="replace")
    if ra[:2] == b"\xff\xfe":
        return ra[2:].decode("utf-16-le", errors="replace")
    if ra[:2] == b"\xfe\xff":
        return ra[2:].decode("utf-16-be", errors="replace")
    prov = ra[: min(len(ra), 4000) & ~1]
    if len(prov) >= 8:
        jamna, udda = prov[0::2].count(0), prov[1::2].count(0)
        if udda > len(prov) * 0.2 and jamna < len(prov) * 0.02:
            return ra.decode("utf-16-le", errors="replace")
        if jamna > len(prov) * 0.2 and udda < len(prov) * 0.02:
            return ra.decode("utf-16-be", errors="replace")
    try:
        return ra.decode("utf-8")
    except UnicodeDecodeError:
        pass
    if teckenkodning and teckenkodning.strip().lower().replace("_", "-") not in ("utf-8", "utf8"):
        try:
            return ra.decode(teckenkodning.strip())
        except (LookupError, ValueError):
            pass                                    # okänd kodning, eller så är filen inte skriven i den
    return ra.decode(_gissad_kodning(ra), errors="replace")


def _gissad_kodning(ra: bytes) -> str:
    """Vilken av de gamla kodningarna en fil utan BOM är skriven i, efter var å, ä och ö står."""
    def antal(byte: bytes) -> int:
        return sum(ra.count(bytes([b])) for b in byte)

    if antal(_WINDOWS_BYTE):
        return "cp1252"
    if antal(_MAC_BYTE):
        return "mac_roman"
    if antal(_DOS_BYTE) and not antal(_WINDOWS_SKILJE):
        return "cp850"
    return "cp1252"


def tolka_csv(text: str, *, max_rader: int = 5000) -> list[dict[str, str]]:
    """En CSV-kropp till poster med rubrikraden som nycklar.

    Skiljetecknet gissas mellan semikolon, komma och tabb (svensk Excel skriver
    semikolon). `sep=;` på första raden respekteras. Rubrikerna normaliseras
    som i `_rubrik`, så att `Org.nr` och `org_nr` är samma kolumn. Radslutet
    får vara LF, CRLF eller bara CR (äldre Excel för Mac). Står samma rubrik
    två gånger gäller den första kolumnen som har ett värde på raden.
    """
    text = text.lstrip("\ufeff")
    rader = text.splitlines()
    forsta = next((r for r in rader if r.strip()), "")
    skilje = None
    if forsta.strip().lower().startswith("sep=") and len(forsta.strip()) == 5:
        skilje = forsta.strip()[4]
        text = text[text.index(forsta) + len(forsta):].lstrip("\r\n")
        forsta = next((r for r in text.splitlines() if r.strip()), "")
    if skilje is None:
        skilje = max(";,\t", key=forsta.count)
    lasare = csv.reader(io.StringIO(text, newline=""), delimiter=skilje)
    rubriker: list[str] = []
    for rad in lasare:
        if any(cell.strip() for cell in rad):
            rubriker = [_rubrik(r) for r in rad]
            break
    ut: list[dict[str, str]] = []
    for rad in lasare:
        if not any(cell.strip() for cell in rad):
            continue
        if len(ut) >= max_rader:
            raise MappningsFel(f"Filen har fler än {max_rader} rader. Dela upp den.")
        post: dict[str, str] = {}
        for i, r in enumerate(rubriker):
            cell = rad[i].strip() if i < len(rad) else ""
            if r and (r not in post or (cell and not post[r])):
                post[r] = cell
        ut.append(post)
    return ut
