"""scripts/fyll_policylank.py: policylänken för kunder som startade före P1.

Granskningen av P1 2026-12-05 (rättning 11):

* Faktureringsmejlets domän är inte kundens webbplats (en byrå eller ett
  moderbolag tar ofta fakturan): den källan är borta.
* `--apply` skriver bara det torrkörningen visade. Torrkörningen skriver en
  fil, `--apply` läser den och gör inga egna sökningar.
* Ingen databasanslutning är öppen medan sidor hämtas.
* Varje skriven kund får en plattformshändelse, i samma transaktion.

Allt går mot en påhittad anslutning och en påhittad sökning: ingen databas,
ingen nätverkstrafik.
"""

from __future__ import annotations

import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

NU = datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc)
T1 = "11111111-1111-4111-8111-111111111111"
T2 = "22222222-2222-4222-8222-222222222222"
T3 = "33333333-3333-4333-8333-333333333333"
POLICY = "https://bolaget.se/integritetspolicy"


def _skript():
    fil = Path(__file__).resolve().parents[3] / "scripts" / "fyll_policylank.py"
    spec = importlib.util.spec_from_file_location("fyll_policylank", fil)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


class _Anslutning:
    """En påhittad psycopg2-anslutning som för logg över allt som händer."""

    def __init__(self, logg: list, rader=(), *, tomma: set[str] | None = None) -> None:
        self.logg, self.rader, self.stangd = logg, list(rader), False
        #: Kunder vars fält fortfarande är tomt: bara de får en skriven rad.
        self.tomma = tomma
        self.rowcount = 0
        logg.append("anslut")

    # Anslutningen är sin egen pekare och sin egen transaktion.
    def cursor(self):
        return self

    def __enter__(self):
        self.logg.append("in")
        return self

    def __exit__(self, typ, *_):
        self.logg.append("rulla tillbaka" if typ else "ut")
        return False

    def execute(self, sql, parametrar=None):
        text = " ".join(sql.split())
        if text.startswith("select"):
            self.logg.append(("las", parametrar))
        elif "insert into ss_customer_details" in text:
            self.rowcount = 1 if self.tomma is None or parametrar[0] in self.tomma else 0
            self.logg.append(("skriv", parametrar))
        elif "insert into platform_events" in text:
            self.rowcount = 1
            self.logg.append(("handelse", parametrar))
        else:  # pragma: no cover
            raise AssertionError(text)

    def fetchall(self):
        return self.rader

    def close(self):
        self.stangd = True
        self.logg.append("stang")


def test_faktureringsmejlets_doman_ar_inte_en_kalla():
    s = _skript()
    assert s.webbplats_for(skanning="bolaget.se", signatur="annat.se") == "https://bolaget.se"
    assert s.webbplats_for(skanning=None, signatur="www.annat.se").startswith("https://www.annat.se")
    assert s.webbplats_for(skanning="", signatur=None) is None
    # Varken funktionen eller frågan känner till faktureringsmejlet längre.
    with pytest.raises(TypeError):
        s.webbplats_for(skanning=None, signatur=None, faktureringsmejl="ekonomi@tredje.se")
    assert "faktureringsmejl" not in s.KANDIDATER
    assert "harled_webbplats" not in Path(s.__file__).read_text(encoding="utf-8")


def test_torrkorningen_soker_utan_oppen_anslutning_och_skriver_filen(tmp_path):
    s = _skript()
    logg: list = []
    rader = [(T1, "kund-aaaa1111", "bolaget.se", None), (T2, "kund-bbbb2222", None, None), (T3, "kund-cccc3333", "tomt.se", None)]

    def sok(webbplats):
        logg.append(("sok", webbplats))
        return {"https://bolaget.se": POLICY}.get(webbplats)

    fil = tmp_path / "fynd.json"
    rakning = s.torrkor(lambda: _Anslutning(logg, rader), miljo="development", kund=None, fil=fil, sok=sok, nu=NU)

    assert rakning == {"utan_webbplats": 1, "ingen_traff": 1, "hittad": 1}
    # Läsningen är klar och anslutningen stängd innan första sidan hämtas.
    assert logg.index("stang") < logg.index(("sok", "https://bolaget.se"))
    assert [h for h in logg if isinstance(h, tuple) and h[0] in ("skriv", "handelse")] == []
    assert logg.count("anslut") == 1
    sparat = json.loads(fil.read_text(encoding="utf-8"))
    assert sparat["miljo"] == "development" and sparat["kund"] is None and sparat["skapad"] == NU.isoformat()
    assert sparat["fynd"] == [{"tenant_id": T1, "slug": "kund-aaaa1111", "webbplats": "https://bolaget.se", "policy_url": POLICY}]


