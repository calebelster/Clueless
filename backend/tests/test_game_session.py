"""
Game Session Subsystem Check
The test assumes users are authenticated

Run from backend/:
    .venv/bin/pytest tests/test_game_session.py -v
"""

import threading
import uuid

import pytest

from game import db, game_session
from game.game_logic import Character, CharType, Game, GameStatus
from game.game_session import ERROR_CODE


@pytest.fixture(autouse=True)
def setup():
    db.use_store(db.MemoryStore())


def _msg(msg_type, player_id="p1", display_name="HengKuan", **payload):
    return {
        "type": msg_type,
        "playerId": player_id,
        "displayName": display_name,
        "payload": payload,
    }


def _started_game():
    """Create and start a 3-player game; returns the game id"""
    state_message, _ = game_session.dispatch(_msg("CREATE_GAME_REQ"))
    game_id = state_message["payload"]["gameId"]
    game_session.dispatch(_msg("JOIN_GAME_REQ", "p2", "Quinton", gameId=game_id))
    game_session.dispatch(_msg("JOIN_GAME_REQ", "p3", "Caleb", gameId=game_id))
    game_session.dispatch(_msg("SELECT_CHAR_REQ", "p1", "Host", characterId="Miss Scarlet"))
    game_session.dispatch(_msg("SELECT_CHAR_REQ", "p2", "Quinton", characterId="Mrs. White"))
    game_session.dispatch(_msg("SELECT_CHAR_REQ", "p3", "Caleb", characterId="Colonel Mustard"))
    state_message, _ = game_session.dispatch(_msg("START_GAME_REQ", "p1", "Host", gameId=game_id))
    assert state_message["payload"]["status"] == GameStatus.STARTED.value
    return game_id


def _resolve_suggestion_round(game_id):
    """
    Walk the disprove round to completion; each prompted player shows a
    matching card if they hold one, otherwise passes
    """
    for _ in range(10):
        g = Game.from_dict(db.load_game(game_id))
        if not g.suggestion_round:
            break
        dtp = g.turn_order[g.disprove_turn_index]
        sugg = g.current_suggestion
        hand = list(g.players[dtp].hand)
        match = next((c for c in hand if c in (sugg.weapon, sugg.room, sugg.character)), None)
        game_session.dispatch(
            _msg("DISPROVE_REQ", dtp, dtp, card=match.to_dict() if match else None)
        )


