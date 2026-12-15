"""Focused tests for RulesEngine move, suggest, and disprove operations."""

from game.game_logic import (
    Card,
    CardType,
    CaseFile,
    Character,
    CharType,
    Game,
    GameStatus,
    HallType,
    Location,
    LocationType,
    Player,
    RoomType,
    Suggestion,
    WeaponType,
)
from game.rules_engine import Reason, RulesEngine


def make_game():
    players = [Player(f"p{i}", f"Player {i}") for i in range(3)]
    for player, character_type in zip(players, list(CharType)[:3], strict=True):
        player.set_character(Character(character_type.value))

    game = Game("test-game", players[0])
    for player in players[1:]:
        game.add_player(player)

    game.turn_order = [player.player_id for player in players]
    game.status = GameStatus.STARTED
    game.case_file = CaseFile(
        Card(CardType.ROOM.value, RoomType.STUDY.value),
        Card(CardType.WEAPON.value, WeaponType.ROPE.value),
        Card(CardType.CHARACTER.value, CharType.MISS_SCARLET.value),
    )
    return game, players


def room(name):
    return Location(LocationType.ROOM.value, name)


def hallway(name):
    return Location(LocationType.HALLWAY.value, name)


def weapon(name):
    return Card(CardType.WEAPON.value, name)


def room_card(name):
    return Card(CardType.ROOM.value, name)


def character(name):
    return Card(CardType.CHARACTER.value, name)


# -------------------------------- movement --------------------------------


def test_move_from_hallway_into_adjacent_room():
    game, players = make_game()
    scarlet = players[0]
    assert scarlet.character.get_location() == hallway(HallType.HALL_LOUNGE.value)
    assert RulesEngine().perform_move(game, scarlet, room(RoomType.LOUNGE.value)) == (
        True,
        Reason.OK,
    )
    assert scarlet.character.get_location() == room(RoomType.LOUNGE.value)


def test_move_uses_secret_passage_between_corner_rooms():
    game, players = make_game()
    scarlet = players[0]
    # start the turn in the study corner room, already there so no move used
    scarlet.character.move_to(room(RoomType.STUDY.value))
    scarlet.character.moved_this_turn = False
    assert RulesEngine().perform_move(game, scarlet, room(RoomType.KITCHEN.value)) == (
        True,
        Reason.OK,
    )
    assert scarlet.character.get_location() == room(RoomType.KITCHEN.value)


def test_move_rejects_non_current_player():
    game, players = make_game()
    assert RulesEngine().validate_move(game, players[1], room(RoomType.LOUNGE.value)) == (
        False,
        Reason.NOT_CURR_PLAYER_MSG,
    )


def test_move_rejects_when_game_not_started():
    game, players = make_game()
    game.status = GameStatus.LOBBY
    assert RulesEngine().validate_move(game, players[0], room(RoomType.LOUNGE.value)) == (
        False,
        Reason.GAME_NOT_STARTED_MSG,
    )


def test_move_rejects_second_move_in_same_turn():
    game, players = make_game()
    players[0].character.moved_this_turn = True
    assert RulesEngine().validate_move(game, players[0], room(RoomType.LOUNGE.value)) == (
        False,
        Reason.ALREADY_MOVED,
    )


def test_move_rejects_unreachable_location():
    game, players = make_game()
    # scarlet is in hall-lounge; the kitchen is not adjacent
    assert RulesEngine().validate_move(game, players[0], room(RoomType.KITCHEN.value)) == (
        False,
        Reason.LOCATION_UNREACHABLE,
    )


def test_move_rejects_occupied_hallway():
    game, players = make_game()
    scarlet = players[0]
    # scarlet starts the turn in the lounge and has not moved yet
    scarlet.character.move_to(room(RoomType.LOUNGE.value))
    scarlet.character.moved_this_turn = False
    # mustard sits in the hall-lounge hallway adjacent to the lounge
    players[1].character.move_to(hallway(HallType.HALL_LOUNGE.value))
    assert RulesEngine().validate_move(game, scarlet, hallway(HallType.HALL_LOUNGE.value)) == (
        False,
        Reason.HALLWAY_OCCUPIED,
    )


def test_move_rejects_eliminated_player():
    game, players = make_game()
    players[0].eliminate()
    assert RulesEngine().validate_move(game, players[0], room(RoomType.LOUNGE.value)) == (
        False,
        Reason.PLAYER_ELIMINATED,
    )


# ------------------------------ suggestions ------------------------------


def _place_current_player_in_room(players):
    players[0].character.move_to(room(RoomType.LOUNGE.value))


