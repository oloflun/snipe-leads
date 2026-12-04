"""Regression (2026-10-05): `arbetsyta`-flaggan ska överleva strömvägen.

Rekonstruktionen i hantera_strom_jobb byggde ChatRequest utan fältet, så
arbetsytans sifferblock försvann EXAKT i drift (Redis-strömmen) men aldrig
lokalt (paritetsvägen) — upptäckt i skarptestet mot dev. Testet kör
hanteraren med en payload som bär flaggan och asserterar att
run_support_agent får den.
"""

from unittest.mock import AsyncMock, patch

import pytest

from app.api.chat import hantera_strom_jobb
from app.jobs.store import MemoryJobStore
from app.storage.memory import MemoryStorage

TENANT = "00000000-0000-4000-a000-000000000001"


@pytest.fixture
def anyio_backend():
    return "asyncio"


class _AppState:
    def __init__(self):
        self.storage = MemoryStorage()
        self.jobs = MemoryJobStore()


@pytest.mark.anyio
async def test_strompayloadens_arbetsyta_nar_run_support_agent():
    state = _AppState()
    job_id = await state.jobs.create(tenant_id=TENANT)

    fake = AsyncMock(return_value={"reply": "ok", "step_log": []})
    with (
        patch("app.agent.support_agent.run_support_agent", new=fake),
        patch("app.config.Settings.is_simulation", return_value=False),
    ):
        await hantera_strom_jobb(
            state,
            {
                "job_id": job_id,
                "tenant_id": TENANT,
                "message": "Hur många ärenden fick vi i veckan?",
                "customer_email": "agare@example.se",
                "is_test": True,
                "arbetsyta": True,
            },
        )

    assert fake.await_count == 1
    assert fake.await_args.kwargs["arbetsyta"] is True
    assert fake.await_args.kwargs["is_test"] is True


@pytest.mark.anyio
async def test_strompayloadens_sida_nar_run_support_agent():
    """Samma fälla för `sida` (2026-11-30): sidan kunden står på i Hjälp och fel avgör vilket
    gränssnitts artiklar agenten får se. Tappas fältet i strömmen får kunden i drift det andra
    gränssnittets knappar beskrivna, medan allt ser rätt ut lokalt."""
    state = _AppState()
    job_id = await state.jobs.create(tenant_id=TENANT)

    fake = AsyncMock(return_value={"reply": "ok", "step_log": []})
    with (
        patch("app.agent.support_agent.run_support_agent", new=fake),
        patch("app.config.Settings.is_simulation", return_value=False),
    ):
        await hantera_strom_jobb(
            state,
            {
                "job_id": job_id,
                "tenant_id": TENANT,
                "message": "Hur godkänner jag det här?",
                "customer_email": "00000000-0000-4000-8000-000000000001@kund.snajp.se",
                "sida": "/crm/iris/utkast",
            },
        )
        # Ett äldre jobb i kön, köat före fältet fanns, går som förut.
        gammalt = await state.jobs.create(tenant_id=TENANT)
        await hantera_strom_jobb(
            state, {"job_id": gammalt, "tenant_id": TENANT, "message": "Hej", "customer_email": "a@example.se"}
        )

    assert fake.await_count == 2
    assert fake.await_args_list[0].kwargs["sida"] == "/crm/iris/utkast"
    assert fake.await_args_list[1].kwargs["sida"] == ""


def test_sidan_faller_aldrig_chatten():
    """Fältet är frivilligt och läses av en enda kund. En klient som skickar skräp där ska få
    sitt svar ändå, som före fältet fanns: skräp blir ingen sida, inte ett 422."""
    from app.api.schemas import ChatRequest

    assert ChatRequest(message="Hej").sida == ""
    assert ChatRequest(message="Hej", sida="/crm/iris/utkast").sida == "/crm/iris/utkast"
    for skrap in ("/" + "x" * 300, 42, None, ["/crm"], {"sida": "/crm"}):
        assert ChatRequest(message="Hej", sida=skrap).sida == ""
