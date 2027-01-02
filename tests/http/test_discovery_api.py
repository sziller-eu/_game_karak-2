"""Discovery over HTTP: authority, revisions, one view for everyone, and coming back (issue 58)."""

from __future__ import annotations

from http_helpers import auth, client_for, make_app, state
from karak2.engines import registry_board
from test_registry_board_api import started


def send(client, person, game, command, payload=None, revision=None):
    if revision is None:
        revision = state(client, person).json()["revision"]
    return client.post(f"/api/games/{game}/commands", json={"command": command, "payload": payload or {}},
                       headers=auth(person["participant_token"], revision))


def setting():
    client = client_for(make_app(engine="registry_board"))
    host, guest, _ = started(client)
    target = next(c["payload"] for c in state(client, host).json()["interaction"]["decision"]["choices"]
                  if c["command"] == "discover")
    return client, host, guest, host["game_id"], target


def test_sharing_the_origin_gives_no_say_over_the_placement():
    client, host, guest, game, target = setting()
    assert len(set(state(client, host).json()["board"]["player_tiles"].values())) == 1  # both on one tile
    assert send(client, host, game, "discover", target).status_code == 200
    before = state(client, host).json()

    for command, payload in (("rotate_placement", {"turn": "left"}), ("confirm_placement", {}), ("discover", target)):
        response = send(client, guest, game, command, payload)
        assert response.status_code == 403, response.text
    assert state(client, host).json() == before
    seen = state(client, guest).json()
    assert seen["game"]["pending_placement"] == before["game"]["pending_placement"]
    assert seen["board"] == before["board"] and seen["game"]["draw_pools"] == {"pool_1": 17, "pool_2": 10}


def test_a_repeated_or_stale_request_does_nothing():
    client, host, _, game, target = setting()
    revision = state(client, host).json()["revision"]
    assert send(client, host, game, "discover", target, revision).status_code == 200
    again = send(client, host, game, "discover", target, revision)
    assert again.status_code == 409, again.text

    drawn = state(client, host).json()
    assert drawn["revision"] == revision + 1 and drawn["game"]["draw_pools"]["pool_1"] == 17
    assert send(client, host, game, "discover", target).status_code == 409  # not offered while pending
    assert send(client, host, game, "confirm_placement").status_code == 200
    stale = send(client, host, game, "confirm_placement", revision=drawn["revision"])
    assert stale.status_code == 409
    done = state(client, host).json()
    assert done["revision"] == drawn["revision"] + 1 and len(done["board"]["tiles"]) == 4


def test_a_stale_or_repeated_confirmation_populates_once():
    client, host, guest, game, target = setting()
    assert send(client, host, game, "discover", target).status_code == 200
    revision = state(client, host).json()["revision"]
    assert send(client, host, game, "confirm_placement", revision=revision).status_code == 200
    done = state(client, host).json()

    for stale in (revision, done["revision"]):
        assert send(client, host, game, "confirm_placement", revision=stale).status_code == 409
    assert state(client, host).json() == done
    assert len(done["game"]["entities"]) == 1 and done["game"]["entity_pool"] == 22
    assert state(client, guest).json()["game"]["entities"] == done["game"]["entities"]


def test_the_pending_tile_is_there_again_on_coming_back():
    client, host, guest, game, target = setting()
    send(client, host, game, "discover", target)
    send(client, host, game, "rotate_placement", {"turn": "left"})
    first = [state(client, person).json() for person in (host, guest)]
    again = [state(client, person).json() for person in (host, guest)]

    assert first == again
    assert first[0]["game"]["pending_placement"] == first[1]["game"]["pending_placement"] is not None
    assert send(client, host, game, "confirm_placement").status_code == 200


def test_after_the_final_tile_discovery_is_no_longer_an_available_command(monkeypatch):
    defaults = list(registry_board.RegistryBoard.__init__.__defaults__)
    defaults[1] = {"base": {"mandatory": True, "pools": {"HEX6A_h_start": (1, 0), "HEX6A_w_terrain": (3, 0)}}}
    monkeypatch.setattr(registry_board.RegistryBoard.__init__, "__defaults__", tuple(defaults))
    client, host, guest, game, target = setting()

    assert send(client, host, game, "discover", target).status_code == 200
    pending = state(client, host).json()
    assert pending["game"]["draw_pools"] == {"pool_1": 0, "pool_2": 0}
    assert pending["available_commands"] == ["confirm_placement", "rotate_placement"]
    assert send(client, host, game, "rotate_placement", {"turn": "left"}).status_code == 200
    assert send(client, host, game, "confirm_placement").status_code == 200

    for person in (host, guest):
        seen = state(client, person).json()
        assert "discover" not in seen["available_commands"]
        assert not [c for c in seen["interaction"]["decision"]["choices"] if c["command"] == "discover"]
        assert seen["game"]["draw_pools"] == {"pool_1": 0, "pool_2": 0}
    again = send(client, host, game, "discover", target)
    assert again.status_code == 409 and again.json()["error"]["code"] == "command_not_offered", again.text


def test_a_malformed_request_is_refused_without_a_revision():
    client, host, _, game, _ = setting()
    revision = state(client, host).json()["revision"]
    for payload in ({"q": "1", "r": 0}, {"q": 1, "r": 0, "rotation": 2}):
        assert send(client, host, game, "discover", payload).status_code in (400, 422)
    assert state(client, host).json()["revision"] == revision
