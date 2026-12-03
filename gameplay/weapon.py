from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import numpy as np

from config.defaults import ShootingSettings
from gameplay.effects import Effects
from gameplay.raycast import normalize_direction, pick_target

HIT_COLOR = (0.3, 1.0, 0.82)
KILL_COLOR = (1.0, 0.42, 0.92)
MISS_COLOR = (1.0, 0.36, 0.44)


@dataclass
class ShotFeedback:
    kick: float = 0.0
    hit: float = 0.0
    kill: float = 0.0
    miss: float = 0.0
    result: str = "none"
    shots: int = 0
    hits: int = 0
    kills: int = 0

    @property
    def accuracy(self) -> float:
        return self.hits / self.shots * 100.0 if self.shots else 0.0

    def reset(self) -> None:
        self.kick = 0.0
        self.hit = 0.0
        self.kill = 0.0
        self.miss = 0.0
        self.result = "none"
        self.shots = 0
        self.hits = 0
        self.kills = 0

    def update(self, dt: float) -> None:
        dt = max(0.0, float(dt))
        self.kick = max(0.0, self.kick - dt * 5.8)
        self.hit = max(0.0, self.hit - dt * 4.2)
        self.kill = max(0.0, self.kill - dt * 2.4)
        self.miss = max(0.0, self.miss - dt * 5.0)

    def notify_shot(self) -> None:
        self.shots += 1
        self.kick = 1.0

    def notify_hit(self, destroyed: bool) -> None:
        self.hits += 1
        self.hit = 1.0
        if destroyed:
            self.kills += 1
            self.kill = 1.0
            self.result = "kill"
        else:
            self.result = "hit"

    def notify_miss(self) -> None:
        self.miss = 1.0
        self.result = "miss"


@dataclass(frozen=True)
class ShotReport:
    fired: bool
    hit: bool
    destroyed: bool
    distance: float
    target_radius: float = 0.0
    target_id: int = 0
    precision: float = 0.0


class Weapon:
    def __init__(self, settings: ShootingSettings) -> None:
        self.settings = settings
        self.feedback = ShotFeedback()
        self._cooldown = 0.0

    def reset(self) -> None:
        self._cooldown = 0.0
        self.feedback.reset()

    def update(self, dt: float) -> None:
        self._cooldown = max(0.0, self._cooldown - max(0.0, float(dt)))
        self.feedback.update(dt)

    @property
    def ready(self) -> bool:
        return self._cooldown <= 0.0

    def try_fire(
        self,
        origin: Sequence[float],
        direction: Sequence[float],
        targets: Iterable[object],
        effects: Effects,
        cooldown_scale: float = 1.0,
    ) -> ShotReport | None:
        if not self.ready:
            return None
        aim = normalize_direction(direction)
        if aim is None:
            return None
        scale = max(0.25, float(cooldown_scale))
        self._cooldown = max(0.01, float(self.settings.fire_cooldown) * scale)
        self.feedback.notify_shot()
        eye = np.asarray(origin, dtype=np.float64).reshape(3)
        max_range = max(1.0, float(self.settings.max_range))
        hit = pick_target(eye, aim, targets, max_range)
        start = eye + aim * 0.25
        if hit is None:
            end = eye + aim * max_range
            effects.tracer(
                start,
                end,
                MISS_COLOR,
                self.settings.tracer_life,
                self.settings.tracer_width,
            )
            effects.miss(end, MISS_COLOR)
            self.feedback.notify_miss()
            return ShotReport(
                fired=True, hit=False, destroyed=False, distance=max_range
            )
        destroyed = bool(hit.target.destroy())
        target_radius = float(getattr(hit.target, "radius", 0.0) or 0.0)
        target_id = int(getattr(hit.target, "id", 0) or 0)
        center = np.asarray(
            getattr(hit.target, "position", hit.point), dtype=np.float64
        ).reshape(3)
        to_center = center - eye
        along = max(0.0, float(np.dot(to_center, aim)))
        closest = eye + aim * along
        miss_distance = float(np.linalg.norm(center - closest))
        precision = max(0.0, min(1.0, 1.0 - miss_distance / max(1e-06, target_radius)))
        color = KILL_COLOR if destroyed else HIT_COLOR
        effects.tracer(
            start,
            hit.point,
            color,
            self.settings.tracer_life,
            self.settings.tracer_width,
        )
        if destroyed:
            target_color = getattr(hit.target, "color", HIT_COLOR)
            effects.impact(hit.point, hit.normal, target_color)
            effects.destruction(hit.target.position, target_color, target_radius)
            self.feedback.notify_hit(destroyed=True)
        else:
            effects.impact(hit.point, hit.normal, HIT_COLOR)
            self.feedback.notify_hit(destroyed=False)
        return ShotReport(
            fired=True,
            hit=True,
            destroyed=destroyed,
            distance=hit.distance,
            target_radius=target_radius,
            target_id=target_id,
            precision=precision,
        )
