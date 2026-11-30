"""scripts/snajps_egna_kunder.py — hjälpens kund och Snajps kunskapsbaser i en miljö, genom appens API.

Handoffen 2026-11-30 § 2.1 steg 1 och 2 utan ett skal i tjänsten och utan en egen databasanslutning.
Här hålls att kunden skapas utan avtalsgrind, att basen fylls av samma synk som uppstarten kör, att
artiklarna om Snajp CRM kan hållas utanför en miljö vars kod inte väljer efter gränssnitt, att
ingenting ändras utan --apply, att nyckeln sätts på web först i ett eget steg, och att ingen nyckel
skrivs ut.

    python -m pytest tests/test_snajps_egna_kunder.py
"""

from __future__ import annotations

import io
import json
import sys
import urllib.error
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import snajps_egna_kunder as sek  # noqa: E402

MASTER = "masternyckel-exempel-0000"
SNAJPNYCKEL = "snajp_live_exempel_snajp_0000"
API = "https://api.exempel.test"


class _Svar(io.BytesIO):
    def __init__(self, status: int, kropp: dict) -> None:
        super().__init__(json.dumps(kropp).encode())
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


class _Backend:
    """Appens API i minnet: /api/keys, /api/kb, /api/chat och /api/jobs."""

    def __init__(self) -> None:
        self.kb: dict[str, list[dict]] = {SNAJPNYCKEL: []}
        self.skapade: list[dict] = []
        self.fragor: list[dict] = []
        self.anrop: list[tuple[str, str]] = []
        self.avtal_pa = False
        self.fall_post_efter: int | None = None
        self.jobb = {"status": "completed", "result": {
            "reply": "Gå till Leads och tryck Kör Iris.", "escalated": False, "sprak": "sv", "category": "teknisk_support",
            "kb_sources": [{"title": "Så kör du Iris", "similarity": 0.4}, {"title": "Uppföljningar", "similarity": 0.1}],
        }}
        self._lopnummer = 0

    def lagg(self, nyckel: str, title: str, content: str, category: str = "ovrigt") -> None:
        self._lopnummer += 1
        self.kb[nyckel].append({"id": f"id-{self._lopnummer:04d}", "title": title, "content": content,
                                "category": category, "created_at": f"2026-11-30T10:00:{self._lopnummer % 60:02d}"})

    def __call__(self, req, timeout=None):
        metod, vag = req.get_method(), req.full_url.replace(API, "")
        nyckel = req.get_header("X-api-key")
        kropp = json.loads(req.data) if req.data else None
        self.anrop.append((metod, vag))
        if vag == "/api/keys":
            assert nyckel == MASTER, "kunden skapas bara med masternyckeln"
            self.skapade.append(kropp)
            ny = f"snajp_live_exempel_hjalp_{len(self.skapade):04d}"
            self.kb.setdefault(ny, [])
            return _Svar(201, {"api_key": ny, "tenant_slug": kropp["slug"], "kraver_avtal": self.avtal_pa})
        if nyckel not in self.kb:
            raise urllib.error.HTTPError(req.full_url, 401, "Nej", {}, io.BytesIO(b"{}"))
        rader = self.kb[nyckel]
        if vag == "/api/kb" and metod == "GET":
            return _Svar(200, {"articles": list(rader)})
        if vag == "/api/kb" and metod == "POST":
            if self.fall_post_efter is not None:
                if self.fall_post_efter == 0:
                    raise urllib.error.HTTPError(req.full_url, 500, "Fel", {}, io.BytesIO(b"hemlig felkropp"))
                self.fall_post_efter -= 1
            for a in kropp["articles"]:
                self.lagg(nyckel, a["title"], a["content"], a["category"])
            return _Svar(201, {"created": rader[-len(kropp["articles"]):]})
        if vag.startswith("/api/kb/") and metod == "DELETE":
            kvar = [r for r in rader if r["id"] != vag.rsplit("/", 1)[1]]
            if len(kvar) == len(rader):
                raise urllib.error.HTTPError(req.full_url, 404, "Saknas", {}, io.BytesIO(b"{}"))
            self.kb[nyckel] = kvar
            return _Svar(200, {})
        if vag == "/api/chat":
            self.fragor.append(kropp)
            return _Svar(202, {"job_id": "jobb-1", "status": "processing"})
        if vag.startswith("/api/jobs/"):
            return _Svar(200, self.jobb)
        raise AssertionError(f"oväntat anrop: {metod} {vag}")


