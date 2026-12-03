from __future__ import annotations

import logging
from enum import Enum

from transitions import Machine

log = logging.getLogger(__name__)


class GameState(Enum):
    INITIALIZING = "initializing"
    MAIN_MENU = "main_menu"
    MODE_SELECTION = "mode_selection"
    MATCH_SETUP = "match_setup"
    STATISTICS = "statistics"
    SETTINGS = "settings"
    COUNTDOWN = "countdown"
    PLAYING = "playing"
    PAUSED = "paused"
    RESULTS = "results"
    EXITING = "exiting"


_ALLOWED: dict[GameState, tuple[GameState, ...]] = {
    GameState.INITIALIZING: (GameState.MAIN_MENU, GameState.EXITING),
    GameState.MAIN_MENU: (
        GameState.MODE_SELECTION,
        GameState.STATISTICS,
        GameState.SETTINGS,
        GameState.COUNTDOWN,
        GameState.EXITING,
    ),
    GameState.MODE_SELECTION: (
        GameState.MAIN_MENU,
        GameState.MATCH_SETUP,
        GameState.COUNTDOWN,
        GameState.EXITING,
    ),
    GameState.MATCH_SETUP: (
        GameState.MODE_SELECTION,
        GameState.SETTINGS,
        GameState.COUNTDOWN,
        GameState.EXITING,
    ),
    GameState.STATISTICS: (
        GameState.MAIN_MENU,
        GameState.MODE_SELECTION,
        GameState.EXITING,
    ),
    GameState.SETTINGS: (
        GameState.MAIN_MENU,
        GameState.MATCH_SETUP,
        GameState.PAUSED,
        GameState.EXITING,
    ),
    GameState.COUNTDOWN: (
        GameState.PLAYING,
        GameState.MODE_SELECTION,
        GameState.MATCH_SETUP,
        GameState.MAIN_MENU,
        GameState.EXITING,
    ),
    GameState.PLAYING: (GameState.PAUSED, GameState.RESULTS, GameState.EXITING),
    GameState.PAUSED: (
        GameState.PLAYING,
        GameState.SETTINGS,
        GameState.COUNTDOWN,
        GameState.MAIN_MENU,
        GameState.EXITING,
    ),
    GameState.RESULTS: (
        GameState.COUNTDOWN,
        GameState.MATCH_SETUP,
        GameState.MAIN_MENU,
        GameState.EXITING,
    ),
    GameState.EXITING: (),
}


class StateMachine:
    def __init__(self, initial: GameState = GameState.INITIALIZING) -> None:
        self._machine = Machine(
            model=self, states=GameState, initial=initial, auto_transitions=False
        )
        for src, dests in _ALLOWED.items():
            for dst in dests:
                self._machine.add_transition(
                    trigger=f"to_{dst.value}", source=src, dest=dst
                )

    def can_transition(self, target: GameState) -> bool:
        if target is self.state:
            return True
        return target in _ALLOWED.get(self.state, ())

    def transition(self, target: GameState) -> bool:
        if target is self.state:
            return True
        if not self.can_transition(target):
            log.error("Transición no permitida: %s -> %s", self.state.name, target.name)
            return False
        prev = self.state
        fn = getattr(self, f"to_{target.value}", None)
        success = bool(fn()) if fn else False
        if success:
            log.info("Estado: %s -> %s", prev.name, target.name)
        return success