def test_suggest_from_a_room_starts_a_round():
    game, players = make_game()
    _place_current_player_in_room(players)
    assert RulesEngine().perform_suggest(
        game, players[0], character(CharType.COLONEL_MUSTARD.value), weapon(WeaponType.KNIFE.value)
    ) == (True, Reason.OK)
    assert game.suggestion_round is True


def test_suggest_rejected_in_hallway():
    game, players = make_game()
    # scarlet starts in the hall-lounge hallway
    assert RulesEngine().validate_suggest(
        game, players[0], character(CharType.COLONEL_MUSTARD.value), weapon(WeaponType.KNIFE.value)
    ) == (False, Reason.SUGGEST_IN_HALLWAY)


def test_suggest_rejected_during_active_round():
    game, players = make_game()
    game.suggestion_round = True
    game.disprove_turn_index = 1
    # during a round the current player is the disprove-turn player
    assert RulesEngine().validate_suggest(
        game, players[1], character(CharType.PROFESSOR_PLUM.value), weapon(WeaponType.KNIFE.value)
    ) == (False, Reason.SUGGEST_DURING_SUGGEST)


def test_suggest_rejected_twice_in_same_location():
    game, players = make_game()
    _place_current_player_in_room(players)
    players[0].character.suggested_in_curr_loc = True
    assert RulesEngine().validate_suggest(
        game, players[0], character(CharType.COLONEL_MUSTARD.value), weapon(WeaponType.KNIFE.value)
    ) == (False, Reason.SUGGESTED_THIS_LOC)


def test_suggest_rejected_twice_in_same_turn():
    game, players = make_game()
    _place_current_player_in_room(players)
    RulesEngine().perform_suggest(
        game, players[0], character(CharType.COLONEL_MUSTARD.value), weapon(WeaponType.KNIFE.value)
    )
    game.stop_suggest_round()
    # moving to a new room clears the per-location flag but not the per-turn one
    players[0].character.move_to(room(RoomType.CONSERVATORY.value))
    assert RulesEngine().validate_suggest(
        game, players[0], character(CharType.PROFESSOR_PLUM.value), weapon(WeaponType.KNIFE.value)
    ) == (False, Reason.SUGGESTED_THIS_TURN)


# ------------------------------- disproves -------------------------------


def _start_round(game, players, disprove_idx=1, held_weapon=None):
    game.suggestion_round = True
    game.disprove_turn_index = disprove_idx
    game.current_suggestion = Suggestion(
        players[0],
        weapon(WeaponType.KNIFE.value),
        room_card(RoomType.LOUNGE.value),
        character(CharType.COLONEL_MUSTARD.value),
    )
    if held_weapon is not None:
        players[disprove_idx].add_card(held_weapon)


def test_disprove_rejected_outside_round():
    game, players = make_game()
    assert RulesEngine().validate_disprove(game, players[0], None) == (
        False,
        Reason.DISPROVE_DURING_NOT_SUGGEST,
    )


def test_disprove_rejects_pass_with_matching_card():
    game, players = make_game()
    _start_round(game, players, disprove_idx=1, held_weapon=weapon(WeaponType.KNIFE.value))
    assert RulesEngine().validate_disprove(game, players[1], None) == (
        False,
        Reason.PASSING_WITH_VALID_DISPROVE,
    )


def test_disprove_rejects_card_not_in_suggestion():
    game, players = make_game()
    _start_round(game, players, disprove_idx=1)
    players[1].add_card(weapon(WeaponType.ROPE.value))
    assert RulesEngine().validate_disprove(game, players[1], weapon(WeaponType.ROPE.value)) == (
        False,
        Reason.INVALID_DISPROVE_CARD,
    )


def test_disprove_with_matching_card_ends_round():
    game, players = make_game()
    _start_round(game, players, disprove_idx=1, held_weapon=weapon(WeaponType.KNIFE.value))
    assert RulesEngine().perform_disprove(game, players[1], weapon(WeaponType.KNIFE.value)) == (
        True,
        Reason.OK,
    )
    assert game.suggestion_round is False
    assert game.current_suggestion is None
    assert game.last_suggestion is not None
    assert game.last_suggestion.disprover == players[1].player_id


def test_eliminated_player_can_still_disprove():
    game, players = make_game()
    _start_round(game, players, disprove_idx=1, held_weapon=weapon(WeaponType.KNIFE.value))
    players[1].eliminate()
    # eliminated players are still prompted and may show a card (FR-RE-16)
    assert RulesEngine().perform_disprove(game, players[1], weapon(WeaponType.KNIFE.value)) == (
        True,
        Reason.OK,
    )
