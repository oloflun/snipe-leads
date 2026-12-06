"""Migration 196 (planen P11, docs/plan-buddy/p11.md): roller och insyn.

Filen är additiv: inga tabeller eller kolumner tas bort och inga rader raderas.
Varje ny tabell och kolumn skapas med `if not exists`. De två policyer på
workspace_invites som 032 skapade för ägaren ersätts av policyer för ägare och
admin under nya namn; det är de enda drop som inte skapas igen med samma namn.

Synken main → development (scripts/railway_synk.py:SYNK): `medlemsinsyn` hör
till identiteterna, som `profiles` och `workspace_invites`, och synkas inte.
`prospects` synkas, och den nya kolumnen följer med."""

import importlib.util
import re
from pathlib import Path

ROT = Path(__file__).resolve().parents[1]
FIL = ROT / "db" / "migrations" / "20261206100000_196_roller_och_insyn.sql"
ERSATTA_POLICYER = {"workspace_owners_write_invites", "workspace_owners_delete_invites"}


def _sql() -> str:
    return re.sub(r"--[^\n]*", "", FIL.read_text(encoding="utf-8")).lower()


def test_numret_ar_spar_c_s_och_unikt():
    filer = [p.name for p in (ROT / "db" / "migrations").glob("*_196_*.sql")]
    assert filer == [FIL.name]


def test_filen_ar_additiv():
    sql = _sql()
    assert not re.search(r"\bdrop\s+(table|column|schema|index)\b", sql)
    assert not re.search(r"\bdelete\s+from\b|\btruncate\b", sql)
    for slag, namn in re.findall(r"\bdrop\s+(constraint|policy)\s+if\s+exists\s+(\w+)", sql):
        if namn in ERSATTA_POLICYER:
            continue
        assert re.search(rf"\b(add\s+constraint|create\s+policy)\s+{namn}\b", sql), (slag, namn)


def test_tabeller_och_kolumner_skapas_bara_om_de_saknas():
    sql = _sql()
    assert re.search(r"create\s+table\s+if\s+not\s+exists\s+public\.medlemsinsyn\b", sql)
    assert not re.search(r"create\s+table\s+(?!if\s+not\s+exists)", sql)
    assert not re.search(r"add\s+column\s+(?!if\s+not\s+exists)", sql)
    assert re.search(r"add\s+column\s+if\s+not\s+exists\s+ansvarig_anvandare\s+uuid", sql)


def test_insynen_har_radniva_skydd_och_ingen_bjuder_in_en_agare():
    sql = _sql()
    assert "alter table public.medlemsinsyn enable row level security" in sql
    assert "alter table public.medlemsinsyn force row level security" in sql
    insert = re.search(r"create policy workspace_team_write_invites.*?;", sql, re.S).group(0)
    assert "role in ('admin', 'saljare', 'viewer')" in insert
    assert "owner" not in insert


def test_rollerna_i_sql_foljer_rolltabellen():
    """Rollerna som hanterar teamet i databasen är de lagrade värden som
    app/roller.py ger handlingen `team`."""
    spec = importlib.util.spec_from_file_location("roller", ROT / "snajp-support" / "app" / "roller.py")
    roller = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(roller)
    team = {lagrat for lagrat, roll in roller.LAGRAT.items() if roller.far(roll, "team")}
    funktion = re.search(r"function public\.current_user_kan_hantera_team\(\).*?\$\$;", _sql(), re.S).group(0)
    i_sql = set(re.findall(r"'(\w+)'", re.search(r"role in \(([^)]*)\)", funktion).group(1)))
    assert i_sql == team
    nya = set(re.findall(r"'(\w+)'", re.search(r"ny_roll not in \(([^)]*)\)", _sql()).group(1)))
    assert nya == {lagrat for lagrat, roll in roller.LAGRAT.items() if roll != "agare"} - {"member"}


