"""En Redis-ersättare över TCP, för det lokala provet av chattens kö.

    .venv/Scripts/python.exe lokal_fejkredis.py [port]      (standard: 6390)

Provet av kön (scripts/chattprov.py, lokal_chattprov.py) behöver en Redis:
utan den finns ingen ström, inga arbetare och inget dubbelsändningsskydd i
Redis att pröva. Finns Docker är `docker run -p 6379:6379 redis:7` det riktiga
valet. Det här är reserven: fakeredis egen TCP-server, samma bibliotek som
testerna redan använder.

Det är INTE Redis. Uppmätt 2026-12-01: strömmarna, XAUTOCLAIM och SET NX
fungerar som chatten behöver, men gruppens `lag` (kölängden) kan visa en för
lite, och servern stänger anslutningen efter varje felsvar. Gränsen för
kölängden (150) och återhämtningen efter ett avbrott prövas därför mot en riktig
Redis i CI (tests/redisprov). Stoppa processen för att pröva vad chatten gör när
Redis faller.
"""
import sys

import fakeredis

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 6390

if __name__ == "__main__":
    server = fakeredis.TcpFakeServer(("127.0.0.1", PORT), server_type="redis")
    print(f"Redis-ersättaren lyssnar på 127.0.0.1:{PORT}", flush=True)
    server.serve_forever()
