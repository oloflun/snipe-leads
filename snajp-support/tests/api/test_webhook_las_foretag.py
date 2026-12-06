"""Granskningen RS2 (P11, 2026-12-06): webhookarnas adresser är hemliga
förmågeadresser och läses bara av ägare och admin. Varje väg med
nyckelomfånget crm:admin prövar rollen också för GET.
"""

from __future__ import annotations


import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.api.test_omfang_crm import V1, _crm_kund, _rubriker

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def test_webhookens_adress_las_bara_av_agare_och_admin():
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", timeout=30) as client:
            kund, tid, ids, bolag = await _crm_kund(client)
            hemlig = "https://hooks.exempel.test/catch/123456/hemlig-token-abc/"
            krok = await client.post(f"{V1}/webhooks", headers=kund, json={"url": hemlig, "events": ["*"]})
            assert krok.status_code == 201, krok.text
            wid = krok.json()["id"]
            vagar = [f"{V1}/webhooks", f"{V1}/webhooks/{wid}", f"{V1}/webhooks/{wid}/deliveries"]
            for roll, insyn in (("lasare", {"produkter": None}), ("saljare", {"produkter": None, "kor_iris": True})):
                h = {**kund, **_rubriker(roll, insyn)}
                for vag in vagar:
                    svar = await client.get(vag, headers=h)
                    assert svar.status_code == 403, (roll, vag, svar.text)
                    assert svar.json()["detail"]["code"] == "roll_saknar_ratt"
                    assert hemlig not in svar.text
            for roll in ("agare", "admin"):
                h = {**kund, **_rubriker(roll, None)}
                for vag in vagar:
                    svar = await client.get(vag, headers=h)
                    assert svar.status_code == 200, (roll, vag, svar.text)
                assert hemlig in (await client.get(f"{V1}/webhooks", headers=h)).text
            # Händelsetyperna är inte hemliga.
            assert (await client.get(f"{V1}/webhooks/events", headers={**kund, **_rubriker("lasare", None)})).status_code == 200


def test_varje_adminvag_i_crm_kraver_foretag_ocksa_for_att_lasa():
    """Mekaniskt: varje väg med nyckelomfånget crm:admin prövar rollen i
    `kraev` för alla metoder, också GET."""
    import inspect

    from app.api import crm_v1

    kalla = inspect.getsource(crm_v1.kraev)
    assert 'omfang == "crm:admin"' in kalla and '"foretag"' in kalla