def test_medlemmens_insyn_gar_genom_funktioner_som_provar_teamratten():
    """Adressen lämnar aldrig auth-schemat: insynen för en medlem skrivs och
    läses på medlemmens id, och bara den som hanterar teamet når den."""
    sql = _sql()
    for namn in ("satt_medlemsinsyn", "medlemmarnas_insyn"):
        funktion = re.search(rf"function public\.{namn}\(.*?\$\$;", sql, re.S).group(0)
        assert "security definer" in funktion and "set search_path = public, pg_temp" in funktion, namn
        assert "current_user_kan_hantera_team()" in funktion, namn
        assert re.search(rf"revoke execute on function public\.{namn}\(", sql), namn
        assert re.search(rf"grant execute on function public\.{namn}\([^)]*\) to snajp_web", sql), namn
    satt = re.search(r"function public\.satt_medlemsinsyn\(.*?\$\$;", sql, re.S).group(0)
    assert "'ser_allt'" in satt and "on conflict (workspace_id, anvandare) where anvandare is not null do update" in satt


def test_medlemmens_insyn_nycklas_pa_id_och_overlever_ett_byte_av_adress():
    """Granskningen av samlingsgrenen, S3: 185 låter plattformsadmin byta en
    medlems inloggningsmejl. Insynen står därför på medlemmens id; bara en
    inbjudan (som ännu inget konto har) står på adressen, och raden flyttas
    till id:t när inbjudan löses in."""
    sql = _sql()
    tabell = re.search(r"create table if not exists public\.medlemsinsyn \((.*?)\n\);", sql, re.S).group(1)
    assert re.search(r"anvandare\s+uuid\s+references auth\.users\(id\) on delete cascade", tabell)
    assert re.search(r"check \(\(anvandare is null\) <> \(email is null\)\)", tabell), "en nyckel per rad"
    assert "primary key (workspace_id, email)" not in tabell
    assert re.search(r"create unique index if not exists medlemsinsyn_medlem_key\s+on public\.medlemsinsyn \(workspace_id, anvandare\) where anvandare is not null", sql)
    assert re.search(r"create unique index if not exists medlemsinsyn_inbjudan_key\s+on public\.medlemsinsyn \(workspace_id, email\) where email is not null", sql)
    las = re.search(r"create policy medlemsinsyn_las.*?;", sql, re.S).group(0)
    assert "anvandare = nullif(current_setting('app.user_id', true), '')::uuid" in las
    assert "auth.users" not in las, "den egna raden hittas på id, inte på adressen"
    for namn in ("satt_medlemsinsyn", "medlemmarnas_insyn"):
        funktion = re.search(rf"function public\.{namn}\(.*?\$\$;", sql, re.S).group(0)
        assert "auth.users" not in funktion, namn
    assert "i.anvandare = p.id" in re.search(r"function public\.medlemmarnas_insyn\(.*?\$\$;", sql, re.S).group(0)
    inlosen = re.search(r"function public\.ensure_workspace_for_user\(.*?\$\$;", sql, re.S).group(0)
    flytt = re.search(r"update public\.medlemsinsyn\s+set anvandare = target_user, email = null(.*?);", inlosen, re.S)
    assert flytt and "email = lower(user_email)" in flytt.group(1) and "invite.workspace_id" in flytt.group(1)


def test_medlemsinsyn_synkas_inte_och_raderas_med_personen():
    spec = importlib.util.spec_from_file_location("railway_synk", ROT / "scripts" / "railway_synk.py")
    synk = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(synk)
    assert "medlemsinsyn" not in synk.SYNK
    assert "prospects" in synk.SYNK
    spec = importlib.util.spec_from_file_location("gdpr_radera", ROT / "scripts" / "gdpr_radera.py")
    gdpr = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gdpr)
    villkor = {t: k for t, k, _ in gdpr.TABELLER}["medlemsinsyn"]
    # Inbjudans rad på adressen, medlemmens på id:t (auth.users kaskaderar den också).
    assert "lower(email) = lower(%s)" in villkor
    assert "anvandare in (select id from auth.users where lower(email) = lower(%s))" in villkor


def _roller():
    spec = importlib.util.spec_from_file_location("roller", ROT / "snajp-support" / "app" / "roller.py")
    roller = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(roller)
    return roller


