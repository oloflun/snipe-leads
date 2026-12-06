"""Migration 196: roller och insyn (planen P11, docs/plan-buddy/p11.md).

Kör mot en riktig databas som webbens roll, och hoppas över utan
WEB_DATABASE_URL och ADMIN_DATABASE_URL (samma mönster som
test_invite_write_policies.py, vars varningar om falska avslag gäller här
också: medlemmen flyttas uttryckligen till ägarens arbetsyta, och varje
avslag har en positivkontroll bredvid sig).
"""

from __future__ import annotations

import os
import uuid

import asyncpg
import pytest

WEB_URL = os.environ.get("WEB_DATABASE_URL", "")
ADMIN_URL = os.environ.get("ADMIN_DATABASE_URL", "")

pytestmark = pytest.mark.skipif(
    not (WEB_URL and ADMIN_URL),
    reason="Kräver WEB_DATABASE_URL (snajp_web) och ADMIN_DATABASE_URL (ägarroll).",
)


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _agare(admin: asyncpg.Connection) -> tuple[str, str]:
    row = await admin.fetchrow("select id, workspace_id from public.profiles where role = 'owner' limit 1")
    if row is None:
        pytest.skip("Kräver minst en ägare i databasen.")
    return str(row["id"]), str(row["workspace_id"])


async def _medlem(admin: asyncpg.Connection, workspace_id: str, roll: str) -> tuple[str, str]:
    medlem_id = str(uuid.uuid4())
    adress = f"kim-{medlem_id[:8]}@exempelbolaget.test"
    await admin.execute(
        "insert into auth.users (id, email, raw_user_meta_data) values ($1, $2, jsonb_build_object('full_name', 'Kim Exempel'))",
        medlem_id, adress,
    )
    await admin.execute(
        "update public.profiles set workspace_id = $1, role = $3 where id = $2", workspace_id, medlem_id, roll
    )
    return medlem_id, adress


async def _bort(admin: asyncpg.Connection, *ids: str) -> None:
    for i in ids:
        await admin.execute("delete from public.profiles where id = $1", i)
        await admin.execute("delete from auth.users where id = $1", i)


@pytest.mark.anyio
async def test_admin_bjuder_in_men_ingen_bjuder_in_en_agare():
    admin = await asyncpg.connect(ADMIN_URL)
    web = await asyncpg.connect(WEB_URL)
    medlem_id = None
    try:
        _, arbetsyta = await _agare(admin)
        medlem_id, _ = await _medlem(admin, arbetsyta, "admin")
        tx = web.transaction()
        await tx.start()
        try:
            await web.execute("select set_config('app.user_id', $1, true)", medlem_id)
            assert await web.fetchval("select public.current_workspace_id() = $1::uuid", arbetsyta)
            await web.execute(
                "insert into public.workspace_invites (email, workspace_id, role) values ($1, $2, 'saljare')",
                f"ny-{uuid.uuid4().hex[:8]}@exempelbolaget.test", arbetsyta,
            )
            with pytest.raises(asyncpg.InsufficientPrivilegeError):
                await web.execute(
                    "insert into public.workspace_invites (email, workspace_id, role) values ($1, $2, 'owner')",
                    f"ny-{uuid.uuid4().hex[:8]}@exempelbolaget.test", arbetsyta,
                )
        finally:
            await tx.rollback()
    finally:
        if medlem_id:
            await _bort(admin, medlem_id)
        await web.close()
        await admin.close()


@pytest.mark.anyio
async def test_rollbytet_provas_i_databasen():
    admin = await asyncpg.connect(ADMIN_URL)
    web = await asyncpg.connect(WEB_URL)
    ids: list[str] = []
    try:
        agare_id, arbetsyta = await _agare(admin)
        saljare_id, _ = await _medlem(admin, arbetsyta, "saljare")
        ids.append(saljare_id)
        lasare_id, _ = await _medlem(admin, arbetsyta, "viewer")
        ids.append(lasare_id)
        tx = web.transaction()
        await tx.start()
        try:
            # Säljaren hanterar inte teamet.
            await web.execute("select set_config('app.user_id', $1, true)", saljare_id)
            assert await web.fetchval("select public.satt_medlemsroll($1, 'admin')", lasare_id) == "nekad"
            assert await web.fetchval("select public.satt_medlemsroll($1, 'admin')", saljare_id) == "nekad"

            await web.execute("select set_config('app.user_id', $1, true)", agare_id)
            assert await web.fetchval("select public.satt_medlemsroll($1, 'owner')", lasare_id) == "okand_roll"
            assert await web.fetchval("select public.satt_medlemsroll($1, 'admin')", agare_id) == "sig_sjalv"
            assert await web.fetchval("select public.satt_medlemsroll($1, 'admin')", str(uuid.uuid4())) == "finns_inte"
            assert await web.fetchval("select public.satt_medlemsroll($1, 'saljare')", lasare_id) == "ok"
            # Positivkontrollen, i samma transaktion så att inget lämnas kvar.
            assert await web.fetchval("select role from public.profiles where id = $1", lasare_id) == "saljare"
        finally:
            await tx.rollback()
    finally:
        await _bort(admin, *ids)
        await web.close()
        await admin.close()


