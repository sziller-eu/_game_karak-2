"""How many army dice each game mode puts in the common supply. Data only.

Maintained by hand, as the other registries are, and keyed by the same content sets. The supply
is shared by all players and meant for at most five of them; raise it here if more may play.
No game holds dice yet.

Source: KR2-BASE PDF p. 2, 10 each of Knight, Archer and Mage (Project Owner, 1 January 2027).
"""

CONTENT_SETS = {
    "base": {"knight": 10, "archer": 10, "mage": 10},
    "imperium": {},
    "chaos": {},  # Elite Unit dice, 2 of each kind, are not entered yet
    "inferno": {},
}
