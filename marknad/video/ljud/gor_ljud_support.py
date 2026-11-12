#!/usr/bin/env python3
"""Ljudet till supportfilmen (src/filmer/Support.tsx), låst till bildrutorna.

    natt     0–75    dov matta, klockan tickar, kundens bubbla vid 40
    svaret  75–210   skrivljud, svaret vid 113, chips vid 151 och 159
    språk  210–345   bubbla 216, svar 236, mejlkortet 270, bock 318
    lämna  345–465   bubbla 351, svar 375, överlämningen 415
    morgon 465–570   ljust ackord när papperet sveper in, tre räknare
    slut   570–660   slutslag, varmt ackord, tvärstopp

    python ljud/gor_ljud_support.py     # skriver public/ljud-support.wav
"""
from synt import Spar, ackord, bubbla, klick, matta, mjukt_slag, pling, pluck, svisch, tangent, tick

s = Spar(660)

# Natten: en låg a-mollmatta under hela mörka delen, och en klocka som tickar.
s.lagg(0, matta([110.0, 164.81, 220.0], 15.6), 0.35)
for f in range(0, 75, 15):
    s.lagg(f, tick(1400), 0.16, pan=-0.3)
    s.lagg(f + 7.5, tick(1050), 0.08, pan=-0.3)
s.lagg(0, mjukt_slag(), 0.8)
s.lagg(40, bubbla(), 0.8, pan=0.4)

# En lugn puls från att agenten börjar svara fram till morgonen.
for f in range(75, 465, 30):
    s.lagg(f, mjukt_slag(), 0.5)
toner = [220.0, 261.63, 329.63, 261.63]
k = 0
f = 75.0
while f < 465:
    s.lagg(f, pluck(toner[k % 4]), 0.10, pan=0.3 if k % 2 else -0.3)
    k += 1
    f += 15


def svar(start: int, slut: int, fardig: int) -> None:
    """Skrivprickarna, sedan strömmen av text och ett pling när svaret står."""
    for fr in range(start, slut, 4):
        s.lagg(fr, tangent(), 0.35, pan=-0.3)
    s.lagg(slut, bubbla(660), 0.7, pan=-0.4)
    for fr in range(slut + 2, fardig, 3):
        s.lagg(fr, tangent(), 0.22, pan=-0.2)
    s.lagg(fardig, pling(880.0), 0.32, pan=-0.2)


# Svaret (scenstart 75)
svar(85, 113, 148)
s.lagg(151, klick(), 0.5)
s.lagg(151, pling(1318.5), 0.3)
s.lagg(159, klick(), 0.5)

# Språk (scenstart 210)
s.lagg(216, bubbla(), 0.7, pan=0.4)
svar(224, 236, 254)
s.lagg(270, svisch(0.4), 0.7, pan=0.5)
for fr in range(282, 316, 3):
    s.lagg(fr, tangent(), 0.22, pan=0.2)
s.lagg(318, pling(1046.5), 0.35)

# Överlämningen (scenstart 345)
s.lagg(351, bubbla(), 0.7, pan=0.4)
svar(361, 375, 408)
s.lagg(415, pling(659.25), 0.4)
s.lagg(419, pling(987.77), 0.4)

# Morgonen: papperet sveper in, ljust ackord, tre räknare tickar upp.
s.lagg(465, svisch(0.7), 0.8)
s.lagg(465, mjukt_slag(0.9), 1.0)
s.lagg(465, ackord([261.63, 329.63, 392.0, 523.25], 3.4), 0.55)
for i in range(3):
    start = 465 + 26 + i * 12
    for j in range(8):
        s.lagg(start + j * 2, tick(1600 + j * 90 + i * 120), 0.16, pan=-0.2)
    s.lagg(start + 18, pling([783.99, 880.0, 1046.5][i]), 0.3)

# Slutet
s.lagg(570, mjukt_slag(0.9), 1.0)
s.lagg(570, ackord([220.0, 277.18, 329.63, 440.0], 3.0), 0.6)
s.lagg(604, pling(1318.5), 0.3)

s.skriv("ljud-support.wav")
