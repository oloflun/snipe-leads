import base64, hashlib, hmac, json, time
from unittest.mock import AsyncMock
import pytest
from app.email_pipeline.sender import skicka_supportsvar
from app.sending_domains import apply_domain_event, get_config, save_config, verify_webhook

class Provider:
    levererar=True
    def __init__(self):self.kw=None
    async def send(self,**kw):self.kw=kw;return 're_msg_1'


async def _inga_begransade(tenant_id):
    return set()


def _lager():
    # Sändaren prövar art. 18-spärren före varje svar (sender._vagra_begransad);
    # stubben svarar att ingen mottagare är spärrad.
    storage=type("S",(),{})();storage._sending_domains={}
    storage.list_begransade=_inga_begransade
    return storage

@pytest.mark.anyio
async def test_verified_tenant_domain_controls_from_reply_to_and_tags():
    storage=_lager()
    await save_config(storage,'t1',{'resend_domain_id':'d1','sending_domain':'mail.acme.se','from_local_part':'support','from_name':'Acme','reply_to':'help@acme.se','status':'verified','dns_records':[]})
    p=Provider();note=await skicka_supportsvar({'provider':'imap','from_email':'buyer@example.com','subject':'Hi'},content='Svar',tenant_id='t1',storage=storage,provider=p)
    assert p.kw['from_email']=='support@mail.acme.se';assert p.kw['reply_to']=='help@acme.se'
    assert p.kw['tags']==[{'name':'tenant_id','value':'t1'}];assert 'Resend-id: re_msg_1' in note

@pytest.mark.anyio
async def test_unverified_domain_uses_visible_global_fallback():
    storage=_lager()
    await save_config(storage,'t1',{'resend_domain_id':'d1','sending_domain':'mail.acme.se','from_local_part':'support','from_name':'Acme','reply_to':'help@acme.se','status':'pending','dns_records':[]})
    p=Provider();note=await skicka_supportsvar({'provider':'imap','from_email':'buyer@example.com','subject':'Hi'},content='Svar',tenant_id='t1',storage=storage,provider=p)
    assert p.kw['from_email'] is None; assert 'synlig fallback' in note


# -- Resends webhooksignatur (Svix) ------------------------------------------
# Verifieringen 2026-12-03 (docs/crm/KOPPLINGAR-VERIFIERING-2026-12-03.md):
# verify_webhook saknade test, och en trasig tidsstämpel eller signatur gav ett
# undantag (500) i stället för False (401).

_SVIX_NYCKEL = b"snajp-test-nyckel-24byte"


@pytest.fixture
def svix_hemlighet(monkeypatch):
    import app.sending_domains as sd
    hemlighet = "whsec_" + base64.b64encode(_SVIX_NYCKEL).decode()
    monkeypatch.setattr(sd, "get_settings", lambda: type("S", (), {"resend_webhook_secret": hemlighet})())
    return hemlighet


def _svix(raw: bytes, *, tid: int | None = None, msg_id: str = "msg_1") -> dict[str, str]:
    tid = int(time.time()) if tid is None else tid
    stoff = f"{msg_id}.{tid}.".encode() + raw
    sig = base64.b64encode(hmac.new(_SVIX_NYCKEL, stoff, hashlib.sha256).digest()).decode()
    return {"svix-id": msg_id, "svix-timestamp": str(tid), "svix-signature": f"v1,{sig}"}


def test_resend_webhook_med_ratt_signatur_slapps_in(svix_hemlighet):
    raw = json.dumps({"type": "domain.updated", "data": {"id": "d1", "status": "verified"}}).encode()
    assert verify_webhook(raw, _svix(raw)) is True
    # Svix kan skicka flera signaturer (nyckelrotation); en som stämmer räcker.
    rubriker = _svix(raw)
    rubriker["svix-signature"] = "v1,fel= " + rubriker["svix-signature"]
    assert verify_webhook(raw, rubriker) is True


def test_resend_webhook_med_fel_signatur_gammal_tid_eller_utan_rubriker_avvisas(svix_hemlighet):
    raw = b'{"type":"domain.updated"}'
    assert verify_webhook(raw + b" ", _svix(raw)) is False
    assert verify_webhook(raw, _svix(raw, tid=int(time.time()) - 3600)) is False
    assert verify_webhook(raw, {}) is False


def test_resend_webhook_med_trasig_tidsstampel_avvisas_utan_undantag(svix_hemlighet):
    raw = b'{"type":"domain.updated"}'
    rubriker = _svix(raw)
    rubriker["svix-timestamp"] = "inte-ett-tal"
    assert verify_webhook(raw, rubriker) is False


def test_resend_webhook_utan_hemlighet_avvisas(monkeypatch):
    import app.sending_domains as sd
    monkeypatch.setattr(sd, "get_settings", lambda: type("S", (), {"resend_webhook_secret": ""})())
    raw = b"{}"
    assert verify_webhook(raw, _svix(raw)) is False
