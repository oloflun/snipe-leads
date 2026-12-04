"""Jobbstore för async-mönstret (202 + polling), som i referensarkitekturen.

Multi-tenant: varje jobb märks med tenant_id vid skapandet och API-lagret
verifierar ägarskap vid polling. Redis används om REDIS_URL är satt; annars
in-memory med TTL. Jobb som fastnat längre än 10 minuter auto-failas.
"""

import json
import time
import uuid
from typing import Any

from ..redisnycklar import nyckel

# 600 s sedan 2026-11-19 (300 förut): Iris-utkasten på gemini-3.8-flash tog
# 161–277 s i provet 2026-11-18 och föll på den gamla gränsen. Chattens steg
# har egna, kortare gränser (llm_timeout_chatt_s) och berörs inte i praktiken.
JOB_TIMEOUT_SECONDS = 600
#: Felet på ett jobb som passerat tidsgränsen. En konstant, eftersom
#: app/api/chat.py härleder felkoden "tidsgrans" ur exakt den här texten.
TIDSGRANS_FEL = "Tidsgräns överskriden (10 min)."
JOB_TTL_SECONDS = 3600

#: Fält som `get()` alltid skriver ut explicit (och som därför inte ska
#: dubbleras av den generiska extra-fält-spridningen nedan). "created" är
#: INTE med — det är den interna timeout-klockan och ska aldrig läcka ut i
#: ett API-svar, bara läsas av lagringslagret självt. "started" är samma
#: sorts intern klocka (satt av start(), se INV-JOB-002) och läcker inte
#: heller.
_BASFALT = {"status", "result", "error", "tenant_id", "created", "started"}


def _kotid(job: dict[str, Any]) -> dict[str, float]:
    """Hur länge ett KÖAT jobb har väntat, som fältet `kotid_s`. Tomt för alla
    andra lägen. Härleds vid läsning ur den interna klockan "created", som
    själv aldrig lämnar lagret. Chatten visar "din fråga står på tur" efter
    några sekunder i kö och släpper ett jobb som ingen arbetare tar
    (app/api/chat.py)."""
    if job.get("status") != "queued":
        return {}
    return {"kotid_s": max(0.0, time.time() - float(job.get("created") or time.time()))}


