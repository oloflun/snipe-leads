"""Ljudbyggstenar för filmerna, syntetiserade från grunden: ingen annans musik.

Ett `Spar` är ett stereospår låst till filmens bildrutor (30 fps). Varje
film har sitt eget skript som lägger slag, klick och plingar på de bildrutor
där händelserna sker i bild, och skriver en wav till public/.
"""
from __future__ import annotations

import math
import wave
from pathlib import Path

import numpy as np

FPS = 30
SR = 48_000
PUBLIC = Path(__file__).resolve().parent.parent / "public"

rng = np.random.default_rng(7)


class Spar:
    def __init__(self, langd_rutor: int) -> None:
        self.langd_rutor = langd_rutor
        self.n = int(langd_rutor / FPS * SR)
        self.mix = np.zeros((self.n, 2), dtype=np.float64)

    def lagg(self, start_frame: float, ljud: np.ndarray, niva: float = 1.0, pan: float = 0.0) -> None:
        i = int(start_frame / FPS * SR)
        if i >= self.n or i < 0:
            return
        j = min(self.n, i + len(ljud))
        bit = ljud[: j - i] * niva
        v = math.sqrt(0.5 * (1 - pan)) * 1.414
        h = math.sqrt(0.5 * (1 + pan)) * 1.414
        self.mix[i:j, 0] += bit * v
        self.mix[i:j, 1] += bit * h

    def skriv(self, filnamn: str, topp_db: float = -5.5, svans_rutor: int = 3) -> Path:
        """Mjuk begränsning, normalisering och en kort nedtoning på sista rutorna."""
        m = np.tanh(self.mix * 0.9) / math.tanh(0.9)
        m /= max(1e-9, float(np.max(np.abs(m))))
        m *= 10 ** (topp_db / 20)
        svans = int(svans_rutor / FPS * SR)
        m[-svans:] *= np.linspace(1, 0, svans)[:, None]
        ut = PUBLIC / filnamn
        ut.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(ut), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes((m * 32767).astype(np.int16).tobytes())
        print(f"Skrev {ut} ({self.langd_rutor / FPS:.1f} s)")
        return ut


def env(n: int, attack: float, decay: float, kurva: float = 4.0) -> np.ndarray:
    t = np.arange(n) / SR
    a = np.clip(t / max(attack, 1e-4), 0, 1)
    return a * np.exp(-t / max(decay, 1e-4) * kurva)


def ton(frek: float, langd: float, attack: float = 0.004, decay: float = 0.3, overtoner=(1.0, 0.35, 0.12)) -> np.ndarray:
    n = int(langd * SR)
    t = np.arange(n) / SR
    v = sum(a * np.sin(2 * np.pi * frek * (k + 1) * t) for k, a in enumerate(overtoner))
    return v * env(n, attack, decay)


def brus(langd: float, attack: float, decay: float, lag: float = 0.0) -> np.ndarray:
    n = int(langd * SR)
    v = rng.standard_normal(n)
    if lag > 0:
        k = max(1, int(SR * lag))
        v = v - np.convolve(v, np.ones(k) / k, mode="same")
    return v * env(n, attack, decay)


def kick(langd: float = 0.35) -> np.ndarray:
    n = int(langd * SR)
    t = np.arange(n) / SR
    fas = np.cumsum(2 * np.pi * (42 + 120 * np.exp(-t * 28)) / SR)
    return np.sin(fas) * env(n, 0.001, 0.22, 5)


def slag(langd: float = 0.6) -> np.ndarray:
    k = kick(langd)
    return k + brus(langd, 0.001, 0.08, lag=0.0004)[: len(k)] * 0.5


def mjukt_slag(langd: float = 0.7) -> np.ndarray:
    """Ett dovt, runt slag utan brus: för de lugnare filmerna."""
    n = int(langd * SR)
    t = np.arange(n) / SR
    fas = np.cumsum(2 * np.pi * (48 + 60 * np.exp(-t * 20)) / SR)
    return np.sin(fas) * env(n, 0.002, 0.35, 4)


def hatt() -> np.ndarray:
    return brus(0.06, 0.001, 0.02, lag=0.0002) * 0.5


def klick() -> np.ndarray:
    return brus(0.04, 0.0005, 0.012, lag=0.0003) * 0.9 + ton(1800, 0.04, 0.001, 0.01) * 0.3


def tick(frek: float = 2600.0) -> np.ndarray:
    return ton(frek, 0.05, 0.001, 0.02, overtoner=(1.0, 0.2)) * 0.5


def tangent() -> np.ndarray:
    return brus(0.03, 0.0005, 0.01, lag=0.0004) * 0.35


def pling(frek: float) -> np.ndarray:
    return ton(frek, 0.5, 0.002, 0.18, overtoner=(1.0, 0.5, 0.0, 0.15)) * 0.5 + ton(frek * 2.0, 0.5, 0.002, 0.1, overtoner=(1.0,)) * 0.15


def bubbla(frek: float = 520.0) -> np.ndarray:
    """Chattbubblans ljud: en kort ton som glider uppåt."""
    n = int(0.12 * SR)
    t = np.arange(n) / SR
    fas = np.cumsum(2 * np.pi * (frek + 380 * (t / 0.12)) / SR)
    return np.sin(fas) * env(n, 0.003, 0.06, 3) * 0.6


def svisch(langd: float = 0.6) -> np.ndarray:
    n = int(langd * SR)
    t = np.arange(n) / SR
    v = rng.standard_normal(n)
    v = v - np.convolve(v, np.ones(60) / 60, mode="same")
    return v * np.sin(np.pi * np.clip(t / langd, 0, 1)) ** 2 * 0.4


def pluck(frek: float, langd: float = 0.35) -> np.ndarray:
    n = int(langd * SR)
    t = np.arange(n) / SR
    v = np.sin(2 * np.pi * frek * t) + 0.3 * np.sin(2 * np.pi * frek * 2 * t) + 0.08 * np.sin(2 * np.pi * frek * 3 * t)
    return v * env(n, 0.003, 0.16, 4)


def bas(frek: float, langd: float = 0.5) -> np.ndarray:
    n = int(langd * SR)
    t = np.arange(n) / SR
    v = np.sin(2 * np.pi * frek * t) + 0.25 * np.sin(2 * np.pi * frek * 2 * t)
    return v * env(n, 0.005, 0.5, 3)


def ackord(frekvenser, langd: float, attack: float = 0.15) -> np.ndarray:
    n = int(langd * SR)
    t = np.arange(n) / SR
    v = np.zeros(n)
    for f in frekvenser:
        v += np.sin(2 * np.pi * f * t) * 0.5 + np.sin(2 * np.pi * f * 2 * t + 0.3) * 0.12
    return v * np.clip(t / attack, 0, 1) * np.exp(-t / langd * 2.4) / len(frekvenser)


def matta(frekvenser, langd: float) -> np.ndarray:
    """En lång, mjuk ackordmatta med långsam in- och uttoning."""
    n = int(langd * SR)
    t = np.arange(n) / SR
    v = np.zeros(n)
    for i, f in enumerate(frekvenser):
        v += np.sin(2 * np.pi * f * t + i) * 0.5 + np.sin(2 * np.pi * f * 1.002 * t) * 0.3
    form = np.clip(t / 0.8, 0, 1) * np.clip((langd - t) / 0.8, 0, 1)
    return v * form / len(frekvenser)
