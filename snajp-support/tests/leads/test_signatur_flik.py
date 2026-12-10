"""Inställningar › Mejl › Signatur (Sebbe 2026-12-10): den formaterade
signaturen, valet av vems och vilka mejl, filerna och testmejlet.

Saneringen och valet prövas i kod (app/leads/signatur.py, signatur_html.py),
vägarna och rätten genom API:t (app/api/leads_signatur.py)."""

from __future__ import annotations

import base64
import json
import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import get_settings
from app.leads import signatur
from app.leads.signatur_html import absoluta_adresser, sanera, som_text
from app.main import app

settings = get_settings()
MASTER = {"X-API-Key": settings.snajp_master_api_key}
KIM = str(uuid.uuid4())
ADMIN = str(uuid.uuid4())
BILD = "/epost/signatur/12345678-1234-1234-1234-123456789abc"
PNG = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64).decode()


@pytest.fixture
def anyio_backend():
    return "asyncio"


# --- Saneringen och textversionen -------------------------------------------------------


def test_saneringen_slapper_bara_det_som_mejlklienter_visar_och_som_inte_kan_kora_nagot():
    smutsig = (
        '<div onclick="x()"><b style="color:#123456;background:url(x)">Anna Andersson</b></div>'
        "<script>alert(1)</script><style>p{}</style>"
        '<div><a href="javascript:alert(1)">lank</a> <a href="https://exempel.se">exempel.se</a></div>'
        f'<div><img src="{BILD}" width="9999" onerror="x"><img src="http://osaker.se/a.png"><img src="data:image/png;base64,AA"></div>'
        "<table><tr><td>Cell</td></tr></table>"
    )
    ren = sanera(smutsig)
    assert "script" not in ren and "onclick" not in ren and "onerror" not in ren and "javascript" not in ren
    assert "url(" not in ren and "alert" not in ren and "<style" not in ren and "<table" not in ren
    assert '<b style="color:#123456">Anna Andersson</b>' in ren
    assert '<a href="https://exempel.se">exempel.se</a>' in ren
    # Bara våra egna bilder och https; bredden kläms till reglagets största.
    assert f'src="{BILD}"' in ren and 'width="600"' in ren
    assert "osaker.se" not in ren and "data:" not in ren
    assert "Cell" in ren  # okänd tagg packas upp, texten står kvar


def test_textversionen_ar_en_rad_per_rad_som_i_editorn():
    ren = sanera("<div><b>Anna Andersson</b></div><div>VD</div><div><br></div><div>070-123 45 67</div><div><img src=\"" + BILD + "\"></div>")
    assert som_text(ren) == "Anna Andersson\nVD\n\n070-123 45 67"


def test_egna_adresser_blir_absoluta_forst_i_mejlet():
    ren = sanera(f'<div>Anna</div><img src="{BILD}">')
    assert f'src="{BILD}"' in ren
    assert f'src="https://www.snajp.test{BILD}"' in absoluta_adresser(ren, "https://www.snajp.test/")
    assert absoluta_adresser(ren, "") == ren


# --- Signaturen i mejlet ------------------------------------------------------------------


def test_formaterad_signatur_ger_textblock_i_texten_och_html_i_mejlet():
    sig = signatur.normalisera({"html": f"<div><b>Anna Andersson</b></div><div>VD, Exempelbolaget</div><div><img src=\"{BILD}\" width=\"140\"></div>"})
    assert sig and sig["namn"] == "Anna Andersson"
    body = signatur.med_signatur("Hej!\n\nKul att höras.", sig, halsning="Vänliga hälsningar,")
    assert body.endswith("Vänliga hälsningar,\nAnna Andersson\nVD, Exempelbolaget")
    html = signatur.bygg_html(body, sig)
    assert "<b>Anna Andersson</b>" in html and 'width="140"' in html
    # Textblocket står inte dubbelt: det ersätts av HTML:en.
    assert html.count("Anna Andersson") == 1
    # Idempotent som den gamla.
    assert signatur.med_aktuell_signatur(body, sig) == body


def test_en_signatur_utan_text_ar_ingen_signatur():
    assert signatur.normalisera({"html": f'<div><img src="{BILD}"></div>'}) is None
    assert signatur.normalisera({"html": "<div>Anna</div>", "aktiv": False}) is None


