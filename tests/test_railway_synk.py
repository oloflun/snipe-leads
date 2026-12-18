"""Synkens regler (scripts/railway_synk.py:planera). Anton 2026-10-17: första
synken för över allt från development, därefter är main sanningen och
körningar gjorda i development flyttas aktivt."""
import importlib.util
from datetime import datetime, timedelta, timezone
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "railway_synk", Path(__file__).resolve().parents[1] / "scripts" / "railway_synk.py"
)
synk = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(synk)

T0 = datetime(2026, 10, 17, 12, tzinfo=timezone.utc)


def _r(k, h, andrad):
    return {"andrad": andrad, "hash": h, "pmid": None}


def test_main_vinner_och_forsta_synken_ger_development():
    # b ändrades senast i development, men main är sanningen ändå.
    dev = {"a": _r("a", "1", T0), "b": _r("b", "1", T0 + timedelta(hours=1))}
    main = {"a": _r("a", "2", T0 + timedelta(hours=1)), "b": _r("b", "2", T0)}
    plan = synk.planera(dev, main, {}, forsta=False)
    assert sorted(plan["till_dev"]) == ["a", "b"] and not plan["till_main"]
    forsta = synk.planera(dev, main, {}, forsta=True)
    assert sorted(forsta["till_main"]) == ["a", "b"] and not forsta["till_dev"]


def test_development_korningar_stannar_tills_de_flyttas():
    dev = {"ny": _r("ny", "1", T0), "gammal": _r("gammal", "1", T0)}
    main = {"bara_main": _r("bara_main", "1", T0)}
    raderad_i_main = {"gammal": T0 + timedelta(minutes=5)}
    plan = synk.planera(dev, main, raderad_i_main, forsta=False)
    assert not plan["till_main"] and not plan["radera_main"]  # main skrivs aldrig efter första synken
    assert plan["radera_dev"] == ["gammal"]  # main raderade den
    assert plan["till_dev"] == ["bara_main"]
    # Första synken raderar aldrig och för över allt från development.
    forsta = synk.planera(dev, main, raderad_i_main, forsta=True)
    assert not forsta["radera_dev"] and sorted(forsta["till_main"]) == ["gammal", "ny"]


# -- Development före main (Anton 2026-11-16) -----------------------------------
#
# En migration körs i development vid pushen och i main först vid releasen.
# Kravet på exakt samma version stoppade synken hela den tiden: 2026-11-10 till
# 16 stod den röd för att 115 bara fanns i development.

M114 = "20261025090000_114_kampanj_id"
M115 = "20261110090000_115_lasvagsindex"
M116 = "20261115090000_116_demolank_och_svarsklass"


def test_development_far_ligga_fore_main_men_inte_tvartom():
    assert synk.schemalage({M114, M115}, {M114, M115}) == ([], [])
    assert synk.schemalage({M114, M115, M116}, {M114}) == ([M115, M116], [])
    assert synk.schemalage({M114}, {M114, M115}) == ([], [M115])


def test_gamla_liggarposter_under_bytta_namn_ar_inget_schema_som_skiljer():
    # Developments liggare bär poster som main saknar under samma namn (056,
    # 066, 092, sedda 2026-11-16). De ligger under den högsta versionen i båda
    # miljöerna och får varken stoppa synken eller räknas som "före".
    dev = {"056_orgnr_for_current_tenant", "20260919100000_066_rls_nullif_vakt", M114, M115}
    main = {"056_orgnr", M114, M115}
    assert synk.schemalage(dev, main) == ([], [])