def test_full_game(monkeypatch):
    """
    walks theough the entire game
    Check a player can create, join, select character, switch to second game, and the actions are forwarded to the rule engine
    """
    # seen = {}

    # def fake_rules(action, game, player, payload):
    #     seen["action"] = action
    #     seen["payload"] = payload
    #     return True, ""

    # monkeypatch.setattr(game_session, "_rules_engine_stub", fake_rules)

    state_message, _notification = game_session.dispatch(_msg("CREATE_GAME_REQ"))
    game_id = state_message["payload"]["gameId"]
    assert db.load_game(game_id)["host"] == "p1"
    assert db.load_player("p1")["gameId"] == game_id

    state_message, notification = game_session.dispatch(
        _msg("JOIN_GAME_REQ", "p2", "Quinton", gameId=game_id)
    )
    assert state_message["type"] == "GAME_STATE_UPDATE"
    assert notification["type"] == "EVENT_LOG_NOTIFICATION"
    assert set(state_message["payload"]["players"]) == {"p1", "p2"}

    # Join second game and lock the the first game
    state_message, _notification = game_session.dispatch(_msg("CREATE_GAME_REQ", "p3", "Caleb"))
    game_id = state_message["payload"]["gameId"]
    state_message, _notification = game_session.dispatch(
        _msg("JOIN_GAME_REQ", "p2", "Quinton", gameId=game_id)
    )
    assert state_message["type"] == "GAME_STATE_UPDATE"
    assert db.load_player("p2")["gameId"] == game_id

    state_message, _notification = game_session.dispatch(
        _msg("SELECT_CHAR_REQ", "p2", "Quinton", characterId=CharType.MISS_SCARLET.value)
    )

    print(f"{state_message=}")
    assert (
        state_message["payload"]["players"]["p2"]["character"]["name"]
        == CharType.MISS_SCARLET.value
    )
    game_session.dispatch(
        _msg("SELECT_CHAR_REQ", "p3", "Caleb", characterId=CharType.MRS_WHITE.value)
    )
    game_session.dispatch(_msg("JOIN_GAME_REQ", "p4", "Justin", gameId=game_id))
    game_session.dispatch(
        _msg("SELECT_CHAR_REQ", "p4", "Justin", characterId=CharType.COLONEL_MUSTARD.value)
    )

    state_message, notification = game_session.dispatch(
        _msg("START_GAME_REQ", "p2", "Quinton", gameId=game_id)
    )
    assert notification is None
    assert state_message["payload"]["errorCode"] == ERROR_CODE.NOT_HOST

    state_message, _notification = game_session.dispatch(
        _msg("START_GAME_REQ", "p3", "Caleb", gameId=game_id)
    )
    assert state_message["payload"]["status"] == GameStatus.STARTED.value

    saved = db.load_game(game_id)
    game = Game.from_dict(saved)

    assert game.turn_order[0] == "p2"
    assert game.turn_order[game.current_turn_index] == "p2"
    assert game.players["p2"].character is not None
    assert game.players["p2"].character.name == CharType.MISS_SCARLET
    assert (
        game.players["p2"].character.location.name.value
        == Character.starting_location[CharType.MISS_SCARLET].value
    )

    dealt = []
    for player in game.players.values():
        dealt.extend(player.hand)

    assert game.case_file is not None
    assert game.case_file.weapon not in dealt
    assert game.case_file.room not in dealt
    assert game.case_file.character not in dealt
    assert len(dealt) == 18

    state_message, notification = game_session.dispatch(
        _msg("MOVE_REQ", "p2", "Quinton", targetLocationId="hall")
    )
    # assert seen["action"] == "MOVE_REQ"
    # assert seen["payload"] == {"targetLocationId": "hall"}
    assert state_message["type"] == "GAME_STATE_UPDATE"
    assert notification["payload"]["eventType"] == "MOVE_REQ"


def test_reject_not_exist_game():
    """
    Check that joining a games that doesnt exist return appropirate error message
    """
    state_message, notification = game_session.dispatch(
        _msg("JOIN_GAME_REQ", "p2", "Quinton", gameId="g-missing")
    )
    assert notification is None
    assert state_message["type"] == "ACTION_REJECTED"
    assert state_message["payload"]["errorCode"] == ERROR_CODE.GAME_NOT_FOUND
    assert "not found" in state_message["payload"]["reason"]


def test_reject_double_join():
    """
    A second JOIN_GAME_REQ from the same player is rejected as a clean tuple
    """
    state_message, _notification = game_session.dispatch(_msg("CREATE_GAME_REQ"))
    game_id = state_message["payload"]["gameId"]
    game_session.dispatch(_msg("JOIN_GAME_REQ", "p2", "Quinton", gameId=game_id))

    state_message, notification = game_session.dispatch(
        _msg("JOIN_GAME_REQ", "p2", "Quinton", gameId=game_id)
    )
    assert notification is None
    assert state_message["type"] == "ACTION_REJECTED"
    assert state_message["payload"]["errorCode"] == ERROR_CODE.ALREADY_JOINED


def test_reject_non_string_character():
    """
    A non-string characterId is rejected, not raised as an AttributeError
    """
    game_session.dispatch(_msg("CREATE_GAME_REQ"))

    for bad in (42, [], {}, True):
        state_message, notification = game_session.dispatch(
            _msg("SELECT_CHAR_REQ", "p1", "Host", characterId=bad)
        )
        assert notification is None
        assert state_message["type"] == "ACTION_REJECTED"
        assert state_message["payload"]["errorCode"] == ERROR_CODE.CHARACTER_UNKNOWN


def test_reject_non_string_location():
    """
    A non-string targetLocationId is rejected, not raised as an AttributeError
    """
    game_session.dispatch(_msg("CREATE_GAME_REQ"))

    for bad in (42, [], {}, True, 3.5):
        state_message, notification = game_session.dispatch(
            _msg("MOVE_REQ", "p1", "Host", targetLocationId=bad)
        )
        assert notification is None
        assert state_message["type"] == "ACTION_REJECTED"
        assert state_message["payload"]["errorCode"] == "ILLEGAL_ACTION"