def test_den_ansvarigas_egen_signatur_gar_fore_foretagets_och_valet_av_mejl_galler():
    installningar = {
        "signatur": {"html": "<div>Snajp AB</div>", "galler": "alla"},
        "signaturer": {
            KIM: {"aktiv": True, "html": "<div>Kim Karlsson</div>", "galler": "nya"},
            ADMIN: {"aktiv": False, "html": "<div>Ada Admin</div>"},
        },
    }
    kim = {"ansvarig_anvandare": KIM}
    assert signatur.for_trad(installningar, prospekt=kim, uppfoljning=False)["namn"] == "Kim Karlsson"
    # Kims gäller bara nya utskick: en uppföljning till Kims lead får ingen.
    assert signatur.for_trad(installningar, prospekt=kim, uppfoljning=True) is None
    # En avstängd egen signatur betyder företagets.
    assert signatur.for_trad(installningar, prospekt={"ansvarig_anvandare": ADMIN}, uppfoljning=True)["namn"] == "Snajp AB"
    # Ingen ansvarig: företagets.
    assert signatur.for_trad(installningar, prospekt={}, uppfoljning=False)["namn"] == "Snajp AB"
    # Tråden avgör om det är en uppföljning när inget anges.
    assert signatur.for_trad(installningar, prospekt=kim, trad={"outbound_sent_count": 1}) is None
    assert signatur.for_trad(installningar, prospekt=kim, trad={"outbound_sent_count": 0})["namn"] == "Kim Karlsson"


def test_foretagets_signatur_bara_for_uppfoljningar():
    s = {"signatur": {"html": "<div>Snajp AB</div>", "galler": "uppfoljningar"}}
    assert signatur.valj(s, uppfoljning=False) is None
    assert signatur.valj(s, uppfoljning=True)["namn"] == "Snajp AB"
    assert signatur.valj(s)["namn"] == "Snajp AB"  # visning: ingen prövning av slaget


def test_en_aldre_faltsignatur_blir_editorns_startlage():
    html = signatur.editorhtml({"aktiv": False, "namn": "Anna", "titel": "VD", "telefon": "070", "logotyp_url": "https://x.se/l.png"})
    assert "<b>Anna</b>" in html and "<b>VD</b>" in html and 'src="https://x.se/l.png"' in html


# --- API:t ------------------------------------------------------------------------------------


def _som(roll: str, anvandare: str) -> dict:
    return {"X-Snajp-User": anvandare, "X-Snajp-Roll": roll}


async def _kund(client) -> tuple[dict, str]:
    svar = await client.post("/api/keys", headers=MASTER, json={"tenant_name": f"Signatur {uuid.uuid4().hex[:6]}"})
    assert svar.status_code == 201, svar.text
    app.state.storage.medlemmar[svar.json()["tenant_id"]] = {KIM, ADMIN}
    return {"X-API-Key": svar.json()["api_key"]}, svar.json()["tenant_id"]


@pytest.mark.anyio
async def test_var_och_en_skriver_sin_egen_och_bara_agare_och_admin_alla():
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            kund, tenant_id = await _kund(client)
            admin = {**kund, **_som("admin", ADMIN)}
            kim = {**kund, **_som("saljare", KIM)}
            kropp = {"aktiv": True, "html": "<div><b>Snajp AB</b></div><script>x</script>", "galler": "nya"}

            svar = await client.put("/api/leads/signaturer/standard", headers=admin, json=kropp)
            assert svar.status_code == 200, svar.text
            assert svar.json()["html"] == "<div><b>Snajp AB</b></div>" and svar.json()["galler"] == "nya"

            # Säljaren ändrar inte företagets eller adminens, men sin egen.
            nekad = await client.put("/api/leads/signaturer/standard", headers=kim, json=kropp)
            assert nekad.status_code == 403 and nekad.json()["detail"]["code"] == "signatur_nekad"
            nekad = await client.put(f"/api/leads/signaturer/anvandare/{ADMIN}", headers=kim, json=kropp)
            assert nekad.status_code == 403
            egen = await client.put(f"/api/leads/signaturer/anvandare/{KIM}", headers=kim, json={**kropp, "html": "<div>Kim</div>"})
            assert egen.status_code == 200, egen.text
            # Läsaren skriver ingenting.
            lasare = await client.put(f"/api/leads/signaturer/anvandare/{KIM}", headers={**kund, **_som("lasare", KIM)}, json=kropp)
            assert lasare.status_code == 403

            # Adminen ser alla; säljaren bara sin egen.
            alla = (await client.get("/api/leads/signaturer", headers=admin)).json()
            assert alla["far_andra"] is True and KIM in alla["egna"] and alla["standard"]["aktiv"] is True
            sina = (await client.get("/api/leads/signaturer", headers=kim)).json()
            assert sina["far_andra"] is False and list(sina["egna"]) == [KIM] and sina["jag"] == KIM

            # En tom signatur sparas inte påslagen.
            tom = await client.put("/api/leads/signaturer/standard", headers=admin, json={"aktiv": True, "html": "<div> </div>"})
            assert tom.status_code == 422 and tom.json()["detail"]["code"] == "signatur_tom"

            sparat = await app.state.storage.get_agent_settings(tenant_id, agent_type="leads")
            assert sparat["signaturer"][KIM]["html"] == "<div>Kim</div>"