def test_kolumnjamforelsen_skiljer_egna_kolumner_fran_det_som_inte_gar_att_spegla():
    gemensam = {"id": ("uuid", False), "body": ("text", False)}
    dev = {**gemensam, "svarsklass": ("text", False), "nyckel": ("text", True)}
    assert synk.jamfor_kolumner(dev, gemensam) == (["svarsklass", "nyckel"], [], [])
    # Main före development, eller en ändrad typ, går inte att spegla.
    assert synk.jamfor_kolumner(gemensam, {**gemensam, "ny": ("text", False)}) == ([], ["ny"], [])
    assert synk.jamfor_kolumner(gemensam, {"id": ("uuid", False), "body": ("jsonb", False)}) == ([], [], ["body"])


class _Markor:
    """En databasmarkör som minns frågorna och svarar ur en kö."""

    def __init__(self, svar=()):
        self.fragor: list[tuple[str, tuple]] = []
        self._svar = list(svar)

    def execute(self, sql, params=()):
        self.fragor.append((" ".join(sql.split()), params))

    def fetchone(self):
        return self._svar.pop(0)

    def fetchall(self):
        return self._svar.pop(0)

    def inserts(self):
        return [f for f, _ in self.fragor if f.startswith("insert into")]


def test_utan_egna_kolumner_skrivs_hela_raden_som_forut():
    kalla = _Markor([[("a", '{"id": "a", "body": "x"}')]])
    mal = _Markor([("uuid",), (["id", "body"],)])
    assert synk.skriv(kalla, mal, "t", ["id"], ["a"], []) == []
    assert mal.inserts() == [
        'insert into public.t ("id", "body") select "id", "body" '
        "from jsonb_populate_recordset(null::public.t, %s::jsonb)"
    ]
    assert not any("jsonb_build_object" in f for f, _ in mal.fragor)


def test_med_egna_kolumner_behaller_befintliga_rader_sina_varden_och_nya_far_standard():
    kalla = _Markor([[("a", '{"id": "a", "body": "ny"}'), ("b", '{"id": "b", "body": "ny"}')]])
    # Målet: nyckelns typ, de skrivbara kolumnerna, och sedan de sammanslagna
    # raderna för de nycklar som redan finns där (bara a).
    mal = _Markor([("uuid",), (["id", "body", "svarsklass"],), [("a", '{"id": "a", "body": "ny", "svarsklass": "positivt"}')]])
    assert synk.skriv(kalla, mal, "t", ["id"], ["a", "b"], [], egna=["svarsklass", "genererad"]) == []
    sammanslagning = next(f for f, _ in mal.fragor if "jsonb_build_object" in f)
    assert "jsonb_build_object('svarsklass', x.\"svarsklass\")" in sammanslagning
    # Läsningen av de egna värdena sker före första borttagningen.
    ordning = [f for f, _ in mal.fragor]
    assert ordning.index(sammanslagning) < next(i for i, f in enumerate(ordning) if f.startswith("delete"))
    alla, gemensamma = mal.inserts()
    assert '("id", "body", "svarsklass")' in alla and '("id", "body")' in gemensamma
    # Rad a skrivs med sitt behållna värde, rad b med bara källans kolumner.
    varden = [p[0] for f, p in mal.fragor if f.startswith("insert into")]
    assert '"svarsklass": "positivt"' in varden[0] and '"id": "b"' in varden[1] and "svarsklass" not in varden[1]


def test_den_skyddade_uteslutningslistan_speglas_aldrig():
    """Kundens kundlista ska inte finnas i testmiljön (P10, migration 200):
    summorna och saltet står inte bland de synkade tabellerna, och en skyddad
    lista räknas som en rad som aldrig synkas. Den som lägger tabellerna i
    SYNK fäller testet och får läsa docs/plan-buddy/p10.md först."""
    assert "uteslutning_summor" not in synk.SYNK
    assert "uteslutning_salt" not in synk.SYNK
    assert "skyddad" in synk.SYNK["lead_lists"]
    # Supportåtkomsten (migration 201) är kundens beslut i produktionen och
    # hör inte heller hemma i en spegel.
    assert "ss_supportatkomst" not in synk.SYNK