def test_reject_player_not_joined():
    """
    Check that player that is not in game cannot start a game and gets the appropirate error message
    """
    state_message, _notification = game_session.dispatch(_msg("CREATE_GAME_REQ"))
    game_id = state_message["payload"]["gameId"]

    state_message, notification = game_session.dispatch(
        _msg("START_GAME_REQ", "p9", "Nobody", gameId=game_id)
    )
    assert notification is None
    assert state_message["type"] == "ACTION_REJECTED"
    assert state_message["payload"]["errorCode"] == "PLAYER_NOT_IN_GAME"


def test_reject_taken_character():
    state_message, _notification = game_session.dispatch(_msg("CREATE_GAME_REQ"))
    game_id = state_message["payload"]["gameId"]
    game_session.dispatch(_msg("JOIN_GAME_REQ", "p2", "Quinton", gameId=game_id))
    game_session.dispatch(_msg("SELECT_CHAR_REQ", characterId="Miss Scarlet"))

    state_message, notification = game_session.dispatch(
        _msg("SELECT_CHAR_REQ", "p2", "Quinton", characterId="Miss Scarlet")
    )
    assert notification is None
    assert state_message["payload"]["errorCode"] == "CHARACTER_TAKEN"

    state_message, notification = game_session.dispatch(
        _msg("SELECT_CHAR_REQ", "p2", "Quinton", characterId="The Butler")
    )
    assert state_message["payload"]["errorCode"] == "CHARACTER_UNKNOWN"


def test_reject_start_without_enough_players():
    state_message, _notification = game_session.dispatch(_msg("CREATE_GAME_REQ"))
    game_id = state_message["payload"]["gameId"]
    game_session.dispatch(_msg("JOIN_GAME_REQ", "p2", "Quinton", gameId=game_id))
    game_session.dispatch(_msg("SELECT_CHAR_REQ", characterId="Miss Scarlet"))
    game_session.dispatch(_msg("SELECT_CHAR_REQ", "p2", "Quinton", characterId="Mrs. White"))

    state_message, notification = game_session.dispatch(_msg("START_GAME_REQ", gameId=game_id))
    assert notification is None
    assert state_message["payload"]["errorCode"] == ERROR_CODE.PLAYER_COUNT
    assert db.load_game(game_id)["status"] == GameStatus.LOBBY.value


def test_create_game_regenerates_on_collision(monkeypatch):
    """
    When the generated game id already exists, create_game makes a new one
    instead of overwriting the game that is already stored
    """
    ids = [uuid.UUID(hex="aaaaaaaa" + "00" * 12), uuid.UUID(hex="bbbbbbbb" + "00" * 12)]
    calls = {"n": 0}

    def fake_uuid4():
        i = calls["n"]
        calls["n"] += 1
        return ids[min(i, len(ids) - 1)]

    monkeypatch.setattr(game_session.uuid, "uuid4", fake_uuid4)

    colliding = "g-aaaaaaaa"
    db.save_game(colliding, {"status": "LOBBY", "marker": "existing"})

    state_message, _ = game_session.create_game("p1", "Host")
    new_id = state_message["payload"]["gameId"]

    assert new_id == "g-bbbbbbbb"
    assert db.load_game(colliding)["marker"] == "existing"


def test_reject_select_char_after_start():
    """
    Character selection is a lobby action; once the game starts it is rejected
    and the player keeps their original character
    """
    game_id = _started_game()

    state_message, notification = game_session.dispatch(
        _msg("SELECT_CHAR_REQ", "p1", "Host", characterId="Mr. Green")
    )
    assert notification is None
    assert state_message["type"] == "ACTION_REJECTED"
    assert state_message["payload"]["errorCode"] == ERROR_CODE.GAME_ALREADY_STARTED

    saved = db.load_game(game_id)
    assert saved["players"]["p1"]["character"]["name"] == CharType.MISS_SCARLET.value