def _fil(tmp_path, s, *, miljo="development", fynd=None, skapad=NU, kund=None):
    fil = tmp_path / "fynd.json"
    fil.write_text(
        json.dumps({
            "miljo": miljo, "kund": kund, "skapad": skapad.isoformat(),
            "fynd": fynd if fynd is not None else [
                {"tenant_id": T1, "slug": "kund-aaaa1111", "webbplats": "https://bolaget.se", "policy_url": POLICY},
                {"tenant_id": T3, "slug": "kund-cccc3333", "webbplats": "https://tomt.se", "policy_url": "https://tomt.se/gdpr"},
            ],
        }),
        encoding="utf-8",
    )
    return fil


def test_apply_skriver_bara_det_filen_visade_och_loggar_varje_kund(tmp_path):
    s = _skript()
    logg: list = []

    def sok(webbplats):  # pragma: no cover
        raise AssertionError("--apply söker aldrig själv")

    # Kund T3 har hunnit fylla i sin länk sedan torrkörningen: inget skrivs där.
    antal = s.verkstall(
        lambda: _Anslutning(logg, tomma={T1}), miljo="development", kund=None, fil=_fil(tmp_path, s), nu=NU + timedelta(hours=1),
    )

    assert antal == 1
    skrivet = [h for h in logg if isinstance(h, tuple)]
    assert skrivet[0] == ("skriv", (T1, POLICY))
    assert skrivet[1][0] == "handelse" and skrivet[1][1][0] == T1
    detalj = json.loads(skrivet[1][1][1])
    assert detalj == {"policy_url": POLICY, "webbplats": "https://bolaget.se", "skript": "fyll_policylank"}
    # T3: skrivningen prövades, träffade ingen rad och gav ingen händelse.
    assert skrivet[2] == ("skriv", (T3, "https://tomt.se/gdpr")) and len(skrivet) == 3
    # Kandidaterna läses inte om: bara filens rader gäller.
    assert not any(isinstance(h, tuple) and h[0] == "las" for h in logg)
    # En transaktion per kund, så att en kunds fel inte tar med sig de andra.
    assert logg.count("in") == 2 and logg.count("ut") == 2 and logg[-1] == "stang"
    # Skrivningen är villkorad på tomt fält och märker länken som hittad.
    assert "coalesce(ss_customer_details.policy_url, '') = ''" in s.SKRIV
    assert "policy_url_kalla" in s.SKRIV and "'webbplats'" in s.SKRIV
    assert "'kunduppgifter'" in s.HANDELSE


def test_apply_tar_bara_den_valda_kunden_ur_filen(tmp_path):
    s = _skript()
    logg: list = []
    antal = s.verkstall(lambda: _Anslutning(logg), miljo="development", kund="kund-cccc3333", fil=_fil(tmp_path, s), nu=NU)
    assert antal == 1
    assert [h[1][0] for h in logg if isinstance(h, tuple) and h[0] == "skriv"] == [T3]


@pytest.mark.parametrize(
    ("fall", "kwargs", "ord"),
    [
        ("ingen fil", {}, "torrkörning"),
        ("annan miljö", {"miljo": "main"}, "development"),
        ("för gammal", {"skapad": NU - timedelta(hours=25)}, "äldre"),
        ("annan kund", {"kund": "kund-aaaa1111"}, "kund-aaaa1111"),
        ("ogiltig länk", {"fynd": [{"tenant_id": T1, "slug": "x", "webbplats": "https://b.se", "policy_url": "javascript:alert(1)"}]}, "policy_url"),
        ("ogiltigt id", {"fynd": [{"tenant_id": "1; drop table", "slug": "x", "webbplats": "https://b.se", "policy_url": POLICY}]}, "tenant_id"),
    ],
)
def test_apply_vagrar_en_fil_som_inte_ar_torrkorningens(tmp_path, fall, kwargs, ord):
    s = _skript()
    logg: list = []
    fil = tmp_path / "saknas.json" if fall == "ingen fil" else _fil(tmp_path, s, **kwargs)
    with pytest.raises(s.Filfel) as fel:
        s.verkstall(lambda: _Anslutning(logg), miljo="development", kund=None, fil=fil, nu=NU)
    assert ord in str(fel.value)
    # Filen prövas innan databasen ens öppnas.
    assert logg == []


def test_ett_fel_hos_en_kund_rullar_tillbaka_bara_den(tmp_path):
    s = _skript()
    logg: list = []

    class Trasig(_Anslutning):
        def execute(self, sql, parametrar=None):
            if "platform_events" in sql and parametrar[0] == T1:
                raise RuntimeError("händelsen gick inte att skriva")
            super().execute(sql, parametrar)

    with pytest.raises(RuntimeError):
        s.verkstall(lambda: Trasig(logg), miljo="development", kund=None, fil=_fil(tmp_path, s), nu=NU)
    # Skrivningen och händelsen hör ihop: utan händelsen rullas länken tillbaka.
    assert "rulla tillbaka" in logg and logg[-1] == "stang"