@pytest.mark.anyio
async def test_bilden_laddas_upp_och_nas_utan_nyckel_och_fel_typ_nekas():
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            kund, _ = await _kund(client)
            admin = {**kund, **_som("admin", ADMIN)}
            svar = await client.post("/api/leads/signaturer/filer", headers=admin, json={"filnamn": "logga.png", "mime": "image/png", "data": PNG})
            assert svar.status_code == 200, svar.text
            fil = svar.json()
            assert fil["bild"] is True and fil["url"] == f"/epost/signatur/{fil['id']}"

            publik = await client.get(f"/api/publik/signaturfil/{fil['id']}")
            assert publik.status_code == 200 and publik.content.startswith(b"\x89PNG")
            assert publik.headers["content-type"] == "image/png" and "immutable" in publik.headers["cache-control"]
            assert (await client.get(f"/api/publik/signaturfil/{uuid.uuid4()}")).status_code == 404
            assert (await client.get("/api/publik/signaturfil/inte-ett-id")).status_code == 404

            # En fil som påstår sig vara en bild men inte är det, och en okänd typ.
            falsk = await client.post("/api/leads/signaturer/filer", headers=admin, json={"filnamn": "x.png", "mime": "image/png", "data": base64.b64encode(b"<svg/>").decode()})
            assert falsk.status_code == 415
            exe = await client.post("/api/leads/signaturer/filer", headers=admin, json={"filnamn": "x.exe", "mime": "application/x-msdownload", "data": PNG})
            assert exe.status_code == 415


class _Levererande:
    levererar = True

    def __init__(self):
        self.skickat: list[dict] = []

    async def send(self, *, to, subject, body, html=None, from_email=None, from_name=None, reply_to=None, tags=None, headers=None):
        self.skickat.append({"to": to, "subject": subject, "body": body, "html": html, "from_email": from_email, "headers": headers})


@pytest.mark.anyio
async def test_testmejlet_gar_bara_till_den_inloggades_egen_adress(monkeypatch):
    from app.leads import provmejl, scheduler

    async def _identitet(storage, tenant_id, thread):
        return {"from_email": "hej@exempelbolaget.se", "from_name": "Exempelbolaget"}

    monkeypatch.setattr(scheduler, "_avsandaridentitet", _identitet)
    provider = _Levererande()
    monkeypatch.setattr("app.leads.send_provider.get_send_provider", lambda: provider)

    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            kund, _ = await _kund(client)
            kim = {**kund, **_som("saljare", KIM)}
            kropp = {"html": f'<div><b>Kim Karlsson</b></div><div><img src="{BILD}" width="120"></div>', "galler": "alla"}

            # Utan sessionens adress (ett anrop förbi webbens server) går inget.
            utan = await client.post("/api/leads/signaturer/prov", headers=kim, json=kropp)
            assert utan.status_code == 422 and provider.skickat == []
            # Utan användare litas inte på adressen.
            maskin = await client.post("/api/leads/signaturer/prov", headers={**kund, "X-Snajp-Egen-Adress": "kim@exempel.se"}, json=kropp)
            assert maskin.status_code == 422 and provider.skickat == []

            svar = await client.post("/api/leads/signaturer/prov", headers={**kim, "X-Snajp-Egen-Adress": "kim@exempel.se"}, json=kropp)
            assert svar.status_code == 200, svar.text
            assert svar.json() == {"till": "kim@exempel.se", "avsandare": "hej@exempelbolaget.se"}
            [mejl] = provider.skickat
            assert mejl["to"] == "kim@exempel.se" and mejl["from_email"] == "hej@exempelbolaget.se"
            assert mejl["body"].rstrip().endswith("Kim Karlsson")
            assert "<b>Kim Karlsson</b>" in mejl["html"] and 'width="120"' in mejl["html"]
            assert mejl["headers"] == provmejl.PROVHEADRAR

            # En tom signatur skickas inte.
            tom = await client.post("/api/leads/signaturer/prov", headers={**kim, "X-Snajp-Egen-Adress": "kim@exempel.se"}, json={"html": "", "galler": "alla"})
            assert tom.status_code == 422
    assert json.dumps(provider.skickat[0]["headers"])


def test_understrykningen_fran_webblasaren_overlever_saneringen():
    """execCommand skriver text-decoration-line; mejlklienterna läser text-decoration (fel funnet 2026-12-10)."""
    ren = sanera('<p><span style="font-weight: bold; text-decoration-line: underline;">Hej</span></p>')
    assert "text-decoration:underline" in ren
    assert "text-decoration-line" not in ren