def test_kontaktens_kalla_behalls_bara_nar_adressen_ar_densamma():
    """Granskningen K5: när 203 bara är körd i development behöll developments rad
    kontakt_kalla='kaspr' medan contact_email skrevs över från main. Källan, tiden och
    profilen följer adressen: de behålls bara om målets adress är källans."""
    kalla = _Markor([[("a", '{"id": "a", "contact_email": "info@bolaget.test"}')]])
    mal = _Markor([("uuid",), (["id", "contact_email", "kontakt_kalla", "kontakt_hamtad_at", "kontakt_profil_url", "svarsklass"],),
                   [("a", '{"id": "a", "contact_email": "info@bolaget.test", "kontakt_kalla": null}')]])
    egna = ["kontakt_kalla", "kontakt_hamtad_at", "kontakt_profil_url", "svarsklass"]
    assert synk.skriv(kalla, mal, "prospects", ["id"], ["a"], [], egna=egna) == []
    sammanslagning = next(f for f, _ in mal.fragor if "jsonb_build_object" in f)
    for falt in ("kontakt_kalla", "kontakt_hamtad_at", "kontakt_profil_url"):
        assert (
            f"'{falt}', case when x.\"contact_email\" is not distinct from (s.rad ->> 'contact_email') "
            f"then x.\"{falt}\" end"
        ) in sammanslagning
    # En egen kolumn utan bindning behålls som förut.
    assert "'svarsklass', x.\"svarsklass\"" in sammanslagning
    # Bindningen gäller bara prospects; samma kolumnnamn i en annan tabell rörs inte.
    mal2 = _Markor([("uuid",), (["id", "kontakt_kalla"],), []])
    synk.skriv(_Markor([[("a", '{"id": "a"}')]]), mal2, "t", ["id"], ["a"], [], egna=["kontakt_kalla"])
    assert "'kontakt_kalla', x.\"kontakt_kalla\"" in next(f for f, _ in mal2.fragor if "jsonb_build_object" in f)


# -- Main är sanningen i allt (Anton 2026-12-07) -----------------------------------


def _t(h, andrad, tenant="k1"):
    return {"andrad": andrad, "hash": h, "pmid": None, "tenant": tenant}


def test_en_andring_i_development_star_kvar_inom_fonstret_och_skrivs_over_efter():
    nu = T0 + timedelta(days=10)
    kvar = synk.fonster(nu, {}, ttl_timmar=48)
    farsk = nu - timedelta(hours=2)
    gammal = nu - timedelta(hours=49)
    dev = {"a": _t("1", farsk), "b": _t("1", gammal), "c": _t("1", None)}
    main = {k: _t("2", T0) for k in dev}
    plan = synk.planera(dev, main, {}, forsta=False, kvar=kvar)
    assert sorted(plan["till_dev"]) == ["b", "c"]


def test_main_som_andrats_efter_development_vinner_direkt():
    nu = T0 + timedelta(days=1)
    kvar = synk.fonster(nu, {}, ttl_timmar=48)
    dev = {"a": _t("1", nu - timedelta(hours=3))}
    main = {"a": _t("2", nu - timedelta(hours=1))}
    assert synk.planera(dev, main, {}, forsta=False, kvar=kvar)["till_dev"] == ["a"]


def test_rader_bara_i_development_raderas_nar_fonstret_gatt_ut():
    nu = T0 + timedelta(days=10)
    kvar = synk.fonster(nu, {}, ttl_timmar=48)
    dev = {"ny": _t("1", nu - timedelta(hours=1)), "gammal": _t("1", nu - timedelta(days=5)),
           "utan_tid": _t("1", None)}
    plan = synk.planera(dev, {}, {}, forsta=False, kvar=kvar)
    assert sorted(plan["radera_dev"]) == ["gammal", "utan_tid"]


