"""Människans väg utan skrivarbete (planen 2026-12-13, uppgift 6.4).

Protokollet (uppgift 6.3, `ka_lardomar`) har fältet `manniskans_vag`. Det fylls av sig självt ur
två källor, och ingen människa skriver det:

* **Git.** Commits på development vars meddelande bär ärendenumret läses genom GitHub-motparten
  (`GitHub.commits_med_numret`) när ärendet nått ett läge där människans arbete är gjort
  (`manniskans_vag.KLARA_STATUSAR`), en gång per sådant läge. Dirigentens runda gör det.
* **Sessionen.** Skillen `sessionsgenomgang` i agenternas stack läser sessionens transkript när
  sessionen avslutas och skickar en sammanfattning i koder och filnamn till adminens väg
  `POST /api/admin/ka/manniskans-vag`. Mottagaren prövar formen strikt och läser git samtidigt.

Inga kundord: bara commitens hash, slag och område, filnamn, vyer, koder och tal. Commitens
meddelande lämnar aldrig minnet. Allt bakom brytaren `KA_MANNISKANS_VAG_PA`, av som standard.

Påhittade ärenden, minneslagringen och den påhittade GitHub-motparten. GitHubs riktiga API
prövas bara med ersatta http-anrop.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import httpx
import pytest

from app.ka import dirigent as d
from app.ka import lardomar, manniskans_vag as mv
from app.ka.motparter import Commit, GitHubHttp, bar_numret
from app.ka.pahittade import pahittade
from app.storage.memory import MemoryStorage
from tests.ka.test_dirigent import FALT, NU

PA = SimpleNamespace(ka_pa=True, ka_manniskans_vag_pa=True)
AV = SimpleNamespace(ka_pa=True, ka_manniskans_vag_pa=False)

SHA_1 = "1" * 40
SHA_2 = "2" * 40
SHA_3 = "3" * 40
#: Ord ur commitmeddelandena som aldrig får stå i protokollet.
MEDDELANDETS_ORD = ("kampanjen", "sparas", "igen", "Hemlig")


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _overtaget(s: MemoryStorage) -> tuple[dict, dict]:
    """Ett ärende vars första varv eskalerades: en människa tog över, protokollet finns."""
    a = await s.skapa_plattformsarende(dict(FALT))
    v = await s.skapa_ka_varv(a["id"], varv=1)
    await s.andra_ka_varv(v["id"], falt={"lage": "eskalerad", "eskalering": "granskartaket"})
    return await s.hamta_plattformsarende(a["id"]), v


async def _status(s: MemoryStorage, a: dict, status: str) -> None:
    await s.andra_plattformsarende(a["id"], status=status,
                                   handelse={"typ": "status", "meddelande": None, "aktor": "plattformsadmin"})


async def _vagen(s: MemoryStorage, a: dict) -> dict | None:
    [p] = await s.list_ka_lardomar(arende_ids=[a["id"]])
    return p["manniskans_vag"]


def _manniskans_commits(nummer: str) -> list[Commit]:
    return [
        Commit(SHA_1, f"fix(crm): kampanjen sparas igen ({nummer})\n\nHemlig brödtext.",
               filer=("components/crm/app/OversiktVy.tsx", "lib/crm/kampanj.ts"), i_main=False),
        Commit(SHA_2, "feat(leads): något annat (F-ZZZZ)", filer=("app/leads/x.py",)),
        Commit(SHA_3, f"test(crm): provet för {nummer}", filer=("lib/crm/kampanj.test.ts",)),
    ]


# -- Planens prov --------------------------------------------------------------------------------


@pytest.mark.anyio
async def test_ett_arende_rattat_for_hand_far_sin_vag_ifylld_utan_att_nagon_skrivit_den():
    s, m = MemoryStorage(), pahittade()
    a, _ = await _overtaget(s)
    assert await _vagen(s, a) is None
    # Människan rättar för hand: två commits bär ärendenumret, en annan gör det inte.
    m.github.commits = _manniskans_commits(a["nummer"])
    await _status(s, a, "i_development")

    logg = await d.kor(s, m, settings=PA, nu=NU)

    vag = await _vagen(s, a)
    assert [c["sha"] for c in vag["commits"]] == [SHA_1, SHA_3]
    assert [(c["slag"], c["omrade"]) for c in vag["commits"]] == [("fix", "crm"), ("test", "crm")]
    assert vag["filer"] == ["components/crm/app/OversiktVy.tsx", "lib/crm/kampanj.ts", "lib/crm/kampanj.test.ts"]
    # Vyerna ur samma tabell som dirigentens (`motparter.vyer_for_filer`): en okänd fil ger "okand".
    assert vag["vyer"] == ["oversikt", "okand"]
    assert vag["i_main"] is False and vag["git_vid"] == "i_development" and vag["kalla"] == ["git"]
    assert any(a["nummer"] in rad and "människans väg" in rad for rad in logg)
    # Inga ord ur commitmeddelandet, och protokollets villkor håller.
    text = json.dumps(vag, ensure_ascii=False)
    assert not any(ord_ in text for ord_ in MEDDELANDETS_ORD)
    lardomar.kontrollera_falt({"manniskans_vag": vag})
    # Läsningen gick från ärendets början.
    assert m.github.lasta_commits == [(a["nummer"], mv.tid(a["created_at"]))]


@pytest.mark.anyio
async def test_vagen_lases_om_en_gang_nar_arendet_nar_main_och_sedan_inte_igen():
    s, m = MemoryStorage(), pahittade()
    a, _ = await _overtaget(s)
    m.github.commits = _manniskans_commits(a["nummer"])
    await _status(s, a, "i_development")
    await d.kor(s, m, settings=PA, nu=NU)
    await d.kor(s, m, settings=PA, nu=NU + timedelta(minutes=1))
    assert len(m.github.lasta_commits) == 1  # samma läge: ingen ny läsning
    # Rättningen når main.
    m.github.commits = [Commit(c.sha, c.meddelande, c.filer, i_main=True) for c in m.github.commits]
    await _status(s, a, "i_main")
    await d.kor(s, m, settings=PA, nu=NU + timedelta(minutes=2))
    await d.kor(s, m, settings=PA, nu=NU + timedelta(minutes=3))
    assert len(m.github.lasta_commits) == 2
    vag = await _vagen(s, a)
    assert vag["i_main"] is True and all(c["i_main"] for c in vag["commits"]) and vag["git_vid"] == "i_main"


@pytest.mark.anyio
async def test_utan_commits_star_vagen_tom_men_last_och_lases_inte_om():
    s, m = MemoryStorage(), pahittade()
    a, _ = await _overtaget(s)
    await _status(s, a, "stangd")
    await d.kor(s, m, settings=PA, nu=NU)
    await d.kor(s, m, settings=PA, nu=NU + timedelta(minutes=1))
    vag = await _vagen(s, a)
    assert vag["commits"] == [] and vag["filer"] == [] and vag["git_vid"] == "stangd"
    assert len(m.github.lasta_commits) == 1


# -- Brytaren och lägena -------------------------------------------------------------------------


@pytest.mark.anyio
@pytest.mark.parametrize("settings", [AV, SimpleNamespace(ka_pa=True), SimpleNamespace(ka_pa=False,
                                                                                         ka_manniskans_vag_pa=True)])
async def test_med_brytaren_av_las_ingenting(settings):
    s, m = MemoryStorage(), pahittade()
    a, _ = await _overtaget(s)
    m.github.commits = _manniskans_commits(a["nummer"])
    await _status(s, a, "i_main")
    await d.kor(s, m, settings=settings, nu=NU)
    assert m.github.lasta_commits == [] and await _vagen(s, a) is None


def test_brytaren_ar_av_som_standard():
    from app.config import Settings

    assert Settings.model_fields["ka_manniskans_vag_pa"].default is False
    assert mv.pa(SimpleNamespace()) is False and mv.pa(SimpleNamespace(ka_manniskans_vag_pa="true")) is False


@pytest.mark.anyio
@pytest.mark.parametrize("status", ["mottagen", "undersoks", "rattning_pagar", "behover_mer"])
async def test_medan_manniskan_arbetar_las_ingenting(status):
    s, m = MemoryStorage(), pahittade()
    a, _ = await _overtaget(s)
    m.github.commits = _manniskans_commits(a["nummer"])
    if status != "mottagen":
        await _status(s, a, status)
    await d.kor(s, m, settings=PA, nu=NU)
    assert m.github.lasta_commits == [] and await _vagen(s, a) is None


@pytest.mark.anyio
async def test_ett_arende_utan_protokoll_las_inte():
    """Kunden avslutade själv: ingen människa tog över, inget protokoll, ingen läsning."""
    s, m = MemoryStorage(), pahittade()
    a = await s.skapa_plattformsarende(dict(FALT))
    v = await s.skapa_ka_varv(a["id"], varv=1)
    await s.andra_ka_varv(v["id"], falt={"lage": "lost"})
    await _status(s, a, "i_main")
    m.github.commits = _manniskans_commits(a["nummer"])
    await d.kor(s, m, settings=PA, nu=NU)
    assert m.github.lasta_commits == []


@pytest.mark.anyio
async def test_vagen_hamnar_pa_det_senaste_overtagna_varvet():
    s, m = MemoryStorage(), pahittade()
    a, v1 = await _overtaget(s)
    v2 = await s.skapa_ka_varv(a["id"], varv=2)
    await s.andra_ka_varv(v2["id"], falt={"lage": "stoppad"})
    m.github.commits = _manniskans_commits(a["nummer"])
    await _status(s, a, "i_main")
    await d.kor(s, m, settings=PA, nu=NU)
    rader = {p["varv"]: p for p in await s.list_ka_lardomar(arende_ids=[a["id"]])}
    assert rader[1]["manniskans_vag"] is None and rader[2]["manniskans_vag"]["git_vid"] == "i_main"


@pytest.mark.anyio
async def test_en_runda_laser_hogst_git_per_runda_arenden():
    s, m = MemoryStorage(), pahittade()
    for _ in range(mv.GIT_PER_RUNDA + 2):
        a, _ = await _overtaget(s)
        await _status(s, a, "i_main")
    await d.kor(s, m, settings=PA, nu=NU)
    assert len(m.github.lasta_commits) == mv.GIT_PER_RUNDA
    await d.kor(s, m, settings=PA, nu=NU + timedelta(minutes=1))
    assert len(m.github.lasta_commits) == mv.GIT_PER_RUNDA + 2


@pytest.mark.anyio
async def test_ett_protokoll_vars_arende_trangts_ut_av_nyare_arenden_lases_anda():
    """Fler än 200 nyare kundärenden: protokollets ärende står inte i rundans lista men läses."""
    s, m = MemoryStorage(), pahittade()
    a, _ = await _overtaget(s)
    m.github.commits = _manniskans_commits(a["nummer"])
    await _status(s, a, "i_main")
    for _ in range(200):
        await s.skapa_plattformsarende(dict(FALT))
    assert a["id"] not in {x["id"] for x in await s.list_plattformsarenden(limit=200, kalla="kund")}
    await mv.fyll_ur_git(s, m.github, nu=NU)
    assert (await _vagen(s, a))["git_vid"] == "i_main"


@pytest.mark.anyio
async def test_ett_fel_hos_github_faller_aldrig_rundan_och_provas_igen():
    s, m = MemoryStorage(), pahittade()
    a, _ = await _overtaget(s)
    await _status(s, a, "i_main")

    async def faller(nummer, *, sedan):
        raise httpx.ConnectError("påhittat nätfel")

    riktig = m.github.commits_med_numret
    m.github.commits_med_numret = faller
    await d.kor(s, m, settings=PA, nu=NU)
    assert await _vagen(s, a) is None
    m.github.commits_med_numret = riktig
    await d.kor(s, m, settings=PA, nu=NU + timedelta(minutes=1))
    assert (await _vagen(s, a))["git_vid"] == "i_main"


# -- Formen: bara koder, tal och filnamn -----------------------------------------------------------


def test_commitens_slag_och_omrade_ar_koder_och_meddelandet_lamnar_aldrig_minnet():
    vag = mv.vag_ur_commits([
        Commit(SHA_1, "fix(crm)!: Knappen Spara i kampanjen Vårutskick", filer=("a.ts",)),
        Commit(SHA_2, "Merge pull request #12 from x/y", filer=("b.ts",)),
        Commit(SHA_3, "Fix(Inte En Kod): något", filer=()),
        Commit("inte-en-hash", "fix(crm): x", filer=("c.ts",)),
    ], status="i_main")
    assert vag["commits"] == [
        {"sha": SHA_1, "slag": "fix", "omrade": "crm", "antal_filer": 1, "i_main": False},
        {"sha": SHA_2, "antal_filer": 1, "i_main": False},
        {"sha": SHA_3, "antal_filer": 0, "i_main": False},
    ]
    assert "Knappen" not in json.dumps(vag) and "c.ts" not in vag["filer"]


def test_filnamn_i_fel_form_utelamnas_och_raknas():
    vag = mv.vag_ur_commits([Commit(SHA_1, "fix: x", filer=(
        "app/[id]/route.ts", "docs/Kunden Anna.md", "/abs/sokvag.ts", "../utanfor.ts", "ok_fil.py", "a" * 201,
    ))], status="i_main")
    assert vag["filer"] == ["app/[id]/route.ts", "ok_fil.py"]
    assert vag["utelamnade_filer"] == 4


def test_vagen_ryms_alltid_i_protokollets_tak():
    commits = [Commit(f"{i:040x}", "fix(crm): x", filer=tuple(f"components/crm/app/del{i}/fil{j}.tsx"
                                                                 for j in range(300)))
               for i in range(40)]
    vag = mv.vag_ur_commits(commits, status="i_main")
    ihop = mv.sla_ihop(None, git=vag, sessionen=mv.las_sessionen(_sessionen()))
    assert len(json.dumps(ihop, ensure_ascii=False).encode("utf-8")) <= lardomar.TAK_BYTE
    assert vag["avkortat"] is True and len(vag["commits"]) == mv.STORSTA_COMMITS
    lardomar.kontrollera_falt({"manniskans_vag": ihop})


def test_numret_ar_ett_eget_ord_i_meddelandet():
    assert bar_numret("fix(crm): sparas (F-AC3D)", "F-AC3D")
    assert bar_numret("F-AC3D: sparas", "F-AC3D")
    assert bar_numret("rättar F-AC3D och F-AC3E", "F-AC3E")
    assert not bar_numret("fix: F-AC3DX", "F-AC3D")
    assert not bar_numret("fix: XF-AC3D", "F-AC3D")
    assert not bar_numret("fix: F-AC3", "F-AC3D")
    assert not bar_numret("fix: något", "")


# -- Sessionen: mottagaren -----------------------------------------------------------------------


def _sessionen(**andra) -> dict:
    return {
        "forst_last": ["kundlage", "components/crm/app/OversiktVy.tsx"],
        "sant": ["behorighet_saknades"],
        "gjort": ["rattade_flodet", "prov_i_kundens_lage"],
        "filer_lasta": ["lib/crm/kampanj.ts"],
        "filer_andrade": ["lib/crm/kampanj.ts"],
        "kontroller": ["kundens_vy", "nytt_konto"],
        "spar": "rattning",
        "fall_eller_klass": "fall",
        "minuter": 42,
        "meddelanden": 7,
        **andra,
    }


@pytest.mark.parametrize("fel", [
    {"sant": ["Kunden sa att knappen var grå"]},
    {"gjort": ["Rättade"]},
    {"okant_falt": 1},
    {"filer_lasta": ["/Users/x/snipe-leads/lib/a.ts"]},
    {"filer_lasta": ["C:\\Users\\x\\a.ts"]},
    {"filer_lasta": ["~/a.ts"]},
    {"filer_andrade": ["../utanfor.ts"]},
    {"forst_last": ["en fil.ts"]},
    {"sant": ["kod"] * (mv.STORSTA_LISTA + 1)},
    {"sant": [{"djupt": "nej"}]},
    {"spar": ["rattning"]},
    {"fall_eller_klass": "kanske"},
    {"minuter": True},
    {"minuter": -1},
    {"minuter": "42"},
])
def test_sessionen_nekas_i_fel_form(fel):
    with pytest.raises(ValueError):
        mv.las_sessionen(_sessionen(**fel))


def test_sessionen_nekas_om_den_inte_ar_ett_objekt():
    for fel in (None, [], "text", 5):
        with pytest.raises(ValueError):
            mv.las_sessionen(fel)


def test_sessionen_far_utelamna_falt():
    assert mv.las_sessionen({"sant": ["behorighet_saknades"]}) == {"sant": ["behorighet_saknades"]}


@pytest.mark.anyio
async def test_mottagaren_lagger_sessionen_bredvid_git_och_git_raderar_den_aldrig():
    s, m = MemoryStorage(), pahittade()
    a, _ = await _overtaget(s)
    m.github.commits = _manniskans_commits(a["nummer"])
    await _status(s, a, "i_development")
    rad = await mv.ta_emot_sessionen(s, m.github, nummer=a["nummer"], sammanfattning=_sessionen(), nu=NU)
    assert rad["manniskans_vag"]["sessionen"]["spar"] == "rattning"
    assert rad["manniskans_vag"]["kalla"] == ["git", "sessionen"]
    assert [c["sha"] for c in rad["manniskans_vag"]["commits"]] == [SHA_1, SHA_3]
    # Ärendet når main: rundan läser git igen, och sessionen står kvar.
    await _status(s, a, "i_main")
    await d.kor(s, m, settings=PA, nu=NU + timedelta(minutes=1))
    vag = await _vagen(s, a)
    assert vag["sessionen"] == _sessionen() and vag["git_vid"] == "i_main"


@pytest.mark.anyio
async def test_mottagaren_utan_github_sparar_sessionen_och_rundan_laser_git_sedan():
    s, m = MemoryStorage(), pahittade()
    a, _ = await _overtaget(s)
    m.github.commits = _manniskans_commits(a["nummer"])
    rad = await mv.ta_emot_sessionen(s, None, nummer=a["nummer"], sammanfattning=_sessionen(), nu=NU)
    assert rad["manniskans_vag"] == {"kalla": ["sessionen"], "sessionen": _sessionen()}
    await _status(s, a, "stangd")
    await d.kor(s, m, settings=PA, nu=NU)
    assert (await _vagen(s, a))["kalla"] == ["git", "sessionen"]


@pytest.mark.anyio
async def test_mottagaren_sparar_sessionen_aven_nar_github_faller():
    s, m = MemoryStorage(), pahittade()
    a, _ = await _overtaget(s)

    async def faller(nummer, *, sedan):
        raise httpx.ConnectError("påhittat nätfel")

    m.github.commits_med_numret = faller
    rad = await mv.ta_emot_sessionen(s, m.github, nummer=a["nummer"], sammanfattning=_sessionen(), nu=NU)
    assert rad["manniskans_vag"]["kalla"] == ["sessionen"]


@pytest.mark.anyio
async def test_mottagaren_svarar_none_for_ett_arende_utan_protokoll_och_nekar_fel_nummer():
    s = MemoryStorage()
    a = await s.skapa_plattformsarende(dict(FALT))
    assert await mv.ta_emot_sessionen(s, None, nummer=a["nummer"], sammanfattning=_sessionen(), nu=NU) is None
    assert await mv.ta_emot_sessionen(s, None, nummer="F-ZZZZ", sammanfattning=_sessionen(), nu=NU) is None
    for fel in ("f-abcd", "F-AB CD", "", "F-" + "A" * 20):
        with pytest.raises(ValueError):
            await mv.ta_emot_sessionen(s, None, nummer=fel, sammanfattning=_sessionen(), nu=NU)


# -- Adminens väg --------------------------------------------------------------------------------


@pytest.mark.anyio
async def test_adminens_vag_tar_emot_sessionen_bakom_brytaren_och_master_nyckeln(monkeypatch):
    from tests.api.test_plattformsarenden import MASTER, _klient

    from app.config import get_settings
    from app.main import app

    vag = "/api/admin/ka/manniskans-vag"
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            s = app.state.storage
            a, _ = await _overtaget(s)
            kropp = {"nummer": a["nummer"], "sessionen": _sessionen()}
            # Brytaren av: vägen finns inte.
            assert (await c.post(vag, headers=MASTER, json=kropp)).status_code == 404
            monkeypatch.setattr(get_settings(), "ka_manniskans_vag_pa", True)
            assert (await c.post(vag, json=kropp)).status_code in (401, 403)
            svar = await c.post(vag, headers=MASTER, json=kropp)
            assert svar.status_code == 200, svar.text
            assert svar.json() == {"nummer": a["nummer"], "varv": 1,
                                   "manniskans_vag": {"kalla": ["sessionen"], "sessionen": _sessionen()}}
            assert (await _vagen(s, a))["sessionen"] == _sessionen()
            # Fel form, ett okänt fält i kroppen, och ett ärende utan protokoll.
            fel = await c.post(vag, headers=MASTER, json={"nummer": a["nummer"],
                                                           "sessionen": _sessionen(sant=["fri text här"])})
            assert fel.status_code == 422 and "fri text" not in fel.text
            assert (await c.post(vag, headers=MASTER, json={**kropp, "x": 1})).status_code == 422
            assert (await c.post(vag, headers=MASTER, json={**kropp, "nummer": "F-ZZZZ"})).status_code == 404


# -- GitHubs riktiga API, med ersatta http-anrop ------------------------------------------------------


@pytest.mark.anyio
async def test_github_las_commits_pa_development_med_numret_filerna_och_main():
    anrop: list[httpx.Request] = []
    sida_1 = [{"sha": f"{i:040x}", "commit": {"message": "chore: annat"}} for i in range(99)] + [
        {"sha": SHA_1, "commit": {"message": "fix(crm): kampanjen sparas (F-AC3D)"}}]
    sida_2 = [{"sha": SHA_2, "commit": {"message": "fix: F-AC3DX är ett annat"}},
              {"sha": SHA_3, "commit": {"message": "test(crm): F-AC3D"}}]

    def svara(req: httpx.Request) -> httpx.Response:
        anrop.append(req)
        vag = req.url.path
        if vag == "/repos/agare/repo/commits":
            return httpx.Response(200, json=sida_1 if req.url.params["page"] == "1" else sida_2)
        if vag.startswith("/repos/agare/repo/commits/"):
            sha = vag.rsplit("/", 1)[1]
            return httpx.Response(200, json={"sha": sha, "files": [{"filename": f"fil_{sha[0]}.ts"}]})
        if vag.startswith("/repos/agare/repo/compare/main..."):
            sha = vag.rsplit("...", 1)[1]
            return httpx.Response(200, json={"status": "behind" if sha == SHA_1 else "ahead"})
        return httpx.Response(404)

    gh = GitHubHttp(repo="agare/repo", nyckel="x", transport=httpx.MockTransport(svara))
    commits = await gh.commits_med_numret("F-AC3D", sedan=datetime(2026, 12, 1, 9, 30, tzinfo=timezone.utc))
    assert [(c.sha, c.filer, c.i_main) for c in commits] == [
        (SHA_1, ("fil_1.ts",), True), (SHA_3, ("fil_3.ts",), False)]
    listor = [r for r in anrop if r.url.path == "/repos/agare/repo/commits"]
    assert [r.url.params["page"] for r in listor] == ["1", "2"]
    assert all(r.method == "GET" for r in anrop)
    assert listor[0].url.params["sha"] == "development"
    assert listor[0].url.params["since"] == "2026-12-01T09:30:00Z"
    with pytest.raises(ValueError):
        await gh.commits_med_numret("F-AC3D/../x", sedan=NU)
