"""`scripts/railway_region.py`: regionen läses ur senaste driftsättningens manifest.

Railway fyller inte längre i `serviceInstance.region`. Regionen står i stället i
manifestets `deploy.multiRegionConfig`. Provet kör de rena funktionerna mot påhittade svar.

    python -m pytest tests/test_railway_region.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import railway_region as rr  # noqa: E402


def _instans(region=None, regioner=None, driftsatt=True):
    manifest = {"deploy": {"multiRegionConfig": regioner}} if regioner is not None else {}
    senaste = {"meta": {"serviceManifest": manifest}} if driftsatt else None
    return {"environmentId": "m1", "region": region, "latestDeployment": senaste}


def test_regionen_lases_ur_manifestet_nar_faltet_ar_tomt():
    assert rr.regioner(_instans(regioner={"ams": {"numReplicas": 1}})) == ["ams"]


def test_det_gamla_faltet_anvands_nar_det_finns():
    assert rr.regioner(_instans(region="europe-west4")) == ["europe-west4"]


def test_utan_falt_och_utan_manifest_finns_ingen_region():
    assert rr.regioner(_instans()) == []
    assert rr.regioner(_instans(driftsatt=False)) == []
    assert rr.regioner({"environmentId": "m1"}) == []


def test_amsterdam_och_europa_ar_eu():
    assert rr._ar_eu_region("ams")
    assert rr._ar_eu_region("europe-west4-drams3a")
    assert rr._ar_eu_region("EU-west1")


def test_okand_tom_och_ovriga_regioner_ar_inte_eu():
    for region in ("", "okänd", "us-west2", "sjc", "asia-southeast1-eqsg3a", "amsterdam-liknande"):
        assert not rr._ar_eu_region(region), region


def test_alla_regioner_maste_ligga_i_eu():
    assert rr.i_eu(["ams"])
    assert rr.i_eu(["ams", "europe-west4-drams3a"])
    assert not rr.i_eu(["ams", "us-west2"])


def test_ingen_region_raknas_aldrig_som_eu():
    assert not rr.i_eu([])