def test_forlangning_per_kund_och_for_alla():
    nu = T0 + timedelta(days=10)
    gammal = nu - timedelta(days=5)
    dev = {"a": _t("1", gammal, "k1"), "b": _t("1", gammal, "k2")}
    per_kund = synk.planera(dev, {}, {}, forsta=False, kvar=synk.fonster(nu, {"k1": nu + timedelta(hours=1)}))
    assert per_kund["radera_dev"] == ["b"]
    alla = synk.planera(dev, {}, {}, forsta=False, kvar=synk.fonster(nu, {None: nu + timedelta(hours=1)}))
    assert alla["radera_dev"] == []
    utgangen = synk.planera(dev, {}, {}, forsta=False, kvar=synk.fonster(nu, {"k1": nu - timedelta(hours=1)}))
    assert sorted(utgangen["radera_dev"]) == ["a", "b"]


def test_utan_fonster_galler_den_gamla_regeln():
    dev = {"a": _t("1", T0 - timedelta(days=30))}
    assert synk.planera(dev, {}, {}, forsta=False)["radera_dev"] == []


def test_hemligheter_kopplingar_och_den_skyddade_listan_speglas_aldrig():
    """Development ska aldrig kunna läsa en kunds brevlåda, anropa kundens
    system eller se den skyddade kundlistan (P10)."""
    for t in ("ss_mailboxes", "ss_integrations", "ss_channel_connections", "kalenderkopplingar",
              "crm_anslutningar", "crm_webhooks", "ss_api_keys",
              "uteslutning_summor", "uteslutning_salt", "ss_supportatkomst"):
        assert t not in synk.SPEGLAS and t in synk.EJ_SPEGLAS
    assert not set(synk.SPEGLAS) & set(synk.EJ_SPEGLAS)
    assert "skyddad" in synk.SPEGLAS["lead_lists"]


def test_medlemsinsyn_speglas_inte_eftersom_den_saknar_tenant_id():
    """Migration 196: medlemsinsyn har workspace_id, inte tenant_id. I KONFIG
    fällde den synken med 'x.tenant_id does not exist' så snart tabellen
    fanns i båda miljöerna (2026-12-06)."""
    assert "medlemsinsyn" not in synk.SPEGLAS and "medlemsinsyn" in synk.EJ_SPEGLAS
    assert "medlemsinsyn" not in synk.TENANTKOLUMN


def test_kunden_sjalv_speglas_med_sin_nyckelkolumn():
    assert "ss_tenants" in synk.KONFIG and synk.TENANTKOLUMN["ss_tenants"] == "id"


def test_migration_206_bar_samma_tabeller_som_konfig():
    """Triggrarna (synk_andrad_at, raderingsloggen) ska finnas på varje tabell
    som speglas som kundens uppsättning, annars blir fönstret fel."""
    sql = next((Path(__file__).resolve().parents[1] / "db" / "migrations").glob("*_206_spegeln_foljer_main.sql"))
    text = sql.read_text(encoding="utf-8")
    for t in set(synk.KONFIG) - synk.UTAN_FONSTER:
        assert f"'{t}'" in text, t


def test_arbetsytans_nyckel_gors_giltig_i_development_utan_att_nyckeltabellen_speglas():
    """Buddy 2026-12-11: arbetsytan och dess nyckel speglades, men utan rad i
    developments ss_api_keys svarade backenden "Ogiltig API-nyckel"."""
    assert "ss_api_keys" in synk.EJ_SPEGLAS and "workspace_tenant_keys" in synk.KONFIG
    sql = " ".join(synk.ARBETSYTENYCKLAR_SQL.split())
    # Kontrollsumman som backenden slår upp (sha256 i hex), bara för en kund som finns.
    assert "encode(sha256(convert_to(k.api_key, 'UTF8')), 'hex')" in sql
    assert "join public.ss_tenants t on t.id = k.ss_tenant_id" in sql
    # En rad som redan finns rörs inte: en spärrad nyckel förblir spärrad.
    assert sql.endswith("on conflict (key_hash) do nothing") and "update" not in sql.lower()

    class Markor:
        rowcount = 3

        def execute(self, fraga):
            self.fraga = fraga

    dc = Markor()
    assert synk.sakra_arbetsytenycklar(dc) == 3 and dc.fraga == synk.ARBETSYTENYCKLAR_SQL


