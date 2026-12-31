"""registry_board over HTTP: start-up, the default, and what host and guest are told (issue 54, B)."""

from __future__ import annotations

import dataclasses
import json

import pytest

from http_helpers import auth, client_for, config, create_game, join_game, make_app, state
from karak2.core.deployment import ConfigError
from karak2.engines import gameplay_config, registry_board


def started(client):
    host = create_game(client)
    guest = join_game(client, host["room_code"])
    base = f"/api/games/{host['game_id']}"
    revision = state(client, host).json()["revision"]
    for person in (host, guest):
        added = client.post(f"{base}/seats", json={"display_name": person["participant"]["display_name"]},
                            headers=auth(host["participant_token"], revision))
        assert added.status_code in (200, 201), added.text
        revision = added.json()["revision"]
    seen = state(client, host).json()
    for seat, person in zip(seen["seats"], (host, guest)):
        assigned = client.put(f"{base}/seats/{seat['player_id']}/owner",
                              json={"participant_id": person["participant"]["participant_id"]},
                              headers=auth(host["participant_token"], revision))
        assert assigned.status_code == 200, assigned.text
        revision = assigned.json()["revision"]
    response = client.post(f"{base}/start", headers=auth(host["participant_token"], revision))
    assert response.status_code == 200, response.text
    return host, guest, response


def test_registry_board_is_the_default_and_placeholder_stays_selectable():
    assert config().engine_id == "registry_board"
    client = client_for(make_app(engine="placeholder"))
    host, _, _ = started(client)
    seen = state(client, host).json()

    assert seen["engine_id"] == "placeholder" and len(seen["board"]["tiles"]) == 19
    assert "draw_pools" not in seen["game"]


def test_host_and_guest_see_the_same_counts_and_no_hidden_tile():
    app = make_app(engine="registry_board")
    client = client_for(app)
    host, guest, start = started(client)
    views = [state(client, person).json() for person in (host, guest)]
    runtime_texts = [start.text, *(state(client, person).text for person in (host, guest))]

    assert [v["engine_id"] for v in views] == ["registry_board"] * 2
    assert views[0]["game"]["draw_pools"] == views[1]["game"]["draw_pools"] == {"pool_1": 18, "pool_2": 10}
    assert views[0]["board"] == views[1]["board"] and len(views[0]["board"]["tiles"]) == 3
    shown = {t["tile_id"] for t in views[0]["board"]["tiles"]}
    for text in runtime_texts:
        hidden = [tile for tile in ("HEX2A_sss_terrain", "HEX5A_w_terrain", "HEX6A_x_hell") if tile in text]
        assert hidden == [] and "seed" not in text and ".png" not in text
        ids = {value for value in _strings(json.loads(text)) if value[:1] == "t" and value[1:].isdigit()}
        assert ids <= {t["instance_id"] for t in views[0]["board"]["tiles"]}
    assert shown == {"HEX6A_h_start", "HEX6A_w_terrain"}
    published = {t["tile_id"]: (t["geometry"], t["artwork_id"]) for t in views[0]["board"]["tiles"]}
    assert published == {
        "HEX6A_h_start": ("HEX_6A", "hex6a_h_start"),
        "HEX6A_w_terrain": ("HEX_6A", "hex6a_w_terrain"),
    }


def _strings(value):
    if isinstance(value, dict):
        for key, item in value.items():
            yield from _strings(key)
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)
    elif isinstance(value, str):
        yield value


def test_a_bad_content_selection_stops_start_up(monkeypatch):
    broken = dataclasses.replace(gameplay_config.PROTOTYPE, content_sets=("base", "dragons"))
    monkeypatch.setattr("karak2.engines.PlaceholderEngine.__init__.__defaults__", (None, broken, None))

    with pytest.raises(ConfigError, match="registry_board.*Unknown content set: 'dragons'"):
        make_app(engine="registry_board")


@pytest.mark.parametrize(
    "name,value,message",
    [
        ("STARTING_LAYOUT", ({"tile": "nothing", "q": 0, "r": 0, "rotation": 0},), "unknown tile"),
        ("START_POSITION", (5, 5), "holds no tile"),
    ],
)
def test_a_bad_layout_stops_start_up(monkeypatch, name, value, message):
    defaults = list(registry_board.RegistryBoard.__init__.__defaults__)
    defaults[2 if name == "STARTING_LAYOUT" else 3] = value
    monkeypatch.setattr(registry_board.RegistryBoard.__init__, "__defaults__", tuple(defaults))

    with pytest.raises(ConfigError, match=message):
        make_app(engine="registry_board")
