"""Separation between infrastructure, session/runtime, engine contract and engines.

These tests read the source with ``ast``; they check what the code imports, not
what it claims to do.
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

import pytest

from karak2.engine import GameEngine
from karak2.engines import ENGINE_FACTORIES, create_engine
from karak2.engines.placeholder import DISCOVERY_COMMANDS, ITEM_COMMANDS, SCAFFOLD_COMMANDS, PlaceholderEngine

PACKAGE = Path(__file__).resolve().parents[2] / "src" / "karak2"
STDLIB = set(sys.stdlib_module_names)


def imports_of(path: Path) -> set[str]:
    """Absolute module names imported by a source file."""

    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, f"{path}: relative imports are not used in this project"
            found.add(node.module or "")
    return found


def modules(subpackage: str) -> list[Path]:
    return sorted((PACKAGE / subpackage).rglob("*.py"))


def top_levels(names: set[str]) -> set[str]:
    return {name.split(".")[0] for name in names if name}


def starts_with_any(names: set[str], prefixes: tuple[str, ...]) -> list[str]:
    return sorted(n for n in names if any(n == p or n.startswith(p + ".") for p in prefixes))


@pytest.mark.parametrize("path", modules("runtime"), ids=lambda p: p.name)
def test_runtime_depends_only_on_the_standard_library_the_engine_contract_and_itself(path):
    names = imports_of(path)

    assert top_levels(names) <= STDLIB | {"karak2"}, sorted(top_levels(names) - STDLIB - {"karak2"})
    assert starts_with_any(names, ("karak2",)) == sorted(
        n for n in names if n == "karak2.engine" or n.startswith("karak2.runtime")
    ), "the runtime may import only karak2.engine and karak2.runtime.*"


@pytest.mark.parametrize("path", modules("runtime"), ids=lambda p: p.name)
def test_runtime_has_no_network_or_web_framework_dependency(path):
    assert starts_with_any(imports_of(path), ("fastapi", "starlette", "uvicorn", "http", "socket", "asyncio")) == []


@pytest.mark.parametrize("path", modules("engine"), ids=lambda p: p.name)
def test_the_engine_contract_imports_nothing_from_the_runtime_or_any_engine(path):
    names = imports_of(path)

    assert top_levels(names) <= STDLIB | {"karak2"}
    assert starts_with_any(names, ("karak2.runtime", "karak2.engines", "karak2.routers", "karak2.core", "karak2.app")) == []


@pytest.mark.parametrize("path", modules("engines"), ids=lambda p: p.name)
def test_engines_depend_on_the_contract_only_never_on_the_runtime(path):
    names = imports_of(path)

    # One module reads the YAML definitions; nothing else in the engines needs a third party.
    allowed = {"yaml"} if path.name == "content_loader.py" else set()
    assert top_levels(names) <= STDLIB | {"karak2"} | allowed
    assert starts_with_any(names, ("karak2.runtime", "karak2.routers", "karak2.core", "karak2.app", "karak2.cli")) == []


def test_the_placeholder_engine_imports_only_the_contract():
    names = imports_of(PACKAGE / "engines" / "placeholder.py")

    assert {n for n in names if n.startswith("karak2")} == {
        "karak2.engine",
        "karak2.engine.discovery",
        "karak2.engine.entities",
        "karak2.engine.holdings",
        "karak2.engine.player",
        "karak2.engine.population",
        "karak2.engine.rules",
        "karak2.engine.skills",
        "karak2.engines.board_source",
        "karak2.engines.character_catalog",
        "karak2.engines.entity_catalog",
        "karak2.engines.gameplay_config",
    }
    player = imports_of(PACKAGE / "engine" / "player.py")
    assert {n for n in player if n.startswith("karak2")} == {"karak2.engine.skills"}
    entities = imports_of(PACKAGE / "engine" / "entities.py")
    assert {n for n in entities if n.startswith("karak2")} == set()
    definitions = imports_of(PACKAGE / "engines" / "entity_catalog.py")
    assert {n for n in definitions if n.startswith("karak2")} == {"karak2.engine.entities"}
    catalogue = imports_of(PACKAGE / "engines" / "character_catalog.py")
    assert {n for n in catalogue if n.startswith("karak2")} == {"karak2.engine.skills"}
    config = imports_of(PACKAGE / "engines" / "gameplay_config.py")
    assert {n for n in config if n.startswith("karak2")} == {"karak2.engine.rules"}
    data = imports_of(PACKAGE / "engines" / "synthetic_board.py")
    assert {n for n in data if n.startswith("karak2")} == {"karak2.engine.board"}
    supply = imports_of(PACKAGE / "engine" / "tiles.py")
    assert {n for n in supply if n.startswith("karak2")} == {"karak2.engine.board"}
    discovery = imports_of(PACKAGE / "engine" / "discovery.py")
    assert {n for n in discovery if n.startswith("karak2")} == {"karak2.engine.board"}
    population = imports_of(PACKAGE / "engine" / "population.py")
    assert {n for n in population if n.startswith("karak2")} == {"karak2.engine.entities", "karak2.engine.tiles"}
    for name in ("tile_registry.py", "starting_layout.py", "entity_registry.py", "trade_registry.py", "dice_registry.py", "building_registry.py"):
        assert imports_of(PACKAGE / "engines" / name) == set()  # data only


INFRASTRUCTURE = [
    *modules("core"),
    PACKAGE / "auth.py",
    PACKAGE / "policy.py",
    PACKAGE / "app.py",
    PACKAGE / "cli.py",
    PACKAGE / "version.py",
    PACKAGE / "routers" / "ops.py",
    PACKAGE / "routers" / "frontend.py",
    PACKAGE / "routers" / "artwork.py",
]


@pytest.mark.parametrize("path", INFRASTRUCTURE, ids=lambda p: p.name)
def test_application_infrastructure_knows_nothing_of_runtime_or_engines(path):
    """Application authentication, creation policy, configuration and the app shell stay independent of games."""

    assert starts_with_any(imports_of(path), ("karak2.runtime", "karak2.engine", "karak2.engines")) == []


@pytest.mark.parametrize("path", [*modules("web"), PACKAGE / "routers" / "games.py"], ids=lambda p: p.name)
def test_the_http_adapter_may_use_the_runtime_but_never_reaches_into_engine_modules(path):
    """The adapter selects an engine by name through the factory table; it never imports one directly."""

    assert starts_with_any(imports_of(path), ("karak2.engines.placeholder",)) == []


@pytest.mark.parametrize("path", modules("runtime"), ids=lambda p: p.name)
def test_the_runtime_knows_nothing_of_http_deployment_or_authentication(path):
    names = imports_of(path)

    assert starts_with_any(names, ("karak2.web", "karak2.routers", "karak2.auth", "karak2.policy", "karak2.core", "karak2.app")) == []


def test_the_placeholder_satisfies_the_engine_contract():
    engine = PlaceholderEngine()

    assert isinstance(engine, GameEngine)
    assert engine.engine_id == "placeholder"
    assert set(engine.commands()) == SCAFFOLD_COMMANDS


# The same scaffolding engine, registered once per board source.
SCAFFOLD_ENGINES = {"placeholder", "registry_board"}


def test_scaffold_commands_belong_only_to_the_prototype_engines():
    for engine_id in ENGINE_FACTORIES:
        engine = create_engine(engine_id)
        declared = set(engine.commands())
        assert engine.engine_id == engine_id
        if engine_id in SCAFFOLD_ENGINES:
            assert type(engine) is PlaceholderEngine  # one body of gameplay logic
            assert declared == SCAFFOLD_COMMANDS | (DISCOVERY_COMMANDS | ITEM_COMMANDS if engine_id == "registry_board" else set())
        else:
            assert declared.isdisjoint(SCAFFOLD_COMMANDS), f"{engine_id} must not declare scaffold commands"


def test_scaffold_command_names_appear_only_in_the_placeholder_module():
    pattern = re.compile(r"pass_turn|finish_game|test_request|test_response|test_mark|skip_movement|test_action|skip_action|test_resolve|test_extra|test_suppress|test_adjust|test_defeat|test_pick_up|test_drop")
    offenders = [
        str(path.relative_to(PACKAGE))
        for path in sorted(PACKAGE.rglob("*.py"))
        if pattern.search(path.read_text(encoding="utf-8")) and path.name != "placeholder.py"
    ]

    assert offenders == []


def _offenders(pattern: re.Pattern[str], paths: list[Path]) -> list[str]:
    return [str(p.relative_to(PACKAGE)) for p in paths if pattern.search(p.read_text(encoding="utf-8"))]


def test_no_game_mechanics_vocabulary_in_runtime_contract_or_engines():
    mechanics = re.compile(
        r"(?i)\b(dungeon|tile|hero|profession|monster|treasure|dice|fight|combat|inventory|card)\b"
    )

    # The board model is the one accepted place for tiles, and the skill model and its
    # catalogue the one accepted place for the "hero" skill category. Nothing else is exempt.
    board_model = {PACKAGE / "engine" / "board.py", PACKAGE / "engines" / "synthetic_board.py"}
    board_model |= {PACKAGE / "engine" / "tiles.py", PACKAGE / "engines" / "tile_registry.py"}
    board_model |= {PACKAGE / "engine" / "discovery.py"}
    board_model |= {PACKAGE / "engines" / "starting_layout.py"}
    board_model |= {PACKAGE / "engines" / "board_source.py", PACKAGE / "engines" / "registry_board.py"}
    # The population modules say which tiles get entities, and the data names Karak 1's loot.
    board_model |= {PACKAGE / "engine" / "population.py"}
    # The entity registry is the one accepted place that names monster tokens.
    entity_model = {PACKAGE / "engines" / "entity_registry.py"}
    # The dice supply counts the army dice.
    dice_supply = PACKAGE / "engines" / "dice_registry.py"
    # Held items name the one item type that is never held.
    holding_rules = PACKAGE / "engine" / "holdings.py"
    assert _offenders(re.compile(mechanics.pattern.replace("dice|", "")), [dice_supply, holding_rules]) == []
    skill_model = {PACKAGE / "engine" / "skills.py", PACKAGE / "engines" / "character_catalog.py"}
    # The loader names the definition files and the values they may use, some of which are mechanics words.
    loader = PACKAGE / "engines" / "content_loader.py"
    without_values = re.compile(mechanics.pattern.replace("tile|", "").replace("treasure|", "").replace("combat|", "").replace("dice|", ""))
    assert _offenders(without_values, [loader]) == []
    # The ruleset limits held items by type, Soul Stones among them.
    ruleset_values = PACKAGE / "engines" / "gameplay_config.py"
    assert _offenders(re.compile(mechanics.pattern.replace("treasure|", "")), [ruleset_values]) == []
    everything = [*modules("runtime"), *modules("engine"), *modules("engines")]
    assert _offenders(mechanics, [p for p in everything if p not in board_model | skill_model | entity_model | {loader, dice_supply, holding_rules, ruleset_values}]) == []
    without_tiles = re.compile(mechanics.pattern.replace("tile|", ""))
    assert _offenders(without_tiles, sorted(board_model)) == []
    without_monsters = re.compile(mechanics.pattern.replace("tile|", "").replace("monster|", ""))
    assert _offenders(without_monsters, sorted(entity_model)) == []
    without_heroes = re.compile(mechanics.pattern.replace("hero|", ""))
    assert _offenders(without_heroes, sorted(skill_model)) == []


@pytest.mark.parametrize("path", modules("runtime"), ids=lambda p: p.name)
def test_the_runtime_passes_a_board_through_without_knowing_its_contents(path):
    """It may name the published snapshot, never the board model behind it."""

    tree = ast.parse(path.read_text(encoding="utf-8"))
    imported = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("karak2.engine")
        for alias in node.names
    }

    assert not imported & {"board", "Board", "BoardError", "TileDefinition", "TileInstance"}
    assert "karak2.engine.board" not in imports_of(path)
    assert not re.search(r"(?i)\b(tiles?|exits?|rotation|connections?)\b", path.read_text(encoding="utf-8"))


def test_runtime_and_contract_do_not_even_name_the_game():
    # Engines may say "no Karak 2 rules" in prose; the neutral layers must not name the game.
    # (The package name ``karak2`` and names like ``Karak2Error`` are not the standalone word.)
    assert _offenders(re.compile(r"(?i)\bkarak\b"), [*modules("runtime"), *modules("engine")]) == []


def test_unknown_engines_are_refused_by_name():
    with pytest.raises(ValueError, match="Unknown engine 'nope'"):
        create_engine("nope")


def test_every_engine_instance_is_independent():
    first, second = create_engine("placeholder"), create_engine("placeholder")

    assert first is not second
