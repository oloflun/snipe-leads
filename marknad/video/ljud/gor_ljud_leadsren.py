#!/usr/bin/env python3
"""Ljudet till den rena leadsfilmen (src/filmer/LeadsRen.tsx), låst till bildrutorna.

    krok      0–90    två mjuka slag, en ljus matta
    hittar   90–195   tangenter, tre chips, räknaren 0 till 50
    läser   195–300   skanningen sveper, träffen plingar
    skriver 300–420   tangenter i jämn ström, markeringen plingar
    godkänn 420–495   klick vid 456, kuverten far i väg
    svar    495–570   fyra plingar
    slut    570–660   slutslag, varmt ackord, tvärstopp

    python ljud/gor_ljud_leadsren.py     # skriver public/ljud-leadsren.wav
"""
from synt import Spar, ackord, hatt, klick, matta, mjukt_slag, pling, pluck, svisch, tangent, tick

s = Spar(660)

# Kroken: ett slag per rad.
s.lagg(0, matta([220.0, 277.18, 329.63], 3.2), 0.3)
s.lagg(2, mjukt_slag(), 0.9)
s.lagg(40, mjukt_slag(), 0.8)
s.lagg(26, svisch(0.4), 0.35)

# Pulsen: 120 bpm från första steget till svaren, lätt och ren.
for f in range(90, 570, 15):
    s.lagg(f, mjukt_slag(0.4), 0.42)
    s.lagg(f + 7.5, hatt(), 0.16, pan=0.25)
toner = [220.0, 277.18, 329.63, 440.0, 329.63, 277.18]
k = 0
f = 90.0
while f < 570:
    s.lagg(f, pluck(toner[k % 6]), 0.12, pan=0.35 if k % 2 else -0.35)
    k += 1
    f += 7.5

# Varje steg börjar med ett pling på siffran.
for i, f in enumerate((92, 197, 302, 422)):
    s.lagg(f, pling([659.25, 739.99, 880.0, 987.77][i]), 0.34)

# Hittar (90): sökningen skrivs, chips, räknaren.
for fr in range(98, 128, 2):
    s.lagg(fr, tangent(), 0.4, pan=-0.2)
for i, fr in enumerate((128, 132, 136)):
    s.lagg(fr, klick(), 0.4)
for j in range(16):
    s.lagg(140 + j * 2, tick(1500 + j * 60), 0.14, pan=0.3)
s.lagg(172, pling(1318.5), 0.3)

# Läser (195): skanningen, träffen.
s.lagg(209, svisch(1.4), 0.3)
s.lagg(231, pling(1046.5), 0.36)
s.lagg(245, klick(), 0.4)
s.lagg(253, klick(), 0.4)

# Skriver (300): jämn ström av tangenter, markeringen.
for fr in range(310, 366, 2):
    s.lagg(fr, tangent(), 0.3, pan=0.1)
s.lagg(370, pling(1174.66), 0.32)
s.lagg(380, klick(), 0.4)

# Godkänn (420): klicket, kuverten.
s.lagg(456, klick(), 1.0)
s.lagg(457, svisch(0.7), 0.8)
for i in range(3):
    s.lagg(458 + i * 3, tick(1900 + i * 200), 0.2)

# Svaren (495): fyra plingar.
for i, fr in enumerate((505, 516, 527, 538)):
    s.lagg(fr, pling([783.99, 880.0, 1046.5, 1174.66][i]), 0.45, pan=(i % 3 - 1) * 0.4)

# Slutet
s.lagg(570, mjukt_slag(0.9), 1.0)
s.lagg(570, ackord([220.0, 277.18, 329.63, 440.0], 3.0), 0.6)
s.lagg(604, pling(1318.5), 0.3)

s.skriv("ljud-leadsren.wav")