class MemoryJobStore:
    name = "memory"

    def __init__(self) -> None:
        self.jobs: dict[str, dict[str, Any]] = {}
        #: Idempotensnyckel → jobb-id (se reservera).
        self.reserverade: dict[str, str] = {}

    def _sweep(self) -> None:
        now = time.time()
        for job_id in list(self.jobs):
            job = self.jobs[job_id]
            if now - job["created"] > JOB_TTL_SECONDS:
                del self.jobs[job_id]
                for idem in [k for k, v in self.reserverade.items() if v == job_id]:
                    del self.reserverade[idem]
            # Timeout-klockan räknar från "started" när den finns (satt av
            # start() när arbetet FAKTISKT börjar), annars från "created" —
            # chattjobb skapas som "processing" utan start() och behåller
            # därmed exakt sitt gamla beteende. Ett "queued"-jobb (leads i
            # kö bakom en sekventiell worker, se INV-JOB-002) auto-failas
            # aldrig av att det VÄNTAR — kötid är inte arbetstid.
            elif job["status"] == "processing" and now - job.get(
                "started", job["created"]
            ) > JOB_TIMEOUT_SECONDS:
                job["status"] = "failed"
                job["error"] = TIDSGRANS_FEL

    async def create(self, *, tenant_id: str | None = None, status: str = "processing") -> str:
        self._sweep()
        job_id = str(uuid.uuid4())
        self.jobs[job_id] = {
            "status": status,
            "created": time.time(),
            "result": None,
            "tenant_id": tenant_id,
        }
        return job_id

    async def hitta_reserverat(self, idem_nyckel: str) -> str | None:
        """Jobbet som redan skapats för idempotensnyckeln, eller None.

        Bara ett jobb som FINNS och inte har MISSLYCKATS lämnas ut. Ett dött
        jobb släpper sin nyckel här: förut svarade samma frågetext med det
        döda jobbet tills nyckeln löpte ut efter en timme, och besökaren kunde
        inte ställa just den frågan igen (2026-12-01)."""
        self._sweep()
        job_id = self.reserverade.get(idem_nyckel)
        job = self.jobs.get(job_id) if job_id else None
        if job is None or job["status"] == "failed":
            self.reserverade.pop(idem_nyckel, None)
            return None
        return job_id

    async def slapp_reservation(self, idem_nyckel: str) -> None:
        """Tar bort idempotensnyckeln, så att nästa försök får ett nytt jobb."""
        self.reserverade.pop(idem_nyckel, None)

    async def reservera(
        self, idem_nyckel: str, *, tenant_id: str | None = None, status: str = "processing"
    ) -> tuple[str, bool]:
        """Skapar ett jobb för idempotensnyckeln, eller lämnar tillbaka det som
        redan finns. Andra värdet är True när jobbet skapades nu. `status` är
        det nya jobbets läge: chatten skapar sina som "queued" (se create).

        Det är chattens dubbelsändningsskydd: klienten gör om ett anrop som
        den inte fick svar på, och får då samma jobb i stället för ett andra
        (app/api/chat.py). Nyckeln lever lika länge som jobbet."""
        befintligt = await self.hitta_reserverat(idem_nyckel)
        if befintligt:
            return befintligt, False
        job_id = await self.create(tenant_id=tenant_id, status=status)
        self.reserverade[idem_nyckel] = job_id
        return job_id, True

    async def start(self, job_id: str) -> None:
        """Markerar att arbetet FAKTISKT börjar: status processing och en
        egen startklocka för 300-sekundersgränsen. Utan den räknade gränsen
        från köandet — och leads-jobb nr 5+ i en sekventiell batch hann
        auto-failas innan sitt första LLM-anrop (se INV-JOB-002)."""
        if job_id in self.jobs:
            self.jobs[job_id].update(status="processing", started=time.time())

    async def complete(self, job_id: str, result: dict[str, Any]) -> None:
        if job_id in self.jobs:
            self.jobs[job_id].update(status="completed", result=result)

    async def fail(self, job_id: str, error: str) -> None:
        if job_id in self.jobs:
            self.jobs[job_id].update(status="failed", error=error)

    async def annotate(self, job_id: str, **falt: Any) -> None:
        """Lägger till/uppdaterar godtyckliga fält på en jobbpost UTAN att
        röra status/result/error — t.ex. ticket_id/conversation_id (så en
        återupptagen körning vet vilket ärende den ska fortsätta på) eller
        created (så återtagsvägen kan flytta 300-sekundersklockan, se
        INV-JOB-001 i ARCHITECTURE_INVARIANTS.md)."""
        if job_id in self.jobs:
            self.jobs[job_id].update(falt)

    async def get(self, job_id: str) -> dict[str, Any] | None:
        self._sweep()
        job = self.jobs.get(job_id)
        if not job:
            return None
        return {
            "status": job["status"],
            "result": job.get("result"),
            "error": job.get("error"),
            "tenant_id": job.get("tenant_id"),
            # Extra fält (ticket_id, conversation_id, ...) satta via annotate()
            # följer med rakt av — se INV-JOB-001. "created" är internt
            # (timeout-klockan) och läcker medvetet inte ut här.
            **{k: v for k, v in job.items() if k not in _BASFALT},
            **_kotid(job),
        }


