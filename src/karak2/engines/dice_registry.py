"""How many army dice each game mode puts in the common supply. Data only.

Maintained by hand, as the other registries are, and keyed by the same content sets. The supply
is shared by all players and meant for at most five of them; raise it here if more may play.
No game holds dice yet.

Source: KR2-BASE PDF p. 2, 10 each of Knight, Archer and Mage (Project Owner, 1 January 2027).
KR2-CHA PDF p. 2, two each of the five Elite Units (Project Owner, 2 January 2027). Their faces
and pictures are not entered yet in content/.
"""

CONTENT_SETS = {
    "base": {"knight": 10, "archer": 10, "mage": 10},
    "imperium": {},
    "chaos": {"basilisk": 2, "colossus": 2, "gryphon": 2, "minotaur": 2, "sentinel": 2},  # Elite Units
    "inferno": {},
}
