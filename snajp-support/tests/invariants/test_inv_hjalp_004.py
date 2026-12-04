"""INV-HJALP-004 — Kundens tal till hjälpen bär bara uppräkningar, heltal och tider.

Plan: docs/crm/plan-2026-12-04/PLAN-STORA-DELAR.md, del K steg 4.

Lägesbilden (app/hjalp_lagesbild.Lagesbild) är det enda som korsar gränsen mellan
kundens nyckel och hjälpens: den signeras på kundens sida och läses av hjälpens
gemensamma kund, som alla kunder delar. Ett textfält där vore en väg för namn,
adresser, kundmejl eller en instruktion till agenten. Testet går igenom formen,
också de inbäddade modellerna och listorna, och godtar bara:

  * en uppräkning (Literal) av strängar,
  * ett heltal (int),
  * en tid (datetime),
  * None som tomt värde, och listor eller inbäddade modeller av ovanstående.

`str`, `bool` som tal, `Any`, `dict` och allt annat fäller testet. Det visar också
att ett planterat textfält fälls, så att testet inte är tomt grönt.
"""

from __future__ import annotations

import types
import typing
from datetime import datetime

import pytest
from pydantic import BaseModel, create_model

from app.hjalp_lagesbild import Lagesbild


def _otillatna(annotation: object, var: str) -> list[str]:
    ursprung = typing.get_origin(annotation)
    argument = typing.get_args(annotation)
    if annotation is type(None):
        return []
    if annotation is int or annotation is datetime:
        return []
    if ursprung is typing.Literal:
        return [] if all(isinstance(a, str) for a in argument) else [f"{var}: uppräkning med annat än text"]
    if ursprung in (typing.Union, types.UnionType):
        return [fel for a in argument for fel in _otillatna(a, var)]
    if ursprung is list:
        return [fel for a in argument for fel in _otillatna(a, f"{var}[]")]
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return _formens_fel(annotation, var)
    return [f"{var}: {annotation!r} är varken en uppräkning, ett heltal eller en tid"]


def _formens_fel(modell: type[BaseModel], prefix: str = "") -> list[str]:
    fel: list[str] = []
    if modell.model_config.get("extra") != "forbid":
        fel.append(f"{prefix or modell.__name__}: okända fält är inte förbjudna")
    for namn, falt in modell.model_fields.items():
        fel += _otillatna(falt.annotation, f"{prefix}.{namn}" if prefix else namn)
    return fel


def test_lagesbilden_bar_bara_upprakningar_heltal_och_tider():
    fel = _formens_fel(Lagesbild)
    assert not fel, "Lägesbilden får bara bära uppräkningar, heltal och tider:\n" + "\n".join(fel)


@pytest.mark.parametrize("typ", [str, bool, dict, typing.Any, list[str], float])
def test_ett_planterat_falt_falls(typ):
    planterad = create_model("Planterad", __base__=Lagesbild, fritext=(typ | None, None))
    assert _formens_fel(planterad), f"{typ!r} borde ha fällt testet"


def test_en_inbaddad_modell_med_textfalt_falls():
    class Inbaddad(BaseModel):
        model_config = {"extra": "forbid"}
        namn: str

    planterad = create_model("Planterad", __base__=Lagesbild, kopplingar=(list[Inbaddad], []))
    assert _formens_fel(planterad)
