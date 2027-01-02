from karak2.engines import building_registry, content_loader, tile_registry


def test_every_registered_building_is_defined():
    buildings = content_loader.load_buildings()
    named = set(building_registry.PLAYER_SET)
    for per_set in (building_registry.OFFER, building_registry.PRICE_CHANGES):
        assert set(per_set) == set(tile_registry.CONTENT_SETS)
        named.update(*per_set.values())

    assert named == set(buildings)


def test_the_chaos_offer_has_fifteen_tokens_and_reprices_the_glory_banners():
    assert sum(building_registry.OFFER["chaos"].values()) == 15
    assert content_loader.load_buildings()["glory_banners"]["price"] == {"food": 3, "wood": 3}
    assert building_registry.PRICE_CHANGES["chaos"] == {"glory_banners": {"wood": 1}}