@pytest.fixture
def miljo(monkeypatch):
    """En .env.deploy i minnet och appens API i minnet. Inget nät, ingen fil."""
    backend = _Backend()
    store = {"RAILWAY_MAIN_API_URL": API, "RAILWAY_MAIN_MASTER_API_KEY": MASTER, "RAILWAY_MAIN_KEY_SNAJP": SNAJPNYCKEL,
             "RAILWAY_DEVELOPMENT_API_URL": API, "RAILWAY_DEVELOPMENT_MASTER_API_KEY": MASTER}
    monkeypatch.setattr(sek.urllib.request, "urlopen", backend)
    monkeypatch.setattr(sek.rp, "env_read", lambda: dict(store))
    monkeypatch.setattr(sek, "_spara", lambda namn, varde: store.__setitem__(namn, varde))
    monkeypatch.setattr(sek.time, "sleep", lambda _s: None)
    backend.store = store
    return backend


def _skrivningar(backend) -> list[tuple[str, str]]:
    return [a for a in backend.anrop if a[0] != "GET"]


def _hjalpnyckel(backend) -> str:
    return backend.store["RAILWAY_MAIN_KEY_SNAJP_HJALP"]


def test_utan_apply_andras_ingenting(miljo, capsys):
    assert sek.main(["bas", "--kund", "hjalp", "--env", "main", "--bara-klassisk"]) == 0
    assert miljo.anrop == [] and "RAILWAY_MAIN_KEY_SNAJP_HJALP" not in miljo.store
    ut = capsys.readouterr().out
    assert "skapas utan avtalsgrind" in ut and "TORRKÖRNING" in ut


def test_hjalpens_kund_skapas_utan_avtalsgrind_och_basen_fylls(miljo, capsys):
    assert sek.main(["bas", "--kund", "hjalp", "--env", "main", "--bara-klassisk", "--apply"]) == 0
    assert miljo.skapade == [{"tenant_name": "Snajp Hjälp", "slug": "snajp-hjalp", "kraver_avtal": False}]
    nyckel = _hjalpnyckel(miljo)
    rubriker = [r["title"] for r in miljo.kb[nyckel]]
    vantat = sek.snajp_hjalp.artiklar_for((sek.snajp_hjalp.KLASSISK,))
    assert sorted(rubriker) == sorted(a["title"] for a in vantat)
    # Miljöns kod väljer inte efter gränssnitt än: inga artiklar om Snajp CRM, annars visas de för alla.
    assert not [r for r in rubriker if r.startswith("Snajp CRM")] and "Så kör du Iris" in rubriker
    ut = capsys.readouterr().out
    assert "ALLA filens finns" in ut and nyckel not in ut and MASTER not in ut

    # En andra körning utfärdar ingen ny nyckel och ändrar ingenting.
    fore = len(miljo.anrop)
    assert sek.main(["bas", "--kund", "hjalp", "--env", "main", "--bara-klassisk", "--apply"]) == 0
    assert len(miljo.skapade) == 1 and _skrivningar(miljo)[len(_skrivningar(miljo)):] == []
    assert all(a[0] == "GET" for a in miljo.anrop[fore:])
    assert "Nya: 0, bytta: 0, borttagna: 0" in capsys.readouterr().out

    # Hela filen läggs till senare, utan att röra det som ligger där.
    assert sek.main(["bas", "--kund", "hjalp", "--env", "main", "--apply"]) == 0
    assert len(miljo.kb[nyckel]) == len(sek.snajp_hjalp.KB_ARTICLES)


def test_en_kund_som_redan_har_avtalsgrinden_pa_stoppar(miljo, capsys):
    """create_tenant är en upsert som aldrig rör en befintlig kunds flagga. Med grinden på svarar agenten 403."""
    miljo.avtal_pa = True
    assert sek.main(["bas", "--kund", "hjalp", "--env", "main", "--apply"]) == 2
    assert "RAILWAY_MAIN_KEY_SNAJP_HJALP" not in miljo.store
    assert [a for a in miljo.anrop if a[1].startswith("/api/kb")] == []
    assert "avtalsgrinden på" in capsys.readouterr().out


