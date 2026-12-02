"""Lokal backend för provet av chattens kö: fejkmodell MED fördröjning, och Redis.

    .venv/Scripts/python.exe lokal_chattprov.py     (cwd: snajp-support)

`lokal_support.py` kör i minnet utan Redis, och fejkmodellen svarar direkt:
där finns ingen kö, inga arbetare och ingen som väntar. Den här varianten är
samma fejkmodell och samma minneslagring, men

  * med Redis (REDIS_URL), så att chattens jobb går genom strömmen och
    arbetarna som i drift, och dubbelsändningsskyddet ligger i Redis,
  * med en paus per modellsteg (CHATTPROV_STEG_S, standard 1 sekund), så att
    ett svar tar ungefär fyra sekunder och tolv arbetare faktiskt blir upptagna.

Startar inte utan en Redis som svarar: minnesvägen saknar kö, och ett prov som
tyst föll tillbaka på den hade visat ingenting. Starta `lokal_fejkredis.py`
först, eller en riktig Redis, och peka CHATTPROV_REDIS_URL dit.

Det den INTE visar: Postgres (taken och historikens fråga prövas i tests/db),
en riktig modell, och Railways kant. Frågor måste innehålla ordet "betal" för
att fejkmodellen ska svara ur kunskapsbasen (se lokal_support.py).
"""
import asyncio
import os
import sys

REDIS_URL = os.environ.get("CHATTPROV_REDIS_URL", "redis://127.0.0.1:6390/0")
STEG_S = float(os.environ.get("CHATTPROV_STEG_S", "1.0"))
os.environ.setdefault("CHAT_WORKERS", "12")

import redis  # noqa: E402

try:
    redis.from_url(REDIS_URL, socket_connect_timeout=3).ping()
except Exception as fel:  # noqa: BLE001
    sys.exit(f"AVBRYTER: ingen Redis svarar på {REDIS_URL} ({type(fel).__name__}). Starta lokal_fejkredis.py först.")

import lokal_support  # noqa: E402 — blankar DATABASE_URL och REDIS_URL och fejkar modellen

os.environ["REDIS_URL"] = REDIS_URL

from app.config import get_settings  # noqa: E402

get_settings.cache_clear()

_utan_paus = lokal_support._Fejkmodell.create


async def _med_paus(self, **kw):
    await asyncio.sleep(STEG_S)
    return await _utan_paus(self, **kw)


lokal_support._Fejkmodell.create = _med_paus

import uvicorn  # noqa: E402

if __name__ == "__main__":
    from app.main import app

    uvicorn.run(app, host="127.0.0.1", port=8000)
