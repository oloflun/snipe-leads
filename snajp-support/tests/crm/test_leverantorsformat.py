"""Leverantörernas egna dokumenterade former genom tolkningen (Anton 2026-12-04:
integrationerna ska vara redo att kopplas in mot externa system).

HubSpot: kontaktens form ordagrann ur listsvaret på developers.hubspot.com/docs/api/crm/contacts
(`id`, `properties`, `createdAt`, `updatedAt`, `archived`), bolagets egenskaper ur samma
dokumentations exempel. Pipedrive: API v2 enligt developers.pipedrive.com (nästlad `address`,
`emails` och `phones` som listor, `org_id`). Värdena är påhittade.
"""

import pytest

from app.crm import falt
from app.crm.adaptrar import gallande_mappning, mappa


def _mappa(system, objekt, post):
    return mappa(post, objekt, gallande_mappning(system, None))


def test_hubspot_kontakt_i_dokumenterad_form():
    m = _mappa("hubspot", "person", {
        "id": "33451",
        "properties": {"email": "lorelai@exempel.se", "firstname": "Lorelai", "lastname": "Gilmore",
                       "hs_object_id": "33451", "lastmodifieddate": "2025-07-07T20:27:17.947Z",
                       "phone": "+46 70 123 45 67", "jobtitle": "VD"},
        "createdAt": "2022-06-01T14:31:48.469Z", "updatedAt": "2025-07-07T20:27:17.947Z", "archived": False,
    })
    assert m.externt_id == "33451" and not m.fel
    assert m.falt["fornamn"] == "Lorelai" and m.falt["efternamn"] == "Gilmore"
    assert m.falt["epost"] == "lorelai@exempel.se" and m.falt["telefon"] == "+46701234567"
    assert m.falt["titel"] == "VD"


def test_hubspot_bolag_i_dokumenterad_form_med_amerikanskt_nummer():
    m = _mappa("hubspot", "bolag", {
        "id": "77",
        "properties": {"name": "HubSpot", "domain": "hubspot.com", "city": "Cambridge", "state": "Massachusetts",
                       "country": "United States", "phone": "(617) 555-0100", "hs_object_id": "77"},
        "createdAt": "2022-06-01T14:31:48.469Z", "updatedAt": "2025-07-07T20:27:17.947Z", "archived": False,
    })
    assert not m.fel, m.fel
    assert m.falt["land"] == "US" and m.falt["telefon"] == "+16175550100"
    assert m.falt["webbplats"] == "https://hubspot.com" and m.falt["postort"] == "Cambridge"
    assert not m.raderad


def test_hubspot_arkiverat_bolag_raknas_som_raderat():
    m = _mappa("hubspot", "bolag", {"id": "78", "properties": {"name": "Arkiv AB"}, "archived": True})
    assert m.raderad


def test_pipedrive_v2_bolag_och_person():
    bolag = _mappa("pipedrive", "bolag", {
        "id": 5, "name": "Exempel AB", "website": "https://exempel.se",
        "address": {"value": "Storgatan 12, 111 22 Stockholm", "route": "Storgatan", "street_number": "12",
                    "postal_code": "111 22", "locality": "Stockholm", "country": "Sweden"},
    })
    assert bolag.externt_id == "5" and not bolag.fel
    assert bolag.falt["gatuadress"] == "Storgatan 12" and bolag.falt["postnr"] == "111 22"
    assert bolag.falt["postort"] == "Stockholm" and bolag.falt["land"] == "SE"
    person = _mappa("pipedrive", "person", {
        "id": 9, "name": "Anna Andersson", "first_name": "Anna", "last_name": "Andersson", "org_id": 5,
        "emails": [{"value": "anna@exempel.se", "primary": True, "label": "work"}],
        "phones": [{"value": "070-123 45 67", "primary": True, "label": "mobile"}], "job_title": "VD",
    })
    assert person.externt_id == "9" and person.falt["bolag_externt_id"] == "5"
    assert person.falt["epost"] == "anna@exempel.se" and person.falt["telefon"] == "+46701234567"


@pytest.mark.parametrize(("varde", "land", "vantat"), [
    ("22 33 44 55", "NO", "+4722334455"),
    ("33 12 34 56", "DK", "+4533123456"),
    ("09 123 4567", "FI", "+35891234567"),
    ("030 1234567", "DE", "+49301234567"),
    ("020 7946 0958", "GB", "+442079460958"),
    ("(617) 555-0100", "US", "+16175550100"),
    ("1 617 555 0100", "US", "+16175550100"),
    ("8 612 34567", "LT", "+37061234567"),
    ("070-123 45 67", "SE", "+46701234567"),
])
def test_nummer_utan_landskod_far_landets_kod(varde, land, vantat):
    assert falt.telefon(varde, land=land) == vantat


def test_okant_land_utan_landskod_falls_fortfarande():
    with pytest.raises(falt.FaltFel):
        falt.telefon("12 34 56 78", land="ZZ")


def test_amerikanskt_nummer_med_fel_langd_ar_ogiltigt():
    with pytest.raises(falt.FaltFel):
        falt.telefon("555-555-555", land="US")


def test_svensk_excelexport_i_windows_1252_genom_generisk_mappning():
    """En export utan utvecklare (Synk › Ladda upp fil, Anton 2026-12-04): Windows-1252, semikolon,
    svenska kolumnnamn, Excels SANT/FALSKT. En inaktiv kund blir raderad, inte en ny kund."""
    from app.crm.adaptrar import avkoda, tolka_csv

    ra = ("Kundnummer;Företagsnamn;Organisationsnummer;E-post;Telefon;Ort;Aktiv\r\n"
          "1001;Åkerbergs Måleri AB;556677-8899;INFO@akerbergs.se;090-12 34 56;Umeå;SANT\r\n"
          "1003;Gamla Kunden AB;;;;;FALSKT\r\n").encode("cp1252")
    rader = tolka_csv(avkoda(ra, None))
    mappning = gallande_mappning("generisk", None)
    aktiv, inaktiv = (mappa(r, "bolag", mappning) for r in rader)
    assert aktiv.externt_id == "1001" and not aktiv.raderad
    assert aktiv.falt["namn"] == "Åkerbergs Måleri AB" and aktiv.falt["orgnr"] == "556677-8899"
    assert aktiv.falt["epost"] == "info@akerbergs.se" and aktiv.falt["telefon"] == "+4690123456"
    assert aktiv.falt["postort"] == "Umeå"
    assert inaktiv.raderad
