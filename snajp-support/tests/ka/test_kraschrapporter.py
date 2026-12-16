"""Systemets kraschrapporter hos dirigenten (planen 2026-12-13, uppgift 8.4, `app/ka/kraschrapporter.py`).

Dirigenten tog bara kundens ärenden. Regeln här, bakom `KA_KRASCHRAPPORTER_PA` (av som
standard), säger vilka av appens egna kraschrapporter den också tar, i vilken ordning, och att
demoförfrågningar, stoppade utskick och alla andra systemärenden aldrig tas.

Påhittade motparter och minneslagringen: ingen modell anropas för en kraschrapport.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from app import felrapport
from app.demoforfragan import DEMORAPPORTOR
from app.granskare.klass import KLASSRAPPORTOR
from app.jobs.proaktiva import PROAKTIV_RAPPORTOR
from app.ka import dirigent as d
from app.ka import kraschrapporter as kr
from app.ka.motparter import Andring
from app.leads.stoppat_utskick import STOPPRAPPORTOR

from .test_dirigent import FALT, NU, Prov, _till_publiceras

PA = SimpleNamespace(ka_pa=True, ka_kraschrapporter_pa=True)
UTAN = SimpleNamespace(ka_pa=True)
SPAR = "components/crm/app/OversiktVy.tsx:41:7 OversiktVy\nlib/crm/kampanjer.ts:12 laddaKampanjer"


@pytest.fixture
def anyio_backend():
    return "asyncio"


def krasch_falt(*, kalla: str = "webb", spar: str | None = SPAR, vag: str = "/crm/kampanjer/:id",
                kund: str | None = "exempel-ab", kod: int | None = 500, **ovrigt) -> dict:
    """Fälten felrapporteringen själv sparar (`felrapport.rapportera`)."""
    gjorde = felrapport.signatur(kalla, kod, "GET", vag)
    falt = {
        "rapportor_user_id": felrapport.FELRAPPORTOR, "rapportor_namn": felrapport.FELRAPPORTOR_NAMN,
        "kund_workspace_id": felrapport.PLATTFORMENS_ARBETSYTA, "kund_tenant_slug": felrapport.PLATTFORMENS_SLUG,
        "vy": "system", "roll": "system", "besok_av_admin": False, "sida": vag, "gjorde": gjorde,
        "hande": felrapport._hande(kalla=kalla, kod=kod, metod="GET", vag=vag, referens="ref-123abc",
                                   feltyp="TypeError", kund=kund, spar=spar),
        "vantade": "Att sidan eller anropet fungerade.",
    }
    falt.update(ovrigt)
    return falt


async def krasch(s, **kw) -> dict:
    return await s.skapa_plattformsarende(krasch_falt(**kw), aktor="system", synlig_for_kund=False)


def systemfalt(rapportor: str) -> dict:
    return {**krasch_falt(), "rapportor_user_id": rapportor, "rapportor_namn": "Snajp"}


# -- Brytaren ------------------------------------------------------------------------------------


def test_brytaren_ar_av_utan_ett_uttryckligt_ja():
    assert kr.pa(SimpleNamespace()) is False
    assert kr.pa(SimpleNamespace(ka_kraschrapporter_pa=False)) is False
    assert kr.pa(SimpleNamespace(ka_kraschrapporter_pa="true")) is False
    assert kr.pa(SimpleNamespace(ka_kraschrapporter_pa=True)) is True


def test_installningen_finns_och_ar_av():
    from app.config import Settings

    assert Settings.model_fields["ka_kraschrapporter_pa"].default is False
    assert Settings(ka_kraschrapporter_pa="1").ka_kraschrapporter_pa is True
    assert Settings(ka_kraschrapporter_pa="ja").ka_kraschrapporter_pa is False


# -- Vilka som tas ---------------------------------------------------------------------------------


@pytest.mark.anyio
async def test_appens_krasch_med_spar_tas():
    s = (await _lagret()).s
    a = await krasch(s)
    assert kr.ar_kraschrapport(a) and kr.far_tas(a, backend_pa=False)


@pytest.mark.anyio
@pytest.mark.parametrize("rapportor", [DEMORAPPORTOR, STOPPRAPPORTOR, KLASSRAPPORTOR, PROAKTIV_RAPPORTOR])
async def test_demoforfragan_stoppat_utskick_och_andra_systemarenden_tas_aldrig(rapportor):
    s = (await _lagret()).s
    a = await s.skapa_plattformsarende(systemfalt(rapportor), aktor="system", synlig_for_kund=False)
    assert not kr.ar_kraschrapport(a)
    assert not kr.far_tas(a, backend_pa=True)


@pytest.mark.anyio
async def test_kundens_arende_ar_ingen_kraschrapport():
    s = (await _lagret()).s
    a = await s.skapa_plattformsarende(dict(FALT))
    assert not kr.ar_kraschrapport(a) and not kr.far_tas(a, backend_pa=True)
    # En kund som skriver av en krasch blir inte en: källan och ingången avgör.
    b = await s.skapa_plattformsarende({**krasch_falt(), "rapportor_user_id": FALT["rapportor_user_id"]})
    assert not kr.far_tas(b, backend_pa=True)


@pytest.mark.anyio
async def test_utan_spar_eller_i_fel_form_tas_den_inte():
    s = (await _lagret()).s
    assert not kr.far_tas(await krasch(s, spar=None), backend_pa=False)
    a = await krasch(s)
    assert not kr.far_tas({**a, "hande": a["hande"] + "\nNågot som felrapporteringen aldrig skriver"},
                          backend_pa=False)
    assert not kr.far_tas({**a, "kund_workspace_id": FALT["kund_workspace_id"]}, backend_pa=False)
    assert not kr.far_tas({**a, "status": "stangd"}, backend_pa=False)
    assert not kr.far_tas({**a, "besok_av_admin": True}, backend_pa=False)


@pytest.mark.anyio
async def test_backendens_krasch_tas_bara_med_backendsparet_pa():
    s = (await _lagret()).s
    a = await krasch(s, kalla="api", vag="/api/leads/queue")
    assert not kr.far_tas(a, backend_pa=False)
    assert kr.far_tas(a, backend_pa=True)
    assert kr.far_tas(await krasch(s, kalla="webbserver"), backend_pa=False)


# -- I vilken ordning ------------------------------------------------------------------------------


@pytest.mark.anyio
async def test_den_som_kommit_flest_ganger_forst_sedan_den_aldsta():
    s = (await _lagret()).s
    gammal = await krasch(s, vag="/crm/a")
    ofta = await krasch(s, vag="/crm/b")
    ny = await krasch(s, vag="/crm/c")
    for _ in range(2):
        ofta = await s.andra_plattformsarende(ofta["id"], status="mottagen", handelse={
            "typ": "fel", "synlig_for_kund": False, "aktor": "system", "meddelande": "Samma fel igen"})
    gammal = {**gammal, "created_at": NU - timedelta(days=2)}
    ny = {**ny, "created_at": NU - timedelta(days=1)}
    assert [x["id"] for x in kr.ordning([ny, gammal, ofta])] == [ofta["id"], gammal["id"], ny["id"]]
    assert kr.ganger(ofta) == 3 and kr.ganger(ny) == 1


# -- Underlaget, utan modell -----------------------------------------------------------------------


@pytest.mark.anyio
async def test_underlaget_skrivs_av_kod_utan_kund_och_referens():
    s = (await _lagret()).s
    res = kr.underlag_for(await krasch(s), varv=1, backend_pa=False)
    assert res.eskalera is None and res.underlag["kategori"] == "granssnitt"
    text = "\n".join(str(res.underlag[f]) for f in ("steg", "vantat", "faktiskt"))
    assert "/crm/kampanjer/:id" in text and "OversiktVy.tsx:41:7 OversiktVy" in text
    for ord_ in ("exempel-ab", "ref-123abc", "Snajp", "plattformen"):
        assert ord_ not in text
    for falt, tak in (("steg", 600), ("vantat", 400), ("faktiskt", 400)):
        assert len(res.underlag[falt]) <= tak
    andra = kr.underlag_for(await krasch(s), varv=2, backend_pa=False)
    assert "igen" in andra.underlag["steg"]


@pytest.mark.anyio
async def test_underlaget_for_backendens_krasch_och_fel_form():
    s = (await _lagret()).s
    api = kr.underlag_for(await krasch(s, kalla="api", vag="/api/leads/queue"), varv=1, backend_pa=False)
    assert api.underlag["kategori"] == "backend" and api.eskalera == "kraver_backenden"
    assert kr.underlag_for(await krasch(s, kalla="api", vag="/api/x"), varv=1, backend_pa=True).eskalera is None
    a = await krasch(s)
    fel = kr.underlag_for({**a, "hande": a["hande"].replace("Källa: webb", "Källa: Kim Berg")}, varv=1,
                          backend_pa=False)
    assert fel.underlag is None and fel.eskalera == "underlaget_bar_personuppgifter"


# -- Dirigenten ------------------------------------------------------------------------------------


async def _lagret() -> Prov:
    return Prov()


async def _modell_som_inte_far_anropas(_):
    raise AssertionError("En kraschrapport går aldrig genom kundens modellsteg.")


@pytest.mark.anyio
async def test_med_brytaren_av_tas_ingen_kraschrapport():
    p = Prov()
    a = await krasch(p.s)
    await p.kor(settings=UTAN)
    assert await p.varv(a["id"]) == []


@pytest.mark.anyio
async def test_med_brytaren_pa_tas_den_och_underlaget_skrivs_utan_modell():
    p = Prov()
    a = await krasch(p.s)
    demo = await p.s.skapa_plattformsarende(systemfalt(DEMORAPPORTOR), aktor="system", synlig_for_kund=False)
    stopp = await p.s.skapa_plattformsarende(systemfalt(STOPPRAPPORTOR), aktor="system", synlig_for_kund=False)
    await p.kor(settings=PA)
    v = (await p.varv(a["id"]))[0]
    assert v["lage"] == "underlag" and v["bedomning"]["spar"] == ["rattning"]
    assert await p.varv(demo["id"]) == [] and await p.varv(stopp["id"]) == []
    await d.kor(p.s, p.m, settings=PA, nu=NU, avisera=p.avisera, grind=d.las_grind(),
                modell=_modell_som_inte_far_anropas)
    v = (await p.varv(a["id"]))[0]
    assert v["lage"] == "kodar" and v["underlag"]["kategori"] == "granssnitt"
    assert "exempel-ab" not in str(v["underlag"])


@pytest.mark.anyio
async def test_kundens_arenden_gar_fore_och_plattformens_tak_galler():
    p = Prov()
    krascher = [await krasch(p.s, vag=f"/crm/{n}") for n in ("a", "b", "c", "d")]
    kund = await p.s.skapa_plattformsarende(dict(FALT))
    logg = await p.kor(settings=PA)
    tagna = [rad for rad in logg if rad.endswith("v1: tagen")]
    assert tagna[0].startswith(kund["nummer"])
    med_varv = [k for k in krascher if await p.varv(k["id"])]
    assert len(med_varv) == d.TAK_PER_KUND_DYGN


@pytest.mark.anyio
async def test_granskaren_startas_inte_for_en_kraschrapport():
    p = Prov()
    a = await krasch(p.s)
    await p.kor(settings=SimpleNamespace(ka_pa=True, ka_kraschrapporter_pa=True, granskare_pa=True))
    assert await p.s.list_granskningar(a["id"]) == []
    assert (await p.varv(a["id"]))[0]["lage"] == "underlag"


@pytest.mark.anyio
async def test_ihopslagen_kraschrattning_gar_inte_till_slutkontrollen():
    p = Prov()
    a = await krasch(p.s)
    dir_ = d.Dirigent(p.s, p.m, nu=NU, avisera=p.avisera, grind=None, modell=None, granskare=True, settings=PA)
    assert dir_._ihopslagen({"slag": "rattning"}, a) == "ihopslagen"
    kund = await p.s.skapa_plattformsarende(dict(FALT))
    assert dir_._ihopslagen({"slag": "rattning"}, kund) == "ihopslagen_kontroll"


class KraschProv(Prov):
    """Som dirigentens prov, med kraschrapporterna på i varje runda."""

    async def kor(self, nu=NU, settings=PA):
        return await super().kor(nu=nu, settings=settings)


async def _hos_kunden(p: KraschProv) -> dict:
    a = await krasch(p.s)
    v = await _till_publiceras(p, a)
    p.publicerad(v["gren"], pr=17, version="c-v1")
    await p.kor()  # ändringsbegäran öppen och grön -> förhandsvisning
    p.m.railway.adresser[a["id"]] = "https://forhand-exempel.invalid"
    await p.kor()  # förhandsvisningen klar -> ihopslagningen startas
    p.m.github.andringar[17] = Andring(version="c-v1", kontroller="grona", oppen=False, ihopslagen=True,
                                       vyer=("oversikt",))
    await p.kor()  # ihopslagen -> hos kunden
    assert (await p.varv(a["id"]))[-1]["lage"] == "hos_kunden"
    return a


@pytest.mark.anyio
async def test_kraschen_kommer_igen_ger_ett_nytt_varv():
    p = KraschProv()
    a = await _hos_kunden(p)
    await p.s.andra_plattformsarende(a["id"], status="redo_att_testa", handelse={
        "typ": "fel", "synlig_for_kund": False, "aktor": "system", "meddelande": "Samma fel igen"})
    await p.kor()
    assert [v["lage"] for v in await p.varv(a["id"])] == ["nytt_varv", "underlag"]


@pytest.mark.anyio
async def test_sju_dagar_utan_att_kraschen_kommit_igen_ar_lost():
    p = KraschProv()
    a = await _hos_kunden(p)
    sedan = datetime.fromisoformat((await p.varv(a["id"]))[-1]["updated_at"])
    await p.kor(nu=sedan + timedelta(days=6))
    assert (await p.varv(a["id"]))[-1]["lage"] == "hos_kunden"
    await p.kor(nu=sedan + timedelta(days=7, minutes=1))
    assert [v["lage"] for v in await p.varv(a["id"])] == ["lost"]


@pytest.mark.anyio
async def test_en_paborjad_kraschrapport_drivs_vidare_nar_brytaren_slas_av():
    p = Prov()
    a = await krasch(p.s)
    await p.kor(settings=PA)
    v = (await p.varv(a["id"]))[0]
    assert v["lage"] == "underlag"
    await p.kor(settings=UTAN, nu=datetime.fromisoformat(v["updated_at"]) + timedelta(days=3))
    # Tidsgränsen gäller också med brytaren av: ett varv står aldrig kvar.
    assert (await p.varv(a["id"]))[0]["lage"] in ("kodar", "eskalerad")
    ny = await krasch(p.s, vag="/crm/ny")
    await p.kor(settings=UTAN)
    assert await p.varv(ny["id"]) == []


@pytest.mark.anyio
async def test_grinden_provar_mot_kunden_och_referensen_inte_mot_sparet():
    s = (await _lagret()).s
    a = await krasch(s)
    assert d._arendetext(a) == "exempel-ab\nref-123abc"
    from .test_dirigent import diff_for

    ren = diff_for("components/crm/app/OversiktVy.tsx", "const lista = kampanjer ?? []; // OversiktVy")
    assert not [b for b in d.las_grind()(ren, d._arendetext(a)) if b.regel == "kundens ord"]
    # Med hela ärendets text hade rättningen fällts för att den rör filen och funktionen i spåret.
    assert [b for b in d.las_grind()(ren, a["hande"]) if b.regel == "kundens ord"]


# -- Bara kraschrapporterna (planens första steg) --------------------------------------------------

BARA = SimpleNamespace(ka_pa=True, ka_kraschrapporter_pa=True, ka_bara_kraschrapporter=True)


def test_bara_kraschrapporter_ar_av_utan_ett_uttryckligt_ja():
    from app.config import Settings

    assert kr.bara_kraschrapporter(SimpleNamespace()) is False
    assert kr.bara_kraschrapporter(SimpleNamespace(ka_bara_kraschrapporter="1")) is False
    assert Settings.model_fields["ka_bara_kraschrapporter"].default is False
    assert Settings(ka_bara_kraschrapporter="true").ka_bara_kraschrapporter is True


@pytest.mark.anyio
async def test_med_bara_kraschrapporter_tas_inget_nytt_kundarende():
    p = Prov()
    pagaende = await p.s.skapa_plattformsarende(dict(FALT))
    await p.kor(settings=UTAN)
    assert (await p.varv(pagaende["id"]))[0]["lage"] == "underlag"
    ny = await p.s.skapa_plattformsarende(dict(FALT))
    a = await krasch(p.s)
    await p.kor(settings=BARA)
    assert await p.varv(ny["id"]) == []
    assert (await p.varv(a["id"]))[0]["lage"] == "underlag"
    # Kundärendet som redan hade ett varv drivs vidare.
    assert (await p.varv(pagaende["id"]))[0]["lage"] == "kodar"


@pytest.mark.anyio
async def test_en_paborjad_backendkrasch_drivs_vidare_nar_backendsparet_slas_av():
    p = Prov()
    a = await krasch(p.s, kalla="api", vag="/api/leads/queue")
    await p.kor(settings=SimpleNamespace(ka_pa=True, ka_kraschrapporter_pa=True, ka_backend_pa=True))
    v = (await p.varv(a["id"]))[0]
    assert v["lage"] == "underlag" and v["bedomning"]["spar"] == ["backend"]
    await p.kor(settings=PA)
    # Underlaget skrivs med backendspåret av: kategorin backend går då till en människa.
    v = (await p.varv(a["id"]))[0]
    assert v["lage"] == "eskalerad" and v["eskalering"] == "kraver_backenden"


# -- Granskningens tillägg -------------------------------------------------------------------------


@pytest.mark.anyio
async def test_demoforfragan_och_stoppat_utskick_provas_aven_om_identiteten_andras(monkeypatch):
    """Spärrarna står kvar för sig: släpper felrapporteringens identitet in fel ärende, tas det ändå inte."""
    s = (await _lagret()).s
    monkeypatch.setattr(kr, "ar_kraschrapport", lambda arende: True)
    for rapportor in (DEMORAPPORTOR, STOPPRAPPORTOR):
        a = await s.skapa_plattformsarende(systemfalt(rapportor), aktor="system", synlig_for_kund=False)
        assert not kr.far_tas(a, backend_pa=True)


@pytest.mark.anyio
async def test_dirigenten_tar_kraschrapporterna_i_regelns_ordning():
    """Med taket nått avgör ordningen vilka som tas: flest gånger först, sedan den äldsta."""
    p = Prov()
    a, b, c, dd = [await krasch(p.s, vag=f"/crm/{n}") for n in ("a", "b", "c", "d")]
    for i, x in enumerate((a, b, c, dd)):
        p.s._plattformsarenden()[x["id"]]["created_at"] = (NU - timedelta(days=4 - i)).isoformat()
    for _ in range(2):
        await p.s.andra_plattformsarende(c["id"], status="mottagen", handelse={
            "typ": "fel", "synlig_for_kund": False, "aktor": "system", "meddelande": "Samma fel igen"})
    await p.kor(settings=PA)
    assert [bool(await p.varv(x["id"])) for x in (a, b, c, dd)] == [True, True, True, False]


@pytest.mark.anyio
async def test_systemets_ovriga_arenden_tranger_inte_ut_kraschrapporten():
    """Många öppna systemärenden (stoppade utskick) får inte skjuta kraschrapporten ur fönstret."""
    p = Prov()
    a = await krasch(p.s)
    p.s._plattformsarenden()[a["id"]]["created_at"] = (NU - timedelta(days=1)).isoformat()
    for _ in range(201):
        await p.s.skapa_plattformsarende(systemfalt(STOPPRAPPORTOR), aktor="system", synlig_for_kund=False)
    await p.kor(settings=PA)
    assert (await p.varv(a["id"]))[0]["lage"] == "underlag"
