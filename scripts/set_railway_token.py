#!/usr/bin/env python
"""Sätt Railway-tokenen i .env.deploy. Arbetet görs av scripts/railway_token.py.

    python scripts/set_railway_token.py

Namnet finns kvar för `python scripts/keys.py --set-railway-token` och för äldre
dokument. Det gamla innehållet är ersatt 2026-11-30 av två skäl:

  * Det skrev tokenen också när Railway sagt nej. `verifiera` svarade med ett par
    (konto, förklaring), anroparen prövade paret som ett sanningsvärde, och ett par
    är alltid sant. En avvisad token sparades därför med raden "OK: token
    verifierad".
  * Det kände bara till kontotokenen och bad uttryckligen om en sådan. Sebbes
    åtkomst till main är en projekttoken (Antons beslut 2026-11-30, handoffen
    § 2.1), som hör hemma på en annan rad och bärs av ett annat huvud.

`railway_token.py --satt` läser tokenen dolt, frågar Railway vad den är och väljer
raden efter svaret. Det som var uppmätt här (Cloudflares 403 utan User-Agent,
teamtokenens nej på `{ me }`) står kvar i det skriptets beskrivning.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import railway_token  # noqa: E402

if __name__ == "__main__":
    sys.exit(railway_token.main(["--satt", *sys.argv[1:]]))