# -- Tunga tabeller jämförs på stämpeln (Anton 2026-12-13) ----------------------
#
# Hela agent_runs (~1 GB stora fält per databas) lästes var tionde minut, och
# Postgres höll tabellen i minnet dygnet runt: hälften av Railway-räkningen.
# Kravet: lika träffsäker, varje ändrad rad ska fortfarande hittas.


def _s(andrad, tenant="k1"):
    return {"andrad": andrad, "hash": None, "pmid": None, "tenant": tenant}


def test_bara_rader_med_olika_eller_saknad_stampel_lases():
    dev = {"lika": _s(T0), "olika": _s(T0), "tom_dev": _s(None), "tom_main": _s(T0), "bara_dev": _s(T0)}
    main = {"lika": _s(T0), "olika": _s(T0 + timedelta(microseconds=1)), "tom_dev": _s(T0),
            "tom_main": _s(None), "bara_main": _s(T0)}
    # En mikrosekunds skillnad räcker; rader i bara en miljö behöver inget innehåll.
    assert synk.att_jamfora(dev, main) == ["olika", "tom_dev", "tom_main"]


def test_stampeljamforelsen_ger_samma_plan_som_att_lasa_allt():
    """Samma rader läses på två sätt: allt innehåll (som förut) och på
    stämpeln. Planen ska bli densamma, med och utan 48-timmarsfönstret."""
    nu = T0 + timedelta(days=10)
    fall = {
        # nyckel: (dev (stämpel, innehåll) eller None, main (stämpel, innehåll) eller None)
        "orord": ((T0, "a"), (T0, "a")),
        "andrad_i_main": ((T0, "a"), (T0 + timedelta(days=9), "b")),
        "omskriven_i_main_lika": ((T0, "a"), (T0 + timedelta(days=9), "a")),
        "andrad_i_dev_farsk": ((nu - timedelta(hours=1), "x"), (T0, "a")),
        "andrad_i_dev_gammal": ((T0 + timedelta(days=1), "x"), (T0, "a")),
        "ny_i_main": (None, (T0, "a")),
        "ny_i_dev_farsk": ((nu - timedelta(hours=2), "a"), None),
        "ny_i_dev_gammal": ((T0, "a"), None),
        "raderad_i_main": ((T0, "a"), None),
        "stampel_saknas": ((None, "a"), (None, "b")),
    }
    rad_main = {"raderad_i_main": T0 + timedelta(days=2)}

    def fullt(sida):
        return {k: {"andrad": v[sida][0], "hash": v[sida][1], "pmid": None, "tenant": "k1"}
                for k, v in fall.items() if v[sida]}

    for kvar in (None, synk.fonster(nu, {})):
        facit = synk.planera(fullt(0), fullt(1), rad_main, forsta=False, kvar=kvar)
        d = {k: _s(r["andrad"]) for k, r in fullt(0).items()}
        m = {k: _s(r["andrad"]) for k, r in fullt(1).items()}
        lasta = synk.att_jamfora(d, m)
        assert "orord" not in lasta
        hd = {k: fullt(0)[k]["hash"] for k in lasta}
        hm = {k: fullt(1)[k]["hash"] for k in lasta}
        synk.satt_hashar(d, m, lasta, hd, hm)
        plan = synk.planera(d, m, rad_main, forsta=False, kvar=kvar)
        assert {k: sorted(v) for k, v in plan.items()} == {k: sorted(v) for k, v in facit.items()}, kvar


