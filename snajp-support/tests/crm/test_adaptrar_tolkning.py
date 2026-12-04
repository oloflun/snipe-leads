"""Källsystemens poster som leverantörernas API:er faktiskt skickar dem.

Varje test här visade ett tolkningsfel innan det rättades (2026-12-04): ett
fält som aldrig hittades, ett ja/nej som lästes tvärtom, eller ett skrivsätt
som föll som fel fast det är vanligt i svenska och nordiska system. Formaten
är skrivna efter leverantörernas publika dokumentation.
"""

from __future__ import annotations

import pytest

from app.crm import adaptrar, falt


def _mappa(system: str, objekt: str, post: dict) -> adaptrar.Mappad:
    return adaptrar.mappa(post, objekt, adaptrar.gallande_mappning(system, None))


# -- Ja och nej --------------------------------------------------------------


@pytest.mark.parametrize("nej", ["FALSKT", "falskt", "Falsk", "off", "Ej"])
def test_svensk_excels_falskt_ar_nej(nej):
    # Svensk Excel skriver SANT och FALSKT. Förut var FALSKT ett ja: en rad med
    # `deleted: FALSKT` raderades och `kontakta_inte: FALSKT` spärrades.
    m = _mappa("generisk", "bolag", {"id": "1", "namn": "Åkesson AB", "deleted": nej, "kontakta_inte": nej})
    assert m.raderad is False
    assert m.falt["kontakta_inte"] is False


def test_csv_med_falskt_i_kontakta_inte_sparrar_inte():
    ra = "Företagsnamn;Org.nr;Kontakta inte\r\nÅkesson AB;556036-0793;FALSKT\r\n".encode("cp1252")
    rad = adaptrar.tolka_csv(adaptrar.avkoda(ra))[0]
    m = adaptrar.mappa(rad, "bolag", adaptrar.gallande_mappning("generisk", None))
    assert m.falt["namn"] == "Åkesson AB" and m.falt["orgnr_nyckel"] == "5560360793"
    assert m.falt["kontakta_inte"] is False


@pytest.mark.parametrize("aktiv,raderad", [("Nej", True), ("no", True), ("FALSKT", True),
                                           ("Ja", False), ("yes", False), ("SANT", False)])
def test_aktiv_som_ord_avgor_om_kunden_ar_borttagen(aktiv, raderad):
    # Fortnox Active ur en export eller ett mellanlager: "Nej" lästes inte alls,
    # och en inaktiv kund synkades som aktiv.
    m = _mappa("fortnox", "bolag", {"CustomerNumber": "7", "Name": "Åkesson AB", "Active": aktiv})
    assert m.raderad is raderad


# -- Organisationsnummer, telefon, land och tid -------------------------------


def test_orgnr_med_landsprefix_utan_momsens_01():
    # "SE5560360793" står i fakturasystem som skriver landet framför numret.
    assert falt.orgnr("SE5560360793") == ("556036-0793", "5560360793", False)
    assert falt.orgnr("SE-556036-0793") == ("556036-0793", "5560360793", False)


@pytest.mark.parametrize("skrivet", ["(+47) 22 12 34 56", "Tel: +47 22 12 34 56", "tel:+4722123456"])
def test_telefon_med_plus_efter_inledande_tecken_behaller_landskoden(skrivet):
    assert falt.telefon(skrivet, land="NO") == "+4722123456"


@pytest.mark.parametrize("skrivet,kod", [("NOR", "NO"), ("DNK", "DK"), ("FIN", "FI"), ("DEU", "DE"),
                                         ("GBR", "GB"), ("Nederländerna", "NL"), ("Netherlands", "NL"),
                                         ("Polen", "PL"), ("Estland", "EE"), ("Frankrike", "FR")])
def test_land_som_trebokstavskod_eller_namn_blir_tvabokstavskod(skrivet, kod):
    m = _mappa("generisk", "bolag", {"id": "1", "namn": "Utland AB", "land": skrivet})
    assert m.falt["land"] == kod


