"""Ordlistan (planen 2026-12-13, uppgift 3.1): kundens egna ord ur kundens arbetsyta.

Alla namn, adresser och nummer nedan är påhittade. Provet ur planen: ordlistan för en
kund bär aldrig en annan kunds ord. Två kunder läggs i samma lagring med var sina namn,
kontakter, leads, inkorgar, avsändare och nummer, och ordlistan för den ena får inte
bära ett enda värde ur den andra.
"""

from __future__ import annotations

import json

import pytest

from app.ka import ordlista as o
from app.storage.memory import MemoryStorage


@pytest.fixture
def anyio_backend():
    return "asyncio"


KUND_A = {
    "slug": "nordkust-bygg", "namn": "Nordkust Bygg AB", "orgnr": "556011-2233", "telefon": "031-12 34 56",
    "adress": "Hamngatan 4, 411 06 Göteborg", "webb": "https://www.nordkustbygg.se",
    "faktura": "faktura@nordkustbygg.se",
    "kontakt": ("Ada Lindqvist", "ada.lindqvist@nordkustbygg.se", "070-111 22 33"),
    "lead": ("Fjällsjö Måleri", "Omar Haddad", "omar@fjallsjomaleri.se", "https://fjallsjomaleri.se", "0702223344"),
    "inkorg": "support@nordkustbygg.se", "avsandare": ("Ada på Nordkust", "ada@nordkustbygg.se"),
    "medlem": "agare@nordkustbygg.se",
}
KUND_B = {
    "slug": "ekbacken-konsult", "namn": "Ekbacken Konsult", "orgnr": "559988-7766", "telefon": "08-765 43 21",
    "adress": "Tallvägen 9, 123 45 Farsta", "webb": "https://ekbacken.nu",
    "faktura": "ekonomi@ekbacken.nu",
    "kontakt": ("Jonas Strömberg", "jonas@ekbacken.nu", "073-999 88 77"),
    "lead": ("Granudden Rör", "Petra Vik", "petra@granuddenror.se", "https://granuddenror.se", "0734445566"),
    "inkorg": "hej@ekbacken.nu", "avsandare": ("Jonas på Ekbacken", "jonas.s@ekbacken.nu"),
    "medlem": "vd@ekbacken.nu",
}


def _varden(kund: dict) -> list[str]:
    """Varje värde kunden äger, som det står i arbetsytan."""
    ut = [kund["slug"], kund["namn"], kund["orgnr"], kund["telefon"], kund["adress"], kund["webb"], kund["faktura"],
          kund["inkorg"], kund["medlem"], *kund["kontakt"], *kund["lead"], *kund["avsandare"]]
    return [v for v in ut if v]


async def _lagg_in(s: MemoryStorage, kund: dict) -> str:
    t = await s.create_tenant(slug=kund["slug"], name=kund["namn"])
    tid = str(t["id"])
    await s.upsert_customer_details(tid, {
        "orgnr": kund["orgnr"], "telefon": kund["telefon"], "foretagsadress": kund["adress"],
        "policy_url": kund["webb"] + "/integritet", "faktureringsmejl": kund["faktura"],
    })
    namn, mejl, telefon = kund["kontakt"]
    await s.create_customer_contact(tid, namn=namn, mejl=mejl, telefon=telefon)
    bolag, person, lead_mejl, webb, nummer = kund["lead"]
    await s.create_prospect(tid, company_name=bolag, contact_name=person, contact_email=lead_mejl,
                            profil={"website": webb, "contact_phone": nummer})
    await s.upsert_mailbox(tid, provider="imap", address=kund["inkorg"], secret_enc="x")
    avs_namn, avs_adress = kund["avsandare"]
    s._avsandarrader(tid).append({"id": "a-" + kund["slug"], "namn": avs_namn, "adress": avs_adress,
                                  "standard": True, "created_at": "2026-12-01T00:00:00+00:00"})
    s.notismottagare[tid] = [{"user_id": "u-" + kund["slug"], "email": kund["medlem"], "roll": "owner"}]
    return tid


async def _tva_kunder() -> MemoryStorage:
    s = MemoryStorage()
    await _lagg_in(s, KUND_A)
    await _lagg_in(s, KUND_B)
    return s


def _som_text(lista: o.Ordlista) -> str:
    return json.dumps([[ord_.slag, ord_.varde, ord_.grupp] for ord_ in lista.ord], ensure_ascii=False).lower()


