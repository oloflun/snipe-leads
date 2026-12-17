"""Granskaren: ser kundens sida skrivskyddat och skriver en rapport, allt i EU.

Den autonoma supportagentens ögon (fas 2). `session.py` är biljetten och sessionen som
låter granskaren öppna kundens sida bara för läsning, bundet till ett ärende. `rapport.py`
är modellsteget på Vertex i EU som gör fångsten till en rapport i fast form, och
gallringen av bilderna. `spar.py` är sorteringen: ärendets spår ur rapporten och läget,
avgjort av kod.
"""
