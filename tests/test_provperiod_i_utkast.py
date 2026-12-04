"""scripts/provperiod_i_utkast.py — tre månader blir två i utkasten, inget annat.

Antons beslut 2026-11-30 (handoffen § 2.4). Skriptet läser och skriver med SQL,
så här prövas planen (vad som ändras, vad som lämnas) och det som skrivs, mot
en låtsasmarkör som bär raderna:

    python -m pytest tests/test_provperiod_i_utkast.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import provperiod_i_utkast as skript  # noqa: E402

PILOT = "Just nu tar vi in 20 företag i en kostnadsfri pilot av Iris i tre månader. Den som stannar efteråt får upp till 50 % rabatt."
NU = "2026-11-30T09:00:00+00:00"


def _utkast(nr: int, body: str, *, status: str | None = "awaiting_review", grindar: dict | None = None, **falt):
    return skript.Utkast(
        id=f"m{nr}", slug=falt.pop("slug", "snajp"), subject=falt.pop("subject", "En fråga"), body=body,
        ko_id=f"q{nr}" if status else None, ko_status=status, grindar=grindar or {},
    )


class Markor:
    """Tar emot skriptets SQL och håller raderna, som psycopg2:s markör."""

    def __init__(self, utkast):
        self.meddelanden = {u.id: {"subject": u.subject, "body": u.body} for u in utkast}
        self.koposter = {u.ko_id: {"status": u.ko_status, "gate_checks": dict(u.grindar)} for u in utkast if u.ko_id}
        self.rowcount = 0

    def execute(self, sql: str, parametrar):
        if sql.startswith("update outreach_messages"):
            amne, text, msg_id, gammalt_amne, gammal_text = parametrar
            rad = self.meddelanden[msg_id]
            self.rowcount = int(rad["subject"] == gammalt_amne and rad["body"] == gammal_text)
            if self.rowcount:
                rad.update(subject=amne, body=text)
        elif "set status = %s, gate_checks" in sql:
            status, grindar, ko_id = parametrar
            rad = self.koposter[ko_id]
            self.rowcount = int(rad["status"] == "queued")
            if self.rowcount:
                rad.update(status=status, gate_checks=json.loads(grindar))
        elif sql.startswith("update send_queue set gate_checks"):
            grindar, ko_id, status = parametrar
            rad = self.koposter[ko_id]
            self.rowcount = int(rad["status"] == status)
            if self.rowcount:
                rad["gate_checks"] = json.loads(grindar)
        else:  # pragma: no cover
            raise AssertionError(sql)


def test_planen_skriver_om_pilotens_langd_och_ror_inte_andra_utkast():
    utkast = [
        _utkast(1, f"Hej Anna,\n\n{PILOT}\n\nSara"),
        _utkast(2, "Hej,\n\nEn kostnadsfri pilot av Iris i två månader.\n\nSara"),
        _utkast(3, "Hej,\n\nLeveranstiden är tre månader.\n\nSara"),
        _utkast(4, "Hej,\n\nIngenting om erbjudandet.", subject="Prova gratis i 3 månader"),
    ]
    plan = skript.planera(utkast)
    assert plan.lasta == 4
    assert [a.utkast.id for a in plan.andras] == ["m1", "m4"]
    assert plan.andras[0].body == utkast[0].body.replace("tre månader", "två månader")
    assert plan.andras[0].subject == "En fråga"
    assert plan.andras[1].subject == "Prova gratis i 2 månader"
    assert plan.andras[1].body == utkast[3].body
    assert plan.for_hand == []


def test_oklart_utkast_lamnas_helt_orort():
    oklart = _utkast(1, "Kostnadsfri pilot i tre månader. Ni öppnade i Umeå för tre månader sedan.")
    plan = skript.planera([oklart])
    assert plan.andras == [] and plan.for_hand == [oklart]
    markor = Markor([oklart])
    assert skript.verkstall(markor, plan, nu=NU, till_granskning=False) == (0, 0)
    assert markor.meddelanden["m1"]["body"] == oklart.body


def test_sparrens_skal_tas_bort_och_utkastet_star_kvar_i_granskningen():
    hallet = _utkast(1, PILOT, grindar={
        "decision": "godkänt", "send_guard_regel": "provperiod_tre_manader",
        "send_guard_skal": "Utkastet nämner …", "send_guard_skal_en": "The draft mentions …",
    })
    annan_sparr = _utkast(2, PILOT, status="blocked", grindar={"send_guard_regel": "1_avsandaridentifikation"})
    markor = Markor([hallet, annan_sparr])
    assert skript.verkstall(markor, skript.planera([hallet, annan_sparr]), nu=NU, till_granskning=False) == (2, 0)
    assert markor.koposter["q1"] == {
        "status": "awaiting_review", "gate_checks": {"decision": "godkänt", "provperiod_omskriven": NU},
    }
    # En annan spärrs skäl står kvar: omskrivningen löser bara sin egen.
    assert markor.koposter["q2"]["status"] == "blocked"
    assert markor.koposter["q2"]["gate_checks"]["send_guard_regel"] == "1_avsandaridentifikation"
    assert "två månader" in markor.meddelanden["m2"]["body"]


@pytest.mark.parametrize("till_granskning", [False, True])
def test_godkant_utkast_behaller_godkannandet_om_inte_till_granskning_anges(till_granskning):
    godkannande = {"approved_by": "human", "via": "granskningskön", "godkand_at": "2026-11-28T10:00:00+00:00"}
    godkant = _utkast(1, PILOT, status="queued", grindar=dict(godkannande))
    markor = Markor([godkant])
    skript.verkstall(markor, skript.planera([godkant]), nu=NU, till_granskning=till_granskning)
    post = markor.koposter["q1"]
    assert "två månader" in markor.meddelanden["m1"]["body"]
    if till_granskning:
        assert post["status"] == "awaiting_review"
        assert post["gate_checks"] == {"till_granskning": "provperiod_i_utkast", "provperiod_omskriven": NU}
    else:
        assert post["status"] == "queued"
        assert post["gate_checks"] == {**godkannande, "provperiod_omskriven": NU}


def test_utkast_som_andrats_under_korningen_hoppas_over():
    utkast = [_utkast(1, PILOT), _utkast(2, PILOT)]
    plan = skript.planera(utkast)
    markor = Markor(utkast)
    markor.meddelanden["m1"]["body"] = "Någon skrev om utkastet i granskningskön under tiden."
    assert skript.verkstall(markor, plan, nu=NU, till_granskning=False) == (1, 1)
    assert markor.meddelanden["m1"]["body"].startswith("Någon skrev om")
    assert "provperiod_omskriven" not in markor.koposter["q1"]["gate_checks"]
    assert "två månader" in markor.meddelanden["m2"]["body"]


def test_utkast_utan_kopost_skrivs_om():
    utan = _utkast(1, PILOT, status=None)
    markor = Markor([utan])
    assert skript.verkstall(markor, skript.planera([utan]), nu=NU, till_granskning=False) == (1, 0)
    assert "två månader" in markor.meddelanden["m1"]["body"]


def test_rapporten_visar_antal_och_meningar_men_inga_adresser(capsys):
    utkast = [_utkast(n, f"Hej Anna Svensson,\n\n{PILOT}\n\nanna.svensson@exempel.se") for n in range(1, 4)]
    utkast.append(_utkast(9, "Kostnadsfri pilot. Ni öppnade för tre månader sedan."))
    skript.rapport(skript.planera(utkast), visa=20, till_granskning=False)
    ut = capsys.readouterr().out
    assert "skrivs om till två månader: 3" in ut
    assert "snajp, awaiting_review: 3" in ut
    assert "lämnas till en människa (oklart ställe, inget ändras): 1" in ut
    assert "meddelande m9" in ut
    assert "3 st" in ut and "kostnadsfri pilot av Iris i två månader." in ut
    assert "Svensson" not in ut and "@" not in ut

    skript.rapport(skript.planera(utkast), visa=0, till_granskning=False)
    assert "pilot av Iris" not in capsys.readouterr().out


def test_urvalet_ror_bara_utkast_som_inte_gatt_ut_och_main_kraver_godkannande(monkeypatch):
    sql = " ".join(skript.URVAL.split())
    assert "m.direction = 'outbound' and m.sent_at is null and m.kasserad_at is null" in sql
    kalla = Path(skript.__file__).read_text(encoding="utf-8")
    assert "where id = %s and sent_at is null and kasserad_at is null and subject = %s and body = %s" in kalla
    monkeypatch.setattr(sys, "argv", ["provperiod_i_utkast.py", "--env", "main", "--apply"])
    with pytest.raises(SystemExit) as fel:
        skript.main()
    assert "--main-godkand" in str(fel.value)
