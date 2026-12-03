from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from gameplay.difficulty import DifficultyProfile

from config.defaults import ScoringSettings, Settings, TargetSettings
from entities.target_manager import TargetManager
from gameplay.effects import Effects
from gameplay.session import MatchSession, ModeReport, ScoreEvent
from gameplay.weapon import ShotReport


@dataclass(frozen=True)
class ModeRules:
    target_settings: TargetSettings
    scoring: ScoringSettings
    duration: float
    weapon_enabled: bool = True
    precision_weight: float = 0.0


@dataclass(frozen=True)
class ModeFrame:
    origin: Sequence[float]
    forward: Sequence[float]
    right: Sequence[float]
    up: Sequence[float]
    fov: float
    aspect: float


@dataclass
class ModeContext:
    settings: Settings
    targets: TargetManager
    session: MatchSession
    effects: Effects
    rules: ModeRules
    transient: dict[str, float] = field(default_factory=dict)
    events: list[str] = field(default_factory=list)
    freeze_targets: bool = False
    locked_target: object | None = None


class TrainingMode:
    key = "base"
    label = "ENTRENAMIENTO"
    objective = ""
    play_hint = "A/D MOVERSE · CLIC IZQUIERDO DISPARAR · ESC PAUSA"
    track_reaction = False

    def __init__(self, config: object) -> None:
        self.config = config
        self._spawned: dict[int, float] = {}

    def build_rules(self, settings: Settings, profile: DifficultyProfile) -> ModeRules:
        raise NotImplementedError

    def initialize(self, context: ModeContext) -> None:
        self._spawned.clear()

    def update(self, dt: float, context: ModeContext, frame: ModeFrame) -> None:
        context.targets.update(
            dt,
            frame.origin,
            frame.forward,
            frame.right,
            frame.up,
            frame.fov,
            frame.aspect,
            freeze_targets=context.freeze_targets,
        )
        for target in context.targets.take_spawn_events():
            self._spawned[int(target.id)] = float(context.session.elapsed)
            context.effects.spawn(target.position, target.color, target.radius)
            context.events.append("spawn")
        for target in context.targets.take_escape_events():
            self._spawned.pop(int(target.id), None)
            context.events.append("escape")
            self.on_escape(target, context)
        self.on_update(dt, context, frame)
        context.effects.update(dt)

    def on_update(self, dt: float, context: ModeContext, frame: ModeFrame) -> None:
        pass

    def on_escape(self, target, context: ModeContext) -> None:
        pass

    def handle_shot(
        self, report: ShotReport, context: ModeContext
    ) -> ScoreEvent | None:
        target_id = int(getattr(report, "target_id", 0) or 0)
        spawned_at = self._spawned.pop(target_id, None)
        if (
            self.track_reaction
            and spawned_at is not None
            and bool(getattr(report, "hit", False))
        ):
            context.session.register_reaction(
                max(0.0, float(context.session.elapsed) - spawned_at)
            )
        event = context.session.register_shot(report, context.rules.precision_weight)
        if bool(getattr(report, "destroyed", False)):
            context.targets.register_destruction()
        self.on_hit(report, context)
        return event

    def on_hit(self, report: ShotReport, context: ModeContext) -> None:
        pass

    def finish(self, context: ModeContext) -> None:
        pass

    def render(self, context: ModeContext) -> ModeReport:
        return self._report(context, ())

    def results(self, context: ModeContext) -> ModeReport:
        return self.render(context)

    def _report(
        self, context: ModeContext, metrics: Sequence[tuple[str, str]], note: str = ""
    ) -> ModeReport:
        return ModeReport(
            key=self.key,
            label=self.label,
            objective=self.objective,
            metrics=tuple(metrics),
            note=note,
            weapon_enabled=context.rules.weapon_enabled,
        )
