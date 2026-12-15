import pytest

from game.game_logic import Board, Character, CharType, HallType, Location, LocationType, RoomType


def test_hallway_neighbors():
    board = Board()
    study_hall = board.get_location(HallType.STUDY_HALL.value)
    assert {loc.name.value for loc in study_hall.get_neighbors()} == {"study", "hall"}

    hall_lounge = board.get_location(HallType.HALL_LOUNGE.value)
    assert {loc.name.value for loc in hall_lounge.get_neighbors()} == {"hall", "lounge"}


def test_room_neighbors():
    board = Board()
    # study is a corner room: two hallways plus a secret passage to kitchen
    study = board.get_location(RoomType.STUDY.value)
    assert {loc.name.value for loc in study.get_neighbors()} == {
        "study-hall",
        "study-library",
        "kitchen",
    }

    # hall is not a corner room, so it has no secret passage
    hall = board.get_location(RoomType.HALL.value)
    assert {loc.name.value for loc in hall.get_neighbors()} == {
        "study-hall",
        "hall-billiard_room",
        "hall-lounge",
    }


@pytest.mark.parametrize(
    "data_dict, location",
    [
        (
            {"location_type": LocationType.HALLWAY.value, "name": HallType.BALLROOM_KITCHEN.value},
            Location(LocationType.HALLWAY.value, HallType.BALLROOM_KITCHEN.value),
        ),
        (
            {"location_type": LocationType.ROOM.value, "name": RoomType.LOUNGE.value},
            Location(LocationType.ROOM.value, RoomType.LOUNGE.value),
        ),
    ],
)
def test_load_location(data_dict, location):
    assert Location.from_dict(data_dict) == location


@pytest.mark.parametrize(
    "data_dict, location",
    [
        (
            {"location_type": LocationType.HALLWAY.value, "name": HallType.BALLROOM_KITCHEN.value},
            Location(LocationType.HALLWAY.value, HallType.BALLROOM_KITCHEN.value),
        ),
        (
            {"location_type": LocationType.ROOM.value, "name": RoomType.LOUNGE.value},
            Location(LocationType.ROOM.value, RoomType.LOUNGE.value),
        ),
    ],
)
def test_save_location(data_dict, location):
    out_dict = location.to_dict()

    assert len(out_dict) == len(data_dict)
    assert set(out_dict.keys()) == set(data_dict.keys())
    assert out_dict["location_type"] == data_dict["location_type"]
    assert out_dict["name"] == data_dict["name"]


@pytest.mark.parametrize(
    "data_dict",
    [
        {"location_type": LocationType.HALLWAY.value, "name": HallType.BALLROOM_KITCHEN.value},
        {"location_type": LocationType.ROOM.value, "name": RoomType.LOUNGE.value},
    ],
)
def test_load_save_location(data_dict):
    out_dict = Location.from_dict(data_dict).to_dict()

    assert len(out_dict) == len(data_dict)
    assert set(out_dict.keys()) == set(data_dict.keys())
    assert out_dict["location_type"] == data_dict["location_type"]
    assert out_dict["name"] == data_dict["name"]


@pytest.mark.parametrize(
    "location_name",
    [
        (HallType.BALLROOM_KITCHEN.value),
        (HallType.STUDY_HALL.value),
        (HallType.LIBRARY_BILLIARD_ROOM.value),
    ],
)
def test_board_hallway_occcupied(location_name):
    location = Location(LocationType.HALLWAY.value, location_name)
    character1 = Character(CharType.COLONEL_MUSTARD.value)
    character2 = Character(CharType.MISS_SCARLET.value)
    board = Board()

    assert not board.is_hallway_occupied(location, [character1, character2])

    character1.move_to(location)

    assert board.is_hallway_occupied(location, [character1])
    assert not board.is_hallway_occupied(location, [character2])
    assert board.is_hallway_occupied(location, [character1, character2])


@pytest.mark.parametrize("room", list(RoomType))
def test_get_location_room(room):
    board = Board()
    loc = board.get_location(room.value)
    assert loc is not None
    assert loc.location_type == LocationType.ROOM
    assert loc.name == room


@pytest.mark.parametrize("hallway", list(HallType))
def test_get_location_hallway(hallway):
    board = Board()
    loc = board.get_location(hallway.value)
    assert loc is not None
    assert loc.location_type == LocationType.HALLWAY
    assert loc.name == hallway


@pytest.mark.parametrize("bad_id", ["nowhere", "room", ""])
def test_get_location_unknown(bad_id):
    # "room" is a LocationType value, not a place id; it must not crash
    board = Board()
    assert board.get_location(bad_id) is None
