"""Reads the packaged YAML definitions and checks them.

A definition holds only what is the same in every game mode. How many a mode adds is
registry data (``entity_registry``). Anything unexpected stops the load: an unknown or
missing field, a key written twice, a wrong type or a reference to nothing.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from importlib import resources
from typing import Any

import yaml

from karak2.engine.entities import EntityError
from karak2.engine.tiles import TileSetupError


def _text(value: object) -> bool:
    return type(value) is str and value != ""


def _whole(value: object) -> bool:
    return type(value) is int and value >= 0


def _positive(value: object) -> bool:
    return type(value) is int and value >= 1


def _flag(value: object) -> bool:
    return type(value) is bool


def _one_of(*allowed: str) -> Callable[[object], bool]:
    return lambda value: type(value) is str and value in allowed


def _injuries(value: object) -> bool:
    return type(value) is list and bool(value) and all(v in ("combat", "key") for v in value)


def _price(value: object) -> bool:
    """``None`` for an item never sold, else whole quantities of at least 1 by resource."""

    if value is None:
        return True
    return (
        type(value) is dict
        and bool(value)
        and set(value) <= {"food", "wood", "stone"}
        and all(map(_positive, value.values()))
    )


ENTITY_FIELDS: Mapping[str, Callable[[object], bool]] = {
    "name": _text,
    "strength": _positive,
    "loot_id": _text,
    "sort": _one_of("LIV", "UND", "DEM", "ITM"),
    "hp": _positive,
    "injury_modes": _injuries,
    "img_file": _text,
}

ITEM_FIELDS: Mapping[str, Callable[[object], bool]] = {
    "name": _text,
    "item_type": _one_of("weapon", "scroll", "key", "treasure", "furniture", "amulet", "dice", "cart"),
    "mobile": _flag,
    "str_mod": _whole,
    "effect": lambda value: value is None or _text(value),
    "value": lambda value: value is None or (type(value) in (int, float) and value >= 0),
    "price": _price,
    "active": _flag,
    "consumed": lambda value: value is None or _flag(value),
    "desc": _text,
    "img_file": _text,
}


DIE_SIDES = 6

FACE_FIELDS: Mapping[str, Callable[[object], bool]] = {
    "dm": _whole,
    "at": _whole,
    "effect": lambda value: value is None or _text(value),
}


BUILDING_FIELDS: Mapping[str, Callable[[object], bool]] = {
    "name": _text,
    "price": lambda value: value is not None and _price(value),
}


class _UniqueKeys(yaml.SafeLoader):
    """The safe loader, refusing a key written twice instead of keeping the last one."""

    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict:
        keys = [self.construct_object(key, deep=deep) for key, _ in node.value]
        if len(set(map(repr, keys))) != len(keys):
            raise yaml.constructor.ConstructorError(None, None, "a key is written twice", node.start_mark)
        return super().construct_mapping(node, deep)


def read_mapping(text: str, what: str, error: type[ValueError] = EntityError) -> dict:
    """The mapping in ``text``, refusing anything unreadable or written twice."""

    try:
        data = yaml.load(text, Loader=_UniqueKeys)
    except yaml.YAMLError as exc:
        raise error(f"{what}: not readable YAML: {exc}") from exc
    if not isinstance(data, dict):
        raise error(f"{what}: definitions are a mapping from id to fields.")
    return data


def parse(text: str, fields: Mapping[str, Callable[[object], bool]], what: str) -> dict[str, dict[str, Any]]:
    """The definitions in ``text`` by id, each holding exactly ``fields``."""

    data = read_mapping(text, what)
    for definition_id, raw in data.items():
        if not _text(definition_id) or not isinstance(raw, dict) or set(raw) != set(fields):
            raise EntityError(f"{what}: {definition_id!r} takes exactly {', '.join(fields)}.")
        wrong = [name for name, accepts in fields.items() if not accepts(raw[name])]
        if wrong:
            raise EntityError(f"{what}: {definition_id!r} has a bad value for {', '.join(wrong)}.")
    return data


def require_items(entities: Mapping[str, Mapping[str, Any]], items: Mapping[str, Any]) -> None:
    for definition_id, entity in entities.items():
        if entity["loot_id"] not in items:
            raise EntityError(f"{definition_id!r} names an unknown item: {entity['loot_id']!r}.")


def require_stock(content_sets: Mapping[str, Mapping[str, int]], items: Mapping[str, Mapping[str, Any]]) -> None:
    """Everything put up for sale is a defined item with a price, in a whole quantity."""

    for set_id, counts in content_sets.items():
        for item_id, count in counts.items():
            if item_id not in items or items[item_id]["price"] is None:
                raise EntityError(f"Content set {set_id!r} sells {item_id!r}, which is not an item with a price.")
            if not _whole(count):
                raise EntityError(f"Content set {set_id!r}: a count is a whole number, 0 or more.")


def parse_dice(text: str) -> dict[str, dict[str, Any]]:
    """The die definitions in ``text`` by id: the faces, and which face is on which side."""

    data = read_mapping(text, "dice.yaml")
    for die_id, die in data.items():
        if not _text(die_id) or not isinstance(die, dict) or set(die) != {"name", "faces", "sides"}:
            raise EntityError(f"dice.yaml: {die_id!r} takes exactly name, faces, sides.")
        faces, sides = die["faces"], die["sides"]
        if not _text(die["name"]) or not isinstance(faces, dict) or not faces:
            raise EntityError(f"dice.yaml: {die_id!r} needs a name and faces.")
        for face_id, face in faces.items():
            if not _text(face_id) or not isinstance(face, dict) or set(face) != set(FACE_FIELDS):
                raise EntityError(f"dice.yaml: {die_id!r} face {face_id!r} takes exactly {', '.join(FACE_FIELDS)}.")
            if not all(accepts(face[name]) for name, accepts in FACE_FIELDS.items()):
                raise EntityError(f"dice.yaml: {die_id!r} face {face_id!r} has a bad value.")
        if sides is None:  # not entered yet
            continue
        numbers = range(1, DIE_SIDES + 1)
        if not isinstance(sides, dict) or not all(map(_positive, sides)) or set(sides) != set(numbers):
            raise EntityError(f"dice.yaml: {die_id!r} has sides 1 to {DIE_SIDES}, or null.")
        if not all(map(_text, sides.values())) or set(sides.values()) != set(faces):
            raise EntityError(f"dice.yaml: the sides of {die_id!r} show each of its faces and no other.")
    return data


def parse_dice_graphics(text: str, dice: Mapping[str, Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """The picture sets in ``text`` by id, each with one picture for every face of its die."""

    data = read_mapping(text, "dice_graphics.yaml")
    for set_id, pictures in data.items():
        if not _text(set_id) or not isinstance(pictures, dict) or set(pictures) != {"die", "faces"}:
            raise EntityError(f"dice_graphics.yaml: {set_id!r} takes exactly die, faces.")
        die_id, files = pictures["die"], pictures["faces"]
        if not _text(die_id) or die_id not in dice:
            raise EntityError(f"dice_graphics.yaml: {set_id!r} names an unknown die: {die_id!r}.")
        if not isinstance(files, dict) or set(files) != set(dice[die_id]["faces"]) or not all(map(_text, files.values())):
            raise EntityError(f"dice_graphics.yaml: {set_id!r} takes one picture for each face of {die_id!r}.")
    missing = set(dice) - {pictures["die"] for pictures in data.values()}
    if missing:
        raise EntityError(f"dice_graphics.yaml: no pictures for {', '.join(sorted(missing))}.")
    return data


def _read(name: str) -> str:
    return resources.files("karak2").joinpath("content", name).read_text(encoding="utf-8")


def load_content() -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """The packaged entity and item definitions, checked against each other."""

    entities = parse(_read("entities.yaml"), ENTITY_FIELDS, "entities.yaml")
    items = parse(_read("items.yaml"), ITEM_FIELDS, "items.yaml")
    require_items(entities, items)
    return entities, items


def load_tiles() -> dict[str, Any]:
    """The packaged tile definitions. Their fields are checked by ``engine.tiles.load_registry``."""

    return read_mapping(_read("tiles.yaml"), "tiles.yaml", TileSetupError)


def load_dice() -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """The packaged die definitions and their pictures, checked against each other."""

    dice = parse_dice(_read("dice.yaml"))
    return dice, parse_dice_graphics(_read("dice_graphics.yaml"), dice)


def load_buildings() -> dict[str, dict[str, Any]]:
    """The packaged building definitions."""

    return parse(_read("buildings.yaml"), BUILDING_FIELDS, "buildings.yaml")
