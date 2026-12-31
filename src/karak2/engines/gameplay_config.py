"""The gameplay values of the prototype, in one place.

Scaffolding values, not Karak 2 rules. Deployment settings are elsewhere (``karak2.core``)
and nothing here is read from the environment.
"""

from __future__ import annotations

from karak2.engine.rules import Ruleset

# tag::rulesets[]
PROTOTYPE = Ruleset(
    "prototype",
    combination_allowance=2,
    min_seats=2,
    max_seats=8,
    template_ids=("synthetic_first", "synthetic_second"),
    entity_counts={"synthetic_double_a": 3, "synthetic_double_b": 2, "synthetic_item": 1, "synthetic_opponent": 1},
    # Edit here to add "imperium", "chaos" or "inferno". Only the registry_board engine reads it.
    content_sets=("base",),
)

# Shows that values depend on the ruleset. No running game selects it yet.
PROTOTYPE_VARIANT = Ruleset(
    "prototype_variant",
    combination_allowance=3,
    min_seats=2,
    max_seats=8,
    template_ids=("synthetic_second", "synthetic_first"),
    skill_parameters={"skill_syn_02": {"extra_combinations": 2}},
    entity_counts={"synthetic_double_a": 1, "synthetic_double_b": 4},
)
# end::rulesets[]