def test_hjalpens_kund_skapas_bara_i_main(miljo, capsys):
    assert sek.main(["bas", "--kund", "hjalp", "--env", "development", "--apply"]) == 2
    assert miljo.anrop == [] and "Antons regel" in capsys.readouterr().out
    assert sek.main(["bas", "--kund", "hjalp", "--env", "development", "--apply", "--skapa-utanfor-main"]) == 0


def test_den_publika_basen_foljer_filen(miljo, capsys):
    filen = sek.snajp_kb.KB_ARTICLES
    for a in filen[2:]:
        miljo.lagg(SNAJPNYCKEL, a["title"], a["content"], a["category"])
    miljo.lagg(SNAJPNYCKEL, filen[0]["title"], "Gammal text med ett pris på 4 995 kr.", filen[0]["category"])
    miljo.lagg(SNAJPNYCKEL, "Egen anteckning", "Lagd för hand.")
    forlegad = sek.snajp_kb.FORLEGADE_RUBRIKER[0]
    miljo.lagg(SNAJPNYCKEL, forlegad, "Omdöpt artikel.")

    assert sek.main(["bas", "--kund", "snajp", "--env", "main"]) == 0
    assert _skrivningar(miljo) == [], "torrkörningen skrev"
    ut = capsys.readouterr().out
    assert f"läggs in: {filen[0]['title']}" in ut and f"läggs in: {filen[1]['title']}" in ut
    assert f"tas bort: {forlegad}" in ut and "Egen anteckning" not in ut and "Nya: 1, bytta: 1, borttagna: 1" in ut

    assert sek.main(["bas", "--kund", "snajp", "--env", "main", "--apply"]) == 0
    rader = {r["title"]: r for r in miljo.kb[SNAJPNYCKEL]}
    assert set(rader) == {a["title"] for a in filen} | {"Egen anteckning"}
    assert rader[filen[0]["title"]]["content"] == filen[0]["content"]
    # Den nya texten lades in INNAN den gamla raden togs bort: artikeln saknades aldrig.
    skrev = _skrivningar(miljo)
    assert skrev.index(("POST", "/api/kb")) < next(i for i, a in enumerate(skrev) if a[0] == "DELETE" and a != skrev[0])


def test_den_publika_basen_kan_fyllas_ur_en_annan_grens_fil(miljo, monkeypatch, capsys):
    """Det som inte är granskat och mergat ska inte nå produktionen: basen fylls då ur grenen main."""
    granskad = (
        'FORLEGADE_RUBRIKER = ("Gammal rubrik",)\n'
        'KB_ARTICLES = [{"title": "Om Snajp", "category": "ovrigt", "content": "Texten som den står på main."}]\n'
    )

    def git(kommando, **_):
        assert kommando[-2:] == ["show", "origin/main:snajp-support/app/tenants/snajp_kb.py"]
        return type("K", (), {"returncode": 0, "stdout": granskad})()

    monkeypatch.setattr(sek.subprocess, "run", git)
    miljo.lagg(SNAJPNYCKEL, "Gammal rubrik", "Ska bort.")
    assert sek.main(["bas", "--kund", "snajp", "--env", "main", "--fran-gren", "origin/main", "--apply"]) == 0
    assert [(r["title"], r["content"]) for r in miljo.kb[SNAJPNYCKEL]] == [("Om Snajp", "Texten som den står på main.")]
    assert "som de står på origin/main" in capsys.readouterr().out

    # Hjälpens artiklar läses bara ur arbetskopian, och en gren som inte finns stoppar.
    assert sek.main(["bas", "--kund", "hjalp", "--env", "main", "--fran-gren", "origin/main", "--apply"]) == 2
    monkeypatch.setattr(sek.subprocess, "run", lambda *_a, **_k: type("K", (), {"returncode": 128, "stdout": ""})())
    assert sek.main(["bas", "--kund", "snajp", "--env", "main", "--fran-gren", "finns-inte"]) == 2