def test_concurrent_joins_all_persist():
    """
    Several players joining at once are all kept. The game lock serializes
    load, mutate and save so no player overwrites another
    """
    state_message, _ = game_session.dispatch(_msg("CREATE_GAME_REQ", "h", "Host"))
    game_id = state_message["payload"]["gameId"]

    n = 5
    barrier = threading.Barrier(n)

    def joiner(pid):
        barrier.wait(timeout=5)
        game_session.join_game(game_id, pid, pid)

    threads = [threading.Thread(target=joiner, args=(f"p{i}",)) for i in range(2, 2 + n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=5)

    saved = db.load_game(game_id)
    assert len(saved["players"]) == n + 1


def test_join_during_start_does_not_rollback(monkeypatch):
    """
    A join landing while the host starts the game is serialized by the lock.
    The joiner completes first, so the start is rejected for the missing
    character instead of rolling a started game back to the lobby
    """
    state_message, _ = game_session.dispatch(_msg("CREATE_GAME_REQ", "h", "Host"))
    game_id = state_message["payload"]["gameId"]
    for pid, ch in [("a", "Mrs. White"), ("b", "Colonel Mustard")]:
        game_session.dispatch(_msg("JOIN_GAME_REQ", pid, pid, gameId=game_id))
        game_session.dispatch(_msg("SELECT_CHAR_REQ", pid, pid, characterId=ch))
    game_session.dispatch(_msg("SELECT_CHAR_REQ", "h", "Host", characterId="Miss Scarlet"))

    # Block the first save (the joiner's) so it holds the game lock mid-write
    save_started = threading.Event()
    resume_save = threading.Event()
    real_save = db.save_game
    blocked = {"done": False}

    def slow_save(gid, state):
        if not blocked["done"]:
            blocked["done"] = True
            save_started.set()
            resume_save.wait(timeout=5)
        return real_save(gid, state)

    monkeypatch.setattr(db, "save_game", slow_save)

    join_thread = threading.Thread(target=game_session.join_game, args=(game_id, "c", "Caleb"))
    join_thread.start()
    assert save_started.wait(timeout=5)

    start_result = {}

    def do_start():
        start_result["r"] = game_session.start_game(game_id, "h")

    start_thread = threading.Thread(target=do_start)
    start_thread.start()

    resume_save.set()
    join_thread.join(timeout=5)
    start_thread.join(timeout=5)

    # The joiner finished first (4 players, "c" has no character), so the
    # start is rejected and the game is never left in a rolled-back state
    start_state, _ = start_result["r"]
    assert start_state["type"] == "ACTION_REJECTED"
    assert start_state["payload"]["errorCode"] == ERROR_CODE.MISSING_CHARACTER

    saved = db.load_game(game_id)
    assert saved["status"] == GameStatus.LOBBY.value
    assert len(saved["players"]) == 4


def test_one_suggestion_per_turn():
    """
    A player may suggest only once per turn. Moving through a secret passage
    in between does not unlock a second suggestion in the same turn
    """
    game_id = _started_game()

    # Turn 1: p1 (Scarlet) moves into the lounge and ends the turn
    game_session.dispatch(_msg("MOVE_REQ", "p1", "Host", targetLocationId="lounge"))
    game_session.dispatch(_msg("END_TURN_REQ", "p1", "Host"))
    game_session.dispatch(_msg("END_TURN_REQ", "p3", "Caleb"))
    game_session.dispatch(_msg("END_TURN_REQ", "p2", "Quinton"))

    # Turn 2: p1 is in the lounge, suggests, and the round resolves
    game_session.dispatch(_msg("SUGGEST_REQ", "p1", "Host", character="Mrs. White", weapon="Rope"))
    _resolve_suggestion_round(game_id)

    # p1 takes a secret passage to the conservatory, which is a legal move
    move_state, _ = game_session.dispatch(
        _msg("MOVE_REQ", "p1", "Host", targetLocationId="conservatory")
    )
    assert move_state["type"] == "GAME_STATE_UPDATE"

    # A second suggestion in the same turn is rejected
    state_message, _ = game_session.dispatch(
        _msg("SUGGEST_REQ", "p1", "Host", character="Professor Plum", weapon="Knife")
    )
    assert state_message["type"] == "ACTION_REJECTED"
    assert state_message["payload"]["errorCode"] == "ILLEGAL_ACTION"
    assert "suggested this turn" in state_message["payload"]["reason"]
