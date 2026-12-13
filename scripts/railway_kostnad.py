#!/usr/bin/env python3
"""Railways förbrukning i pengar, per miljö och tjänst, och minnet över tid.

    python scripts/railway_kostnad.py forbrukning                 # senaste 30 dygnen
    python scripts/railway_kostnad.py forbrukning --fran 2026-10-14 --till 2026-11-14
    python scripts/railway_kostnad.py minne                       # senaste 24 h, Postgres och synk
    python scripts/railway_kostnad.py minne --timmar 6 --tjanst Postgres --tjanst api

Byggt 2026-12-13 efter att räkningen gått från 20,80 till ~49 USD i månaden
utan att någon märkt det: spegelsynken läste körningshistorikens stora fält var
tionde minut och Postgres sidcache växte från 0,3 till 1,5 GB (BESLUT.md
2026-12-13). Kör `forbrukning` före och efter en ändring som kan påverka
minne, CPU eller trafik, och jämför samma antal dygn. Bara läsning: skriptet
frågar Railways API och ändrar ingenting.

Priserna nedan är Railways styckpriser (samma på Hobby och Pro). Pro-planens
20 USD räknas av mot förbrukningen, så räkningen blir max(20, förbrukningen)
för hela kontot; det här skriptet visar bara Snajp-projektet.
"""
from __future__ import annotations

import argparse
import io
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import railway_provision as rp  # noqa: E402

MINUTER_PER_MANAD = 43200
# USD per enhet och minut (nätverk per GB). Källa: railway.com/pricing 2026-12.
PRIS = {
    "MEMORY_USAGE_GB": 10 / MINUTER_PER_MANAD,
    "CPU_USAGE": 20 / MINUTER_PER_MANAD,
    "NETWORK_TX_GB": 0.05,
    "DISK_USAGE_GB": 0.15 / MINUTER_PER_MANAD,
}

USAGE = """query($p:String!,$s:DateTime!,$e:DateTime!){
  usage(projectId:$p, startDate:$s, endDate:$e,
        measurements:[MEMORY_USAGE_GB, CPU_USAGE, NETWORK_TX_GB, DISK_USAGE_GB],
        groupBy:[SERVICE_ID, ENVIRONMENT_ID]) { measurement value tags { serviceId environmentId } } }"""

METRICS = """query($e:String!,$s:String!,$t:DateTime!){
  metrics(environmentId:$e, serviceId:$s, startDate:$t,
          measurements:[MEMORY_USAGE_GB, CPU_USAGE], sampleRateSeconds:600)
  { measurement values { ts value } } }"""


def kostnader(usage: list[dict], miljonamn: dict[str, str], tjanstnamn: dict[str, str]) -> dict:
    """Ren funktion: summerar Railways mätvärden per (miljö, tjänst) och räknar om till USD."""
    rader: dict = defaultdict(lambda: defaultdict(float))
    for r in usage:
        t = r.get("tags") or {}
        nyckel = (miljonamn.get(t.get("environmentId"), t.get("environmentId") or "?"),
                  tjanstnamn.get(t.get("serviceId"), t.get("serviceId") or "?"))
        rader[nyckel][r["measurement"]] += r["value"]
    return {k: {"matt": dict(m), "usd": {p: m.get(p, 0) * PRIS[p] for p in PRIS}} for k, m in rader.items()}


def forbrukning(fran: datetime, till: datetime) -> None:
    p = rp.state()
    miljonamn = {v: k for k, v in rp.envs_by_name(p).items()}
    tjanstnamn = {s["id"]: n for n, s in rp.services_by_name(p).items()}
    svar = rp.gql(USAGE, {"p": rp.PROJECT_ID, "s": fran.isoformat(), "e": till.isoformat()})
    tabell = kostnader(svar["usage"], miljonamn, tjanstnamn)
    dygn = (till - fran).total_seconds() / 86400
    minuter = dygn * 1440
    print(f"Snajp-projektet {fran:%Y-%m-%d} till {till:%Y-%m-%d} ({dygn:.1f} dygn)\n")
    print(f"{'miljö':<20}{'tjänst':<24}{'USD':>8}{'RAM USD':>9}{'snitt GB':>9}{'CPU USD':>9}{'ut GB':>8}")
    totalt, per_miljo = 0.0, defaultdict(float)
    for (miljo, tjanst), v in sorted(tabell.items(), key=lambda kv: -sum(kv[1]["usd"].values())):
        summa = sum(v["usd"].values())
        totalt += summa
        per_miljo[miljo] += summa
        print(f"{miljo[:19]:<20}{tjanst[:23]:<24}{summa:8.2f}{v['usd']['MEMORY_USAGE_GB']:9.2f}"
              f"{v['matt'].get('MEMORY_USAGE_GB', 0) / minuter:9.2f}{v['usd']['CPU_USAGE']:9.2f}"
              f"{v['matt'].get('NETWORK_TX_GB', 0):8.1f}")
    print(f"\nTotalt {totalt:.2f} USD, omräknat till 30 dygn {totalt / dygn * 30:.2f} USD")
    print("Per miljö:", ", ".join(f"{k} {v:.2f}" for k, v in sorted(per_miljo.items(), key=lambda x: -x[1])))


def minne(timmar: float, tjanster: list[str]) -> None:
    p = rp.state()
    envs, svcs = rp.envs_by_name(p), rp.services_by_name(p)
    start = (datetime.now(timezone.utc) - timedelta(hours=timmar)).isoformat()
    for miljo in ("main", "development"):
        for namn in tjanster:
            tjanst = svcs.get(namn)
            if not tjanst or not rp.instance(tjanst, envs[miljo]):
                continue
            svar = rp.gql(METRICS, {"e": envs[miljo], "s": tjanst["id"], "t": start})
            serier = {m["measurement"]: m["values"] for m in svar["metrics"]}
            mem = serier.get("MEMORY_USAGE_GB", [])
            while mem and mem[0]["value"] == 0:  # första provet är ofta ett ofullständigt intervall
                mem.pop(0)
            if not mem:
                continue
            varden = [v["value"] for v in mem]
            print(f"== {miljo} {namn}: nu {varden[-1]:.2f} GB, snitt {sum(varden) / len(varden):.2f}, "
                  f"max {max(varden):.2f} (≈ {sum(varden) / len(varden) * 10:.0f} USD/mån i RAM)")
            steg = max(1, len(mem) // 12)
            print("   " + "  ".join(
                f"{datetime.fromtimestamp(v['ts'], timezone.utc):%d/%m %H:%M} {v['value']:.2f}" for v in mem[::steg]))


def main() -> None:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="vad", required=True)
    f = sub.add_parser("forbrukning", help="kostnad per miljö och tjänst för en period")
    f.add_argument("--fran", help="ÅÅÅÅ-MM-DD, standard 30 dygn före --till")
    f.add_argument("--till", help="ÅÅÅÅ-MM-DD, standard nu")
    m = sub.add_parser("minne", help="minnet över tid, nu, snitt och max")
    m.add_argument("--timmar", type=float, default=24)
    m.add_argument("--tjanst", action="append", help="standard Postgres och synk")
    a = ap.parse_args()
    if a.vad == "forbrukning":
        till = datetime.fromisoformat(a.till).replace(tzinfo=timezone.utc) if a.till else datetime.now(timezone.utc)
        fran = datetime.fromisoformat(a.fran).replace(tzinfo=timezone.utc) if a.fran else till - timedelta(days=30)
        forbrukning(fran, till)
    else:
        minne(a.timmar, a.tjanst or ["Postgres", "synk"])


if __name__ == "__main__":
    main()
