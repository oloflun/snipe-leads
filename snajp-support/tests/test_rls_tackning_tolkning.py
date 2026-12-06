"""Det rena i radnivåtestet (tests/db/test_rls_tackning.py), prövat utan databas.

Databastestet körs bara i CI. Två delar av det är ren logik och prövas här, så att
ett fel i dem syns lokalt (granskningen 2026-12-06, 2d):

* `ar_oppen_policy`: en policy utan kundfilter känns igen också när uttrycket bär
  blanktecken, parenteser eller versaler (`using ( (TRUE) )`);
* `minsta_varde`: det minsta giltiga värdet som generiska fyllningen sätter i en
  kolumn som kräver ett värde.
"""

from __future__ import annotations

import uuid

import pytest

from tests.db.test_rls_tackning import ar_oppen_policy, minsta_varde


@pytest.mark.parametrize("qual", [None, "true", "(true)", "((true))", " ( TRUE ) ", "(\n  true\n)"])
def test_en_policy_utan_kundfilter_kanns_igen_i_alla_skrivsatt(qual):
    assert ar_oppen_policy(qual)


@pytest.mark.parametrize(
    "qual",
    [
        "(tenant_id = (current_setting('app.tenant_id'::text, true))::uuid)",
        "false",
        "(true AND (tenant_id IS NOT NULL))",
        "(1 = 1)",
    ],
)
def test_en_policy_med_villkor_ar_inte_oppen(qual):
    # `1 = 1` är öppen i praktiken men skrivs inte så i migrationerna; testet
    # påstår bara det det ser.
    assert not ar_oppen_policy(qual)


def test_minsta_varde_per_typ():
    assert minsta_varde("text", [], []) == "rls-tackning"
    assert minsta_varde("character varying(200)", [], []) == "rls-tackning"
    assert minsta_varde("integer", [], []) == "1"
    assert minsta_varde("numeric(12,2)", [], []) == "1"
    assert minsta_varde("boolean", [], []) == "false"
    assert minsta_varde("jsonb", [], []) == "{}"
    assert minsta_varde("text[]", [], []) == "{}"
    assert minsta_varde("timestamp with time zone", [], []) == "now"
    assert minsta_varde("date", [], []) == "today"
    assert minsta_varde("time without time zone", [], []) == "00:00"
    assert minsta_varde("bytea", [], []) == chr(92) + "x00"  # bytea-texten för en nollbyte
    uuid.UUID(minsta_varde("uuid", [], []))
    # Okänd typ (vektor, tsvector): inget påhittat värde, tabellen hoppas över med skäl.
    assert minsta_varde("vector(768)", [], []) is None
    assert minsta_varde("tsvector", [], []) is None


def test_minsta_varde_tar_forsta_tillatna_vardet_ur_kontroll_och_enum():
    kontroll = "CHECK ((status = ANY (ARRAY['ny'::text, 'klar'::text])))"
    assert minsta_varde("text", [kontroll], []) == "ny"
    assert minsta_varde("text", ["CHECK ((kanal = 'admin'::text))"], []) == "admin"
    assert minsta_varde("text", ["CHECK ((namn = 'O''Brien'::text))"], []) == "O'Brien"
    assert minsta_varde("public.prioritet", [], ["lag", "hog"]) == "lag"
    # En kontroll utan strängvärde (längd, intervall) styr inte värdet.
    assert minsta_varde("integer", ["CHECK ((antal >= 0))"], []) == "1"
