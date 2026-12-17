"""INV-GRANSK-003 — Biljetten och sessionen står aldrig i en adress, en logg eller ett fel,
och granskarsessionen blir aldrig en inloggning eller en adminsession.

Granskarsessionen (den autonoma supportagenten, uppgift 2.1) bär nycklar som ger läsning
hos en kund. De ska därför bara finnas i ett huvud och i en httpOnly-kaka:

1. **Adressen.** Inlösningen läser biljetten ur ett huvud, i webben (`Authorization`) och i
   backenden (`X-Snajp-Biljett`), aldrig ur frågesträngen. Sessionen slås upp med nyckeln i
   `X-API-Key`. En adress hamnar i åtkomstloggar, historik och Referer.
2. **Loggen och felet.** Modulerna loggar aldrig nycklarna, felen har fasta texter, och
   lagret lämnar aldrig ut summorna. En biljett som skickas i adressen godtas inte och
   upprepas inte i svaret.
3. **Inloggningen och adminsidorna.** Granskarens läge tas i `requireSnajpTenant` bara när
   ingen inloggning finns, adminsidornas grind frågar sessionen och plattformsadmin först,
   och i backenden svarar adminvägarna 403 på sessionsnyckeln.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "snajp-support"))

from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.granskare import session as gs  # noqa: E402
from app.main import app  # noqa: E402

ARBETSYTA = "00000000-0000-4000-8000-0000000000aa"


def _las(*delar: str) -> str:
    return ROOT.joinpath(*delar).read_text(encoding="utf-8")


def _utan_ts_kommentarer(kalla: str) -> str:
    kalla = re.sub(r"/\*.*?\*/", "", kalla, flags=re.DOTALL)
    return re.sub(r"(^|[^:\"'])//[^\n]*", r"\1", kalla)


@pytest.fixture
def anyio_backend():
    return "asyncio"


def test_biljetten_lases_bara_ur_ett_huvud():
    backend = _las("snajp-support", "app", "api", "granskare.py")
    assert "x_snajp_biljett: str | None = Header(default=None)" in backend
    assert "Query(" not in backend and "query_params" not in backend
    webb = _utan_ts_kommentarer(_las("app", "api", "granskare", "session", "route.ts"))
    assert 'biljettUrHuvud(request.headers.get("authorization"))' in webb
    assert not re.search(r"searchParams|nextUrl\.search|request\.url\b", webb)
    vy = _utan_ts_kommentarer(_las("lib", "vy.ts"))
    assert 'headers: { "X-API-Key": nyckel }' in vy
    assert "granskare/session?" not in vy and "inlos?" not in webb


def test_ingen_logg_och_inget_fel_bar_nycklarna():
    for fil in (("snajp-support", "app", "granskare", "session.py"), ("snajp-support", "app", "api", "granskare.py")):
        kalla = _las(*fil)
        assert not re.search(r"\b(logger|logging|print)\b", kalla), f"{'/'.join(fil)} loggar"
    deps = _las("snajp-support", "app", "api", "deps.py")
    granskare = deps.split("async def _granskartenant", 1)[1].split("\nasync def ", 1)[0]
    assert not re.search(r"f[\"'].*\{nyckel", granskare), "felet får aldrig bära nyckeln"
    assert not re.search(r"\b(logger|logging|print)\b", granskare)
    for fil in (("app", "api", "granskare", "session", "route.ts"), ("lib", "vy.ts"), ("lib", "snajp", "granskare.ts")):
        kalla = _utan_ts_kommentarer(_las(*fil))
        for anrop in re.findall(r"console\.[a-z]+\(([^;]*)\);", kalla):
            assert not re.search(r"\b(biljett|nyckel|kropp|session)\b(?![^\"`]*[\"`])", anrop), (fil, anrop)


def test_lagret_lamnar_aldrig_ut_summorna():
    pg = _las("snajp-support", "app", "storage", "postgres.py")
    kolumner = re.search(r"_GRANSKARBILJETT_KOLUMNER = \(\s*\"([^\"]+)\"", pg).group(1)
    assert "hash" not in kolumner
    minne = _las("snajp-support", "app", "storage", "memory.py")
    assert 'if k not in ("biljett_hash", "session_hash")' in minne


def test_sessionen_ar_aldrig_en_inloggning_eller_en_adminsession():
    tenant = _utan_ts_kommentarer(_las("lib", "snajp", "tenant.ts"))
    kropp = tenant.split("export async function requireSnajpTenant", 1)[1]
    utan = kropp.index("if (!context) {")
    slut = kropp.index('throw new SnajpTenantError(401, "Du måste vara inloggad."')
    assert utan < kropp.index("granskarLage()") < slut, "granskarens läge bara utan inloggning"
    assert kropp.count("granskarLage()") == 1
    layout = _las("app", "(app)", "admin", "layout.tsx")
    assert layout.index("await auth()") < layout.index('redirect("/login?next=/admin")') < layout.index(
        "await getPlatformAdmin()")
    # Adminens grindar känner inte granskarens kaka, och vybytet kräver plattformsadmin.
    for fil in (("app", "(app)", "admin", "layout.tsx"), ("lib", "auth", "admin.ts"),
                ("app", "api", "admin", "[...path]", "route.ts")):
        assert "granskare" not in _las(*fil).lower(), "/".join(fil)
    vy = _utan_ts_kommentarer(_las("lib", "vy.ts"))
    aktiv = vy.split("export async function aktivVy", 1)[1].split("export async function granskarLage", 1)[0]
    assert "getPlatformAdmin()" in aktiv and "granskar" not in aktiv.lower()


@pytest.mark.anyio
async def test_adminvagarna_nekar_sessionen_och_felen_upprepar_den_inte(monkeypatch):
    monkeypatch.setenv("GRANSKARE_PA", "1")
    get_settings.cache_clear()
    try:
        master = {"X-API-Key": get_settings().snajp_master_api_key}
        async with app.router.lifespan_context(app):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
                await c.post("/api/keys", headers=master,
                             json={"tenant_name": "granskinv3", "slug": "granskinv3", "kraver_avtal": False})
                arende = await app.state.storage.skapa_plattformsarende({
                    "rapportor_user_id": "00000000-0000-4000-8000-000000000001", "rapportor_namn": "Prov",
                    "kund_workspace_id": ARBETSYTA, "kund_tenant_slug": "granskinv3", "vy": "egen",
                    "roll": "owner", "sida": "/dashboard", "gjorde": "Prov.", "hande": "Prov.", "vantade": "",
                })
                biljett = await gs.utfarda_biljett(app.state.storage, arende_id=arende["id"], arbetsyta=ARBETSYTA)
                i_adressen = await c.post(f"/api/granskare/inlos?biljett={biljett}", headers=master)
                assert i_adressen.status_code == 401 and biljett not in i_adressen.text
                session = (await c.post("/api/granskare/inlos",
                                        headers={**master, "X-Snajp-Biljett": biljett})).json()["session"]
                for vag in ("/api/admin/tenants", "/api/admin/plattformsarenden", "/api/keys"):
                    metod = "POST" if vag == "/api/keys" else "GET"
                    svar = await c.request(metod, vag, headers={"X-API-Key": session}, json={})
                    assert svar.status_code == 403, (vag, svar.status_code)
                    assert session not in svar.text and biljett not in svar.text
    finally:
        monkeypatch.delenv("GRANSKARE_PA")
        get_settings.cache_clear()