@pytest.mark.anyio
async def test_ordlistan_bar_kundens_egna_ord():
    s = await _tva_kunder()
    lista = await o.las(s, {"kund_tenant_slug": KUND_A["slug"], "rapportor_namn": "Kim Berg"})
    slag = {(ord_.slag, ord_.varde) for ord_ in lista.ord}
    assert ("BOLAG", "nordkust bygg ab") in slag and ("BOLAG", "fjällsjö måleri") in slag
    assert ("PERSON", "ada lindqvist") in slag and ("PERSON", "omar haddad") in slag and ("PERSON", "kim berg") in slag
    assert ("MEJL", "ada.lindqvist@nordkustbygg.se") in slag and ("MEJL", "support@nordkustbygg.se") in slag
    assert ("MEJL", "agare@nordkustbygg.se") in slag and ("MEJL", "ada@nordkustbygg.se") in slag
    assert ("DOMAN", "nordkustbygg.se") in slag and ("DOMAN", "fjallsjomaleri.se") in slag
    assert ("TAL", "5560112233") in slag and ("TAL", "031123456") in slag and ("TAL", "0701112233") in slag
    assert ("TAL", "0702223344") in slag
    assert ("ADRESS", "hamngatan 4") in slag
    assert lista.kunde_inte_lasas == ()


@pytest.mark.anyio
@pytest.mark.parametrize(("egen", "annan"), [(KUND_A, KUND_B), (KUND_B, KUND_A)], ids=["a", "b"])
async def test_ordlistan_for_en_kund_bar_aldrig_en_annan_kunds_ord(egen, annan):
    s = await _tva_kunder()
    lista = await o.las(s, {"kund_tenant_slug": egen["slug"]})
    assert lista.ord, "kundens egna ord ska finnas, annars bevisar provet ingenting"
    text = _som_text(lista)
    for varde in _varden(annan):
        delar = [varde.lower()] + [d for d in varde.lower().replace("@", " ").replace(",", " ").split() if len(d) >= 4]
        for del_ in delar:
            assert del_ not in text, f"{del_!r} ur en annan kund står i ordlistan"
    siffror = {"".join(c for c in v if c.isdigit()) for v in _varden(annan)}
    for tal in (ord_.varde for ord_ in lista.ord if ord_.slag == "TAL"):
        assert tal not in siffror


@pytest.mark.anyio
async def test_en_okand_kund_ger_en_tom_ordlista_som_sager_det():
    s = await _tva_kunder()
    lista = await o.las(s, {"kund_tenant_slug": "finns-inte"})
    assert lista.ord == ()
    assert "kunden" in lista.kunde_inte_lasas


@pytest.mark.anyio
async def test_en_lasning_som_faller_star_i_kunde_inte_lasas():
    s = await _tva_kunder()

    async def faller(*_a, **_k):
        raise RuntimeError("nere")

    s.list_prospects = faller  # type: ignore[method-assign]
    lista = await o.las(s, {"kund_tenant_slug": KUND_A["slug"]})
    assert "leads" in lista.kunde_inte_lasas
    assert ("PERSON", "ada lindqvist") in {(ord_.slag, ord_.varde) for ord_ in lista.ord}


def test_gransnittets_ord_blir_aldrig_ett_eget_ord():
    lista = o.bygg(bolag=["Leads Partner AB", "Snajp"], personer=["Kim Kampanjer"])
    varden = {ord_.varde for ord_ in lista.ord}
    assert "leads partner ab" in varden and "kim kampanjer" in varden
    assert "leads" not in varden and "snajp" not in varden and "kampanjer" not in varden


def test_delarna_av_ett_namn_hor_till_namnets_grupp():
    lista = o.bygg(personer=["Ada Lindqvist"], bolag=["Nordkust Bygg AB"])
    grupp = {ord_.varde: ord_.grupp for ord_ in lista.ord}
    assert grupp["ada"] == grupp["lindqvist"] == grupp["ada lindqvist"] == "ada lindqvist"
    assert grupp["nordkust"] == grupp["nordkust bygg"] == "nordkust bygg ab"


def test_fria_mejldomaner_och_snajps_egna_blir_inga_domaner():
    lista = o.bygg(mejl=["kim.berg@gmail.com", "kund@snajp.se"], domaner=["https://www.Exempel-AB.se/om"])
    domaner = {ord_.varde for ord_ in lista.ord if ord_.slag == "DOMAN"}
    assert domaner == {"exempel-ab.se"}


def test_nummer_sparas_som_siffror_och_landsnumret_blir_en_nolla():
    lista = o.bygg(nummer=["+46 70-123 45 67", "556677-8899", "12"])
    assert {ord_.varde for ord_ in lista.ord if ord_.slag == "TAL"} == {"0701234567", "5566778899"}
