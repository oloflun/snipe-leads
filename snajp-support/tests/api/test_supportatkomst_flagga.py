"""Flaggan SUPPORTATKOMST_KRAVS tolkas likadant i api och web (granskningen
2026-12-06, 2g): bara `1` och `true`, utan hänsyn till versaler, är på.

Förut läste pydantic också `yes`, `on` och `t` som på, medan webben
(lib/snajp/supportatkomst.ts:supportatkomstKravs) läste dem som av: med
`SUPPORTATKOMST_KRAVS=yes` krävde backenden åtkomst och webben inte. Webbens
sida prövas i lib/snajp/supportatkomst.test.ts med samma värden.
"""

from __future__ import annotations

import pytest

from app.config import Settings

PA = ("1", "true", "TRUE", "True", " true ")
AV = ("yes", "on", "t", "y", "2", "false", "0", "ja", "")


@pytest.mark.parametrize("varde", PA)
def test_bara_1_och_true_ar_pa(monkeypatch, varde):
    monkeypatch.setenv("SUPPORTATKOMST_KRAVS", varde)
    assert Settings(_env_file=None).supportatkomst_kravs is True


@pytest.mark.parametrize("varde", AV)
def test_allt_annat_ar_av(monkeypatch, varde):
    monkeypatch.setenv("SUPPORTATKOMST_KRAVS", varde)
    assert Settings(_env_file=None).supportatkomst_kravs is False


def test_utan_variabel_ar_den_av(monkeypatch):
    monkeypatch.delenv("SUPPORTATKOMST_KRAVS", raising=False)
    assert Settings(_env_file=None).supportatkomst_kravs is False