@pytest.mark.parametrize("skrivet", ["0001-01-01T00:00:00", "1900-01-01T00:00:00Z"])
def test_systemens_inget_datum_ar_ingen_andringstid(skrivet):
    # .NET-systemen (SuperOffice, Visma, Dynamics) skriver DateTime.MinValue
    # för en post som aldrig ändrats. Förut sparades år 1 som källans ändringstid.
    assert falt.tidpunkt(skrivet) is None
    m = _mappa("superoffice", "bolag", {"ContactId": 5, "Name": "Åkesson AB", "UpdatedDate": skrivet})
    assert m.uppdaterad is None


# -- Fält som aldrig hittades --------------------------------------------------


def test_pipedrive_v1_gatuadress_har_gatunumret():
    # v1 har gatan och numret som egna fält på toppnivån. Förut föll numret bort.
    m = _mappa("pipedrive", "bolag", {
        "id": 1, "name": "Åkesson AB", "address": "Storgatan 12, 111 22 Stockholm, Sverige",
        "address_route": "Storgatan", "address_street_number": "12", "address_postal_code": "111 22",
        "address_locality": "Stockholm", "address_country": "Sverige", "active_flag": True})
    assert m.falt["gatuadress"] == "Storgatan 12"
    assert "address_street_number" not in m.oanvanda


def test_hubspot_kontaktens_bolag_ur_associationerna():
    # v3 med `associations=companies` bär bolaget i associationerna; egenskapen
    # associatedcompanyid kommer bara när den begärs. Förut hittades inget bolag.
    m = _mappa("hubspot", "person", {
        "id": "9", "properties": {"firstname": "Anna", "lastname": "Berg", "email": "anna@akesson.se"},
        "associations": {"companies": {"results": [
            {"id": "77", "type": "contact_to_company_unlabeled"}, {"id": "123", "type": "contact_to_company"}]}},
        "archived": False})
    assert m.falt["bolag_externt_id"] == "123"


def test_fortnox_listans_telefon():
    # GET /3/customers ger `Phone`, inte Phone1 som den enskilda kunden.
    m = _mappa("fortnox", "bolag", {"@url": "https://api.fortnox.se/3/customers/1", "CustomerNumber": "1",
                                    "Name": "Åkesson AB", "OrganisationNumber": "556036-0793",
                                    "Phone": "08-123 45 67"})
    assert m.falt["telefon"] == "+4681234567"


def test_fortnox_inslagen_kund_packas_upp():
    # GET /3/customers/{nr} svarar {"Customer": {...}}. Förut blev posten tom.
    m = _mappa("fortnox", "bolag", {"Customer": {"CustomerNumber": "1", "Name": "Åkesson AB",
                                                 "OrganisationNumber": "556036-0793", "Active": True,
                                                 "Type": "COMPANY"}})
    assert m.externt_id == "1"
    assert m.falt["namn"] == "Åkesson AB" and m.falt["orgnr_nyckel"] == "5560360793"
    assert m.oanvanda == []


def test_inslagen_post_packas_inte_upp_nar_kundens_mappning_laser_omslaget():
    regler = adaptrar.gallande_mappning("fortnox", {"bolag": {"namn": "Customer.Name",
                                                               "externt_id": "Customer.CustomerNumber"}})
    m = adaptrar.mappa({"Customer": {"CustomerNumber": "1", "Name": "Åkesson AB"}}, "bolag", regler)
    assert m.externt_id == "1" and m.falt["namn"] == "Åkesson AB"


@pytest.mark.parametrize("system", ["lime_go", "fortnox", "visma"])
def test_personer_fran_system_utan_egen_personmappning_tolkas(system):
    # Systemen saknar en egen personmappning. Förut tolkades ingenting: ingen
    # extern id, inget namn, ingen adress.
    m = _mappa(system, "person", {"id": 7, "firstName": "Anna", "lastName": "Berg", "email": "anna@akesson.se",
                                  "mobilePhone": "070-765 43 21", "position": "VD", "organizationId": 3})
    assert m.externt_id == "7"
    assert m.falt["fornamn"] == "Anna" and m.falt["efternamn"] == "Berg"
    assert m.falt["epost"] == "anna@akesson.se" and m.falt["mobil"] == "+46707654321"
    assert m.falt["bolag_externt_id"] == "3"