@pytest.mark.anyio
async def test_insynen_lases_av_medlemmen_och_skrivs_av_den_som_hanterar_teamet():
    admin = await asyncpg.connect(ADMIN_URL)
    web = await asyncpg.connect(WEB_URL)
    ids: list[str] = []
    try:
        agare_id, arbetsyta = await _agare(admin)
        saljare_id, _ = await _medlem(admin, arbetsyta, "saljare")
        ids.append(saljare_id)
        annan_id, _ = await _medlem(admin, arbetsyta, "saljare")
        ids.append(annan_id)
        tx = web.transaction()
        await tx.start()
        try:
            await web.execute("select set_config('app.user_id', $1, true)", agare_id)
            for medlem in (saljare_id, annan_id):
                await web.execute(
                    "insert into public.medlemsinsyn (workspace_id, anvandare, produkter, bara_tilldelade) values ($1, $2, $3, true)",
                    arbetsyta, medlem, [str(uuid.uuid4())],
                )
            await web.execute("select set_config('app.user_id', $1, true)", saljare_id)
            # Den egna raden syns, den andras inte.
            synliga = await web.fetch("select anvandare from public.medlemsinsyn where workspace_id = $1", arbetsyta)
            assert [str(r["anvandare"]) for r in synliga] == [saljare_id]
            # Säljaren skriver inte sin egen insyn. RLS ger noll rader, inte ett fel.
            status = await web.execute(
                "update public.medlemsinsyn set produkter = null where workspace_id = $1 and anvandare = $2",
                arbetsyta, saljare_id,
            )
            assert status.endswith(" 0"), status
        finally:
            await tx.rollback()
    finally:
        await _bort(admin, *ids)
        await web.close()
        await admin.close()


@pytest.mark.anyio
async def test_medlemmens_insyn_satts_pa_id_och_adressen_stannar_i_databasen():
    admin = await asyncpg.connect(ADMIN_URL)
    web = await asyncpg.connect(WEB_URL)
    ids: list[str] = []
    try:
        agare_id, arbetsyta = await _agare(admin)
        saljare_id, _ = await _medlem(admin, arbetsyta, "saljare")
        ids.append(saljare_id)
        admin_id, _ = await _medlem(admin, arbetsyta, "admin")
        ids.append(admin_id)
        produkt = str(uuid.uuid4())
        tx = web.transaction()
        await tx.start()
        try:
            # Säljaren sätter ingen insyn, inte ens sin egen.
            await web.execute("select set_config('app.user_id', $1, true)", saljare_id)
            assert await web.fetchval(
                "select public.satt_medlemsinsyn($1, $2::uuid[], true, false)", saljare_id, [produkt]
            ) == "nekad"
            assert await web.fetch("select * from public.medlemmarnas_insyn()") == []

            await web.execute("select set_config('app.user_id', $1, true)", agare_id)
            assert await web.fetchval(
                "select public.satt_medlemsinsyn($1, $2::uuid[], true, true)", admin_id, [produkt]
            ) == "ser_allt"
            assert await web.fetchval(
                "select public.satt_medlemsinsyn($1, null, false, false)", str(uuid.uuid4())
            ) == "finns_inte"
            assert await web.fetchval(
                "select public.satt_medlemsinsyn($1, $2::uuid[], true, true)", saljare_id, [produkt]
            ) == "ok"
            rader = await web.fetch("select * from public.medlemmarnas_insyn() where medlem = $1", saljare_id)
            assert len(rader) == 1 and [str(p) for p in rader[0]["produkter"]] == [produkt]
            assert rader[0]["bara_tilldelade"] is True and rader[0]["far_kora_iris"] is True
            assert "email" not in rader[0].keys()
            # Positivkontrollen: raden står på medlemmens id, inte på adressen.
            rad = await web.fetchrow(
                "select bara_tilldelade, email from public.medlemsinsyn where workspace_id = $1 and anvandare = $2",
                arbetsyta, saljare_id,
            )
            assert rad["bara_tilldelade"] is True and rad["email"] is None
        finally:
            await tx.rollback()
    finally:
        await _bort(admin, *ids)
        await web.close()
        await admin.close()