class RedisJobStore:
    name = "redis"

    def __init__(self, client: Any) -> None:
        self.client = client

    @classmethod
    async def connect(cls, redis_url: str) -> "RedisJobStore":
        import redis.asyncio as redis

        from ..redisnycklar import anslutningsval

        client = redis.from_url(redis_url, decode_responses=True, **anslutningsval())
        await client.ping()
        return cls(client)

    def _key(self, job_id: str) -> str:
        return nyckel(f"crm:job:{job_id}")

    def _idem_key(self, idem_nyckel: str) -> str:
        return nyckel(f"crm:jobidem:{idem_nyckel}")

    async def create(self, *, tenant_id: str | None = None, status: str = "processing") -> str:
        job_id = str(uuid.uuid4())
        await self.client.set(
            self._key(job_id),
            json.dumps({"status": status, "created": time.time(), "tenant_id": tenant_id}),
            ex=JOB_TTL_SECONDS,
        )
        return job_id

    async def hitta_reserverat(self, idem_nyckel: str) -> str | None:
        """Se MemoryJobStore.hitta_reserverat. Jobbet läses genom get(), så att
        ett jobb som passerat tidsgränsen räknas som misslyckat också här."""
        job_id = await self.client.get(self._idem_key(idem_nyckel))
        if not job_id:
            return None
        job = await self.get(job_id)
        if job is None or job["status"] == "failed":
            await self.client.delete(self._idem_key(idem_nyckel))
            return None
        return job_id

    async def slapp_reservation(self, idem_nyckel: str) -> None:
        """Se MemoryJobStore.slapp_reservation."""
        await self.client.delete(self._idem_key(idem_nyckel))

    async def reservera(
        self, idem_nyckel: str, *, tenant_id: str | None = None, status: str = "processing"
    ) -> tuple[str, bool]:
        """Se MemoryJobStore.reservera — samma kontrakt, och säkert också när
        två processer tar emot samma meddelande samtidigt: SET NX låter exakt
        en av dem vinna nyckeln.

        Jobbposten skrivs FÖRE nyckeln. I omvänd ordning hade den som förlorar
        kunnat få ett jobb-id vars post inte hunnit skrivas, och klientens
        första pollning hade svarat "jobbet finns inte"."""
        job_id = await self.create(tenant_id=tenant_id, status=status)
        vann = await self.client.set(self._idem_key(idem_nyckel), job_id, nx=True, ex=JOB_TTL_SECONDS)
        if vann:
            return job_id, True
        befintligt = await self.hitta_reserverat(idem_nyckel)
        if not befintligt:
            # Nyckeln löpte ut mellan de två anropen, eller pekade på ett dött
            # jobb (hitta_reserverat tog då bort den): det nya jobbet gäller.
            await self.client.set(self._idem_key(idem_nyckel), job_id, ex=JOB_TTL_SECONDS)
            return job_id, True
        await self.client.delete(self._key(job_id))
        return befintligt, False

    async def start(self, job_id: str) -> None:
        """Se MemoryJobStore.start — samma kontrakt. _merge förnyar dessutom
        TTL:n, så ett jobb som stått länge i kö inte hinner städas bort mitt
        under sin faktiska körning."""
        await self._merge(job_id, {"status": "processing", "started": time.time()})

    async def _merge(self, job_id: str, patch: dict[str, Any]) -> None:
        raw = await self.client.get(self._key(job_id))
        job = json.loads(raw) if raw else {}
        job.update(patch)
        await self.client.set(self._key(job_id), json.dumps(job), ex=JOB_TTL_SECONDS)

    async def complete(self, job_id: str, result: dict[str, Any]) -> None:
        await self._merge(job_id, {"status": "completed", "result": result})

    async def fail(self, job_id: str, error: str) -> None:
        await self._merge(job_id, {"status": "failed", "error": error})

    async def annotate(self, job_id: str, **falt: Any) -> None:
        """Se MemoryJobStore.annotate — samma kontrakt, via _merge (rör
        aldrig status/result/error)."""
        await self._merge(job_id, falt)

    async def get(self, job_id: str) -> dict[str, Any] | None:
        raw = await self.client.get(self._key(job_id))
        if not raw:
            return None
        job = json.loads(raw)
        # Samma klockregel som MemoryJobStore._sweep: "started" när den
        # finns, annars "created" — och bara för "processing". Kötid
        # ("queued") är inte arbetstid och auto-failas aldrig.
        if job.get("status") == "processing" and time.time() - job.get(
            "started", job.get("created", 0)
        ) > JOB_TIMEOUT_SECONDS:
            await self.fail(job_id, TIDSGRANS_FEL)
            job.update(status="failed", error=TIDSGRANS_FEL)
        return {
            "status": job["status"],
            "result": job.get("result"),
            "error": job.get("error"),
            "tenant_id": job.get("tenant_id"),
            # Se MemoryJobStore.get — extra fält (ticket_id, conversation_id,
            # ...) följer med, "created" görs det uttryckligen inte.
            **{k: v for k, v in job.items() if k not in _BASFALT},
            **_kotid(job),
        }