def test_arbetsytans_paket_och_namn_provar_rollen_i_databasen():
    """Granskningen M4: onboardingens set_workspace_products och
    set_workspace_name nås med sqlAsUser av varje inloggad medlem. Rollen
    prövas i funktionen, inte bara i serveråtgärden: paketen är betalningens
    (ägaren), namnet är företagets (ägare och admin)."""
    roller = _roller()
    sql = _sql()
    for namn, handling in (("set_workspace_products", "betalning"), ("set_workspace_name", "foretag")):
        funktion = re.search(rf"function public\.{namn}\(.*?\$\$;", sql, re.S)
        assert funktion, f"{namn} skrivs inte om i 196"
        kropp = funktion.group(0)
        assert "security definer" in kropp, namn
        tillatna = {lagrat for lagrat, roll in roller.LAGRAT.items() if roller.far(roll, handling)}
        i_sql = set(re.findall(r"'(\w+)'", re.search(r"roll is null or roll not in \(([^)]*)\)", kropp).group(1)))
        assert i_sql == tillatna, (namn, i_sql, tillatna)
        # Rollen prövas före uppdateringen.
        assert kropp.index("roll not in") < kropp.index("update public.workspaces"), namn
        assert re.search(rf"revoke all on function public\.{namn}\(text(\[\])?\) from public", sql), namn
        assert re.search(rf"grant execute on function public\.{namn}\(text(\[\])?\) to snajp_web", sql), namn


def test_huvudet_sager_att_en_saknad_insynsrad_ar_ingen_insyn():
    """Granskningen S1: insynen faller stängd. Huvudet sade det motsatta."""
    huvud = FIL.read_text(encoding="utf-8").split("\n\n", 1)[0].lower()
    assert "saknas raden har användaren alla produkter" not in huvud
    assert "saknas raden har användaren ingen insyn" in huvud


def test_inbjudan_loses_in_bara_med_lankens_token_och_den_nyaste_vinner():
    """Granskningen S3: kontot skapas utan att adressen bekräftas, så den som
    kände till en inbjuden adress kunde ta platsen. Inbjudan löses nu in bara
    när kontot bär hashen av token ur mejlets länk (raw_user_meta_data),
    och bland flera öppna vinner den nyaste."""
    sql = _sql()
    assert re.search(r"alter table public\.workspace_invites add column if not exists token_hash text", sql)
    funktion = re.search(r"function public\.ensure_workspace_for_user\(.*?\$\$;", sql, re.S)
    assert funktion, "ensure_workspace_for_user skrivs inte om i 196"
    kropp = funktion.group(0)
    assert "raw_user_meta_data->>'inbjudan'" in kropp
    assert re.search(r"token_hash\s*=\s*inbjudan_hash", kropp)
    assert "order by created_at desc" in kropp
    # En inbjudan gäller i 14 dagar (andra granskningen): urvalet har en åldersgräns.
    urval = kropp[kropp.index("from public.workspace_invites"):kropp.index("limit 1")]
    assert re.search(r"created_at\s*>\s*now\(\)\s*-\s*interval '14 days'", urval)
    assert "security definer" in kropp
    assert re.search(r"revoke all on function public\.ensure_workspace_for_user\(uuid, text\) from public, anon, authenticated", sql)


def test_inbjudningsmejlen_har_ett_tak_per_arbetsyta_och_dygn():
    sql = _sql()
    funktion = re.search(r"function public\.rakna_inbjudningsmejl\(.*?\$\$;", sql, re.S)
    assert funktion, "taket saknas"
    kropp = funktion.group(0)
    assert "security definer" in kropp and "current_user_kan_hantera_team()" in kropp
    assert "interval '1 day'" in kropp and "platform_rate_events" in kropp
    assert re.search(r"revoke all on function public\.rakna_inbjudningsmejl\(integer\) from public", sql)
    assert re.search(r"grant execute on function public\.rakna_inbjudningsmejl\(integer\) to snajp_web", sql)
