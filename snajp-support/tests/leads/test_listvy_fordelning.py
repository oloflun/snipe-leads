"""Fördelningen skiljer ut provkörda leads.

Sett i main 2026-12-01 (kundbesöket hos testkunden): Leads-översikten i det nya
gränssnittet sa "Att bearbeta 2" och listan under den visade 0. Listan lägger
provkörda leads (origin 'test') i en egen vy, översikten räknade med dem.
Fördelningen bär nu hur många av raderna som är provkörda, per status, så att
översikten kan räkna som listan visar. De gamla fälten är orörda: arbetsytans
översikt visar provkörda leads i samma lista och räknar dem som förut.
"""

from app.leads import listvy


def _rad(nr: int, status: str = "new", origin: str = "iris", mejl: str | None = "a@exempel.example") -> dict:
    return {"id": f"lead-{nr}", "status": status, "origin": origin, "contact_email": mejl, "contact_phone": None}


def test_provkorda_leads_raknas_for_sig():
    rader = [
        _rad(1, "new"),
        _rad(2, "ready"),
        _rad(3, "new", origin="test"),
        _rad(4, "new", origin="test"),
        _rad(5, "contacted", origin="test"),
    ]
    f = listvy.fordelning(rader, set())

    # De gamla fälten räknar alla synliga rader, som förut.
    assert f["antal"] == 5
    assert f["status"] == {"new": 3, "ready": 1, "contacted": 1}
    # De nya säger hur många av dem som är provkörda.
    assert f["provkorda"] == 3
    assert f["status_provkorda"] == {"new": 2, "contacted": 1}


def test_utan_provkorda_ar_de_nya_falten_noll_och_tomma():
    f = listvy.fordelning([_rad(1), _rad(2, "ready")], set())
    assert f["provkorda"] == 0
    assert f["status_provkorda"] == {}


def test_provkort_lead_under_research_raknas_under_researching():
    f = listvy.fordelning([_rad(1, "new", origin="test"), _rad(2, "new")], {"lead-1", "lead-2"})
    assert f["status"] == {"researching": 2}
    assert f["status_provkorda"] == {"researching": 1}


def test_leads_med_godkant_utkast_raknas_for_sig_och_bara_en_gang():
    rader = [
        _rad(1, "new"),
        _rad(2, "new"),
        _rad(3, "ready"),
        _rad(4, "new", origin="test"),
    ]
    # 2 och 3 har godkänt utkast, och den provkörda 4 också: den står bara bland de provkörda.
    f = listvy.fordelning(rader, set(), ["lead-2", "lead-3", "lead-4"])
    assert f["status"] == {"new": 3, "ready": 1}
    assert f["status_provkorda"] == {"new": 1}
    assert f["status_godkanda"] == {"new": 1, "ready": 1}


def test_utan_godkanda_ar_faltet_tomt():
    assert listvy.fordelning([_rad(1)], set())["status_godkanda"] == {}