def test_en_rad_som_forsvinner_mellan_fragorna_raknas_som_andrad():
    d, m = {"a": _s(T0)}, {"a": _s(T0 + timedelta(seconds=1))}
    synk.satt_hashar(d, m, ["a"], {}, {})
    assert d["a"]["hash"] != m["a"]["hash"]


def test_stamplarna_lases_utan_radens_innehall():
    cur = _Markor([(True,), [("a", T0, "pm1", "k1")]])
    assert synk.stamplar(cur, "ss_emails", ["id"], ["k1"]) == {
        "a": {"andrad": T0, "hash": None, "pmid": "pm1", "tenant": "k1"}}
    fraga = cur.fragor[-1][0]
    # to_jsonb(x) hade hämtat de stora fälten; provfiltret gäller som förut.
    assert "to_jsonb" not in fraga and "x.synk_andrad_at" in fraga and "x.is_test" in fraga
    assert "x.provider_message_id::text" in fraga


def test_innehallet_lases_med_samma_hash_som_forut():
    cur = _Markor([("uuid",), [("a", "h1")]])
    assert synk.hashar(cur, "agent_runs", ["id"], ["a"], utan=["ny_kolumn"]) == {"a": "h1"}
    fraga, params = cur.fragor[-1]
    assert synk._HASH in fraga and params == (["ny_kolumn"], ["a"])
    assert "x.id = any(%s::uuid[])" in fraga  # primärnyckelns index
    assert synk.hashar(_Markor(), "agent_runs", ["id"], []) == {}


def test_stampeln_anvands_bara_for_tunga_tabeller_med_paslagen_trigger():
    tung, latt = synk.TUNG_TOAST_BYTE, 1024
    assert synk.stampellage(_Markor([(tung, True, True)]), _Markor([(latt, True, True)]), "t") == (True, None)
    # Lätt i båda: allt läses som förut, utan varning.
    assert synk.stampellage(_Markor([(latt, True, True)]), _Markor([(latt, True, True)]), "t") == (False, None)
    # Triggern avslagen eller stämpeln saknas i någon databas: allt läses, med varning.
    pa, varning = synk.stampellage(_Markor([(tung, True, True)]), _Markor([(tung, True, False)]), "t")
    assert not pa and "main" in varning
    pa, varning = synk.stampellage(_Markor([(tung, False, True)]), _Markor([(tung, True, True)]), "t")
    assert not pa and "development" in varning
    # Avslagen trigger räknas inte: bara O (vanligt läge) och A (alltid).
    dc = _Markor([(tung, True, True)])
    synk.stampellage(dc, _Markor([(tung, True, True)]), "t")
    assert "g.tgname = 'synk_markera' and g.tgenabled in ('O', 'A')" in dc.fragor[0][0]


def test_snajps_egna_kunskapsbaser_speglas_inte():
    """Kunskapsbaserna för Snajps egna kunder (`snajp` och hjälpens `snajp-hjalp`) ägs av
    filerna och synkas vid varje uppstart (snajp-support/app/tenants/egen_kb.py). Speglades
    de hade mains äldre artiklar kommit tillbaka i development efter varje uppstart, och
    developments egna raderats när fönstret gått ut. Villkoret läses på båda sidor, så
    raderna är osynliga för planen: de varken kopieras eller raderas. Övriga kunders
    kunskapsbas speglas som förut."""
    villkor = synk.KONFIG["ss_knowledge_base"]
    assert "'snajp'" in villkor and "'snajp-hjalp'" in villkor and "ss_tenants" in villkor
    for t, v in synk.KONFIG.items():
        if t != "ss_knowledge_base":
            assert v == "false", t
    cur = _Markor([(True,), (False,), [("a", None, "h", None, "k1")]])
    assert set(synk.rader(cur, "ss_knowledge_base", ["id"], ["k1"])) == {"a"}
    assert f"not coalesce(({villkor}), false)" in cur.fragor[-1][0]