def test_utan_kundens_nyckel_gors_inget(miljo, capsys):
    del miljo.store["RAILWAY_MAIN_KEY_SNAJP"]
    assert sek.main(["bas", "--kund", "snajp", "--env", "main", "--apply"]) == 2
    assert miljo.anrop == [] and "RAILWAY_MAIN_KEY_SNAJP saknas" in capsys.readouterr().out


def test_ett_fel_mitt_i_stoppar_och_felkroppen_skrivs_inte_ut(miljo, capsys):
    miljo.fall_post_efter = 2
    assert sek.main(["bas", "--kund", "snajp", "--env", "main", "--apply"]) == 2
    ut = capsys.readouterr().out
    assert "POST /api/kb svarade 500" in ut and "hemlig felkropp" not in ut and SNAJPNYCKEL not in ut
    assert len(miljo.kb[SNAJPNYCKEL]) == 2
    # Körs den om fortsätter den där den stannade.
    miljo.fall_post_efter = None
    assert sek.main(["bas", "--kund", "snajp", "--env", "main", "--apply"]) == 0
    assert len(miljo.kb[SNAJPNYCKEL]) == len(sek.snajp_kb.KB_ARTICLES)


def test_provfragan_ar_testmarkt_och_bar_sidan(miljo, capsys):
    sek.main(["bas", "--kund", "hjalp", "--env", "main", "--apply"])
    capsys.readouterr()
    assert sek.main(["fraga", "--kund", "hjalp", "--env", "main", "Hur kör jag Iris?", "--sida", "/crm/iris"]) == 0
    fraga = miljo.fragor[0]
    assert fraga["is_test"] is True and fraga["sida"] == "/crm/iris" and fraga["message"] == "Hur kör jag Iris?"
    assert fraga["customer_email"].endswith("@kund.snajp.se")
    ut = capsys.readouterr().out
    assert "Gå till Leads och tryck Kör Iris." in ut and _hjalpnyckel(miljo) not in ut
    # Det som förklarar svaret står med: språket, kategorin och artiklarna sökningen gav agenten.
    assert "språk: sv  kategori: teknisk_support" in ut and "artiklar agenten fick: Så kör du Iris | Uppföljningar" in ut

    miljo.jobb = {"status": "failed", "error": "Tidsgränsen gick ut.", "result": None}
    assert sek.main(["fraga", "--kund", "hjalp", "--env", "main", "Hur kör jag Iris?"]) == 1
    assert "failed" in capsys.readouterr().out


def test_nyckeln_satts_pa_web_forst_i_ett_eget_steg(miljo, monkeypatch, capsys):
    satta: list[dict] = []
    startade: list[tuple[str, str]] = []
    monkeypatch.setattr(sek.rp, "state", lambda: {"x": 1})
    monkeypatch.setattr(sek.rp, "envs_by_name", lambda _p: {"main": "miljo-main"})
    monkeypatch.setattr(sek.rp, "services_by_name", lambda _p: {"web": {"id": "tjanst-web"}})
    monkeypatch.setattr(sek.rp, "read_vars", lambda _s, _e: {"AUTH_SECRET": "x"})
    monkeypatch.setattr(sek.rp, "set_vars", lambda s, e, v: satta.append({"tjanst": s, "miljo": e, **v}))
    monkeypatch.setattr(sek.rp, "deploy", lambda s, e: startade.append((s, e)))

    # Utan kund och nyckel finns inget att sätta.
    assert sek.main(["web", "--env", "main", "--apply"]) == 2 and satta == []

    sek.main(["bas", "--kund", "hjalp", "--env", "main", "--apply"])
    assert satta == [] and startade == [], "basen satte nyckeln på web"
    capsys.readouterr()
    assert sek.main(["web", "--env", "main"]) == 0
    assert satta == [] and "TORRKÖRNING" in capsys.readouterr().out
    assert sek.main(["web", "--env", "main", "--apply"]) == 0
    nyckel = _hjalpnyckel(miljo)
    assert satta == [{"tjanst": "tjanst-web", "miljo": "miljo-main", "SNAJP_KEY_SNAJP_HJALP": nyckel}]
    assert startade == [("tjanst-web", "miljo-main")]
    assert nyckel not in capsys.readouterr().out