@pytest.mark.anyio
async def test_inbjudan_loses_in_bara_med_lankens_token():
    """Granskningen S3: adressen ensam löser inte in en inbjudan, bara hashen
    av token ur länken, och bland två öppna vinner den nyaste."""
    import hashlib

    admin = await asyncpg.connect(ADMIN_URL)
    ids: list[str] = []
    arbetsytor: list[str] = []
    try:
        _, arbetsyta = await _agare(admin)
        hash_ = hashlib.sha256(b"token-ur-lanken").hexdigest()
        for namn in ("utan", "med"):
            adress = f"{namn}-{uuid.uuid4().hex[:8]}@exempelbolaget.test"
            await admin.execute(
                "insert into public.workspace_invites (email, workspace_id, role, token_hash) values ($1, $2, 'saljare', $3)",
                adress, arbetsyta, hash_,
            )
            medlem = str(uuid.uuid4())
            ids.append(medlem)
            meta = {"utan": "jsonb_build_object('full_name', 'Kim Exempel')",
                    "med": "jsonb_build_object('full_name', 'Kim Exempel', 'inbjudan', $3::text)"}[namn]
            await admin.execute(
                f"insert into auth.users (id, email, raw_user_meta_data) values ($1, $2, {meta})",
                *((medlem, adress, hash_) if namn == "med" else (medlem, adress)),
            )
            rad = await admin.fetchrow("select workspace_id, role from public.profiles where id = $1", medlem)
            if namn == "utan":
                # Adressen ensam: en egen arbetsyta som ägare, inbjudan står kvar öppen.
                assert str(rad["workspace_id"]) != arbetsyta and rad["role"] == "owner"
                arbetsytor.append(str(rad["workspace_id"]))
                assert await admin.fetchval(
                    "select accepted_at is null from public.workspace_invites where email = $1", adress)
            else:
                assert str(rad["workspace_id"]) == arbetsyta and rad["role"] == "saljare"
                assert await admin.fetchval(
                    "select accepted_at is not null from public.workspace_invites where email = $1", adress)
    finally:
        await _bort(admin, *ids)
        for a in arbetsytor:
            await admin.execute("delete from public.workspaces where id = $1", a)
        await admin.execute("delete from public.workspace_invites where email like 'utan-%@exempelbolaget.test' or email like 'med-%@exempelbolaget.test'")
        await admin.close()


@pytest.mark.anyio
async def test_insynen_foljer_med_nar_inbjudan_loses_in_och_overlever_ett_byte_av_adress():
    """Granskningen av samlingsgrenen, S3: inbjudans insyn står på adressen
    tills inbjudan löses in, sedan på medlemmens id. Byter plattformsadmin
    medlemmens inloggningsmejl (185) har medlemmen samma insyn, och en ny
    person med den gamla adressen ärver den inte."""
    import hashlib

    admin = await asyncpg.connect(ADMIN_URL)
    web = await asyncpg.connect(WEB_URL)
    ids: list[str] = []
    gammal = f"insyn-{uuid.uuid4().hex[:8]}@exempelbolaget.test"
    try:
        agare_id, arbetsyta = await _agare(admin)
        produkt = str(uuid.uuid4())
        hash_ = hashlib.sha256(b"token-for-insynen").hexdigest()
        await admin.execute(
            "insert into public.workspace_invites (email, workspace_id, role, token_hash) values ($1, $2, 'saljare', $3)",
            gammal, arbetsyta, hash_,
        )
        await admin.execute(
            "insert into public.medlemsinsyn (workspace_id, email, produkter, bara_tilldelade, far_kora_iris) "
            "values ($1, $2, $3, true, true)",
            arbetsyta, gammal, [produkt],
        )
        medlem = str(uuid.uuid4())
        ids.append(medlem)
        await admin.execute(
            "insert into auth.users (id, email, raw_user_meta_data) "
            "values ($1, $2, jsonb_build_object('full_name', 'Kim Exempel', 'inbjudan', $3::text))",
            medlem, gammal, hash_,
        )
        rad = await admin.fetchrow(
            "select anvandare, email from public.medlemsinsyn where workspace_id = $1 and (anvandare = $2 or email = $3)",
            arbetsyta, medlem, gammal,
        )
        assert str(rad["anvandare"]) == medlem and rad["email"] is None, "raden flyttades inte till id:t"

        # Plattformsadmin byter adressen (185 gör samma update).
        ny = f"bytt-{uuid.uuid4().hex[:8]}@exempelbolaget.test"
        await admin.execute("update auth.users set email = $2 where id = $1", medlem, ny)

        tx = web.transaction()
        await tx.start()
        try:
            await web.execute("select set_config('app.user_id', $1, true)", medlem)
            egen = await web.fetch(
                "select produkter, bara_tilldelade, far_kora_iris from public.medlemsinsyn "
                "where workspace_id = $1 and anvandare = $2",
                arbetsyta, medlem,
            )
            assert len(egen) == 1 and [str(p) for p in egen[0]["produkter"]] == [produkt]
            assert egen[0]["bara_tilldelade"] is True and egen[0]["far_kora_iris"] is True
            await web.execute("select set_config('app.user_id', $1, true)", agare_id)
            listan = await web.fetch("select medlem from public.medlemmarnas_insyn() where medlem = $1", medlem)
            assert len(listan) == 1
        finally:
            await tx.rollback()
        # Den gamla adressen bär ingen insyn längre.
        assert await admin.fetchval(
            "select count(*) from public.medlemsinsyn where workspace_id = $1 and email = $2", arbetsyta, gammal
        ) == 0
    finally:
        await _bort(admin, *ids)
        await admin.execute("delete from public.workspace_invites where email = $1", gammal)
        await admin.execute("delete from public.medlemsinsyn where email = $1", gammal)
        await web.close()
        await admin.close()
