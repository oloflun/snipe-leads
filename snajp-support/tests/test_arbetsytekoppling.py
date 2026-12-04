"""Adminlistan säger vilken arbetsyta en kund hör till (app/tenants/arbetsytekoppling.py)."""

from app.tenants.arbetsytekoppling import satt_arbetsytor

SNAJP = "00000000-0000-4000-a000-000000000002"
KOPIA = "e7bd9915-0236-4834-b9ff-0ceba493c65b"
YTA = "d2ae900d-7959-4e6b-aff6-242333f152a3"


def _rader():
    return [
        {"id": SNAJP, "slug": "snajp", "name": "Snajp"},
        {"id": KOPIA, "slug": "kund-d2ae900d", "name": "Snajp Admin workspace"},
        {"id": "11111111-1111-4111-a111-111111111111", "slug": "livrustning", "name": "Livrustning AB"},
    ]


def test_den_foraldralosa_kopian_pekar_pa_arbetsytans_kund():
    rader = _rader()
    satt_arbetsytor(rader, [{"id": YTA, "name": "Snajp Admin workspace", "ss_tenant_id": SNAJP}])
    snajp, kopia, livrustning = rader
    assert snajp["arbetsyta"] == "Snajp Admin workspace" and snajp["arbetsytans_kund"] is None
    assert kopia["arbetsyta"] is None
    assert kopia["arbetsytans_kund"] == {"id": SNAJP, "namn": "Snajp", "arbetsyta": "Snajp Admin workspace"}
    assert livrustning["arbetsyta"] is None and livrustning["arbetsytans_kund"] is None


def test_en_kopplad_kund_med_kundslug_pekar_inte_pa_sig_sjalv():
    rader = [{"id": KOPIA, "slug": "kund-d2ae900d", "name": "Bolaget"}]
    satt_arbetsytor(rader, [{"id": YTA, "name": "Bolagets yta", "ss_tenant_id": KOPIA}])
    assert rader[0]["arbetsyta"] == "Bolagets yta" and rader[0]["arbetsytans_kund"] is None


def test_utan_arbetsytor_far_raderna_tomma_falt():
    rader = _rader()
    satt_arbetsytor(rader, [])
    assert all(r["arbetsyta"] is None and r["arbetsytans_kund"] is None for r in rader)
