from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from config.defaults import ScoringSettings

if TYPE_CHECKING:
    from gameplay.weapon import ShotReport
STATUS_IDLE = "idle"
STATUS_RUNNING = "running"
STATUS_FINISHED = "finished"
_TIME_EPSILON = 1e-09


@dataclass
class MatchStats:
    shots: int = 0
    hits: int = 0
    misses: int = 0
    destroyed: int = 0
    points: int = 0
    combo: int = 0
    max_combo: int = 0
    escaped: int = 0
    reaction_total: float = 0.0
    reaction_samples: int = 0
    best_reaction: float = 0.0
    tracking_time: float = 0.0
    tracking_points: int = 0
    bonus: int = 0
    penalty: int = 0

    @property
    def accuracy(self) -> float:
        return self.hits / self.shots * 100.0 if self.shots else 0.0

    @property
    def errors(self) -> int:
        return self.misses + self.escaped

    @property
    def average_reaction(self) -> float:
        if self.reaction_samples <= 0:
            return 0.0
        return self.reaction_total / self.reaction_samples

    def reset(self) -> None:
        self.shots = 0
        self.hits = 0
        self.misses = 0
        self.destroyed = 0
        self.points = 0
        self.combo = 0
        self.max_combo = 0
        self.escaped = 0
        self.reaction_total = 0.0
        self.reaction_samples = 0
        self.best_reaction = 0.0
        self.tracking_time = 0.0
        self.tracking_points = 0
        self.bonus = 0
        self.penalty = 0

    def snapshot(self) -> MatchStats:
        return replace(self)


@dataclass(frozen=True)
class ScoreEvent:
    points: int = 0
    multiplier: float = 1.0
    combo: int = 0
    small_bonus: int = 0
    far_bonus: int = 0
    precision_bonus: int = 0
    hit: bool = False


@dataclass(frozen=True)
class ModeReport:
    key: str
    label: str
    objective: str
    metrics: tuple[tuple[str, str], ...] = ()
    note: str = ""
    weapon_enabled: bool = True


@dataclass(frozen=True)
class MatchSummary:
    duration: float
    difficulty: str
    stats: MatchStats = field(default_factory=MatchStats)
    mode: ModeReport | None = None
    difficulty_key: str = "normal"
    elapsed: float = 0.0
    failed: bool = False
    max_errors: int | None = None
    objective_label: str = ""
    objective_completions: int = 0
    objective_bonus: int = 0


class MatchSession:
    def __init__(
        self,
        scoring: ScoringSettings,
        duration: float = 60.0,
        difficulty: str = "NORMAL",
        difficulty_key: str = "normal",
        max_errors: int | None = None,
    ) -> None:
        self.scoring = scoring
        self.duration = max(1.0, float(duration))
        self.difficulty = str(difficulty)
        self.difficulty_key = str(difficulty_key or "normal").strip().lower()
        self.max_errors: int | None = (
            None if max_errors is None or int(max_errors) < 0 else int(max_errors)
        )
        self.stats = MatchStats()
        self.remaining = self.duration
        self.status = STATUS_IDLE
        self.failed = False
        self.score_scale = 1.0
        self.last_event: ScoreEvent | None = None
        self._tracking_credit = 0.0

    @property
    def running(self) -> bool:
        return self.status == STATUS_RUNNING

    @property
    def finished(self) -> bool:
        return self.status == STATUS_FINISHED

    @property
    def elapsed(self) -> float:
        return max(0.0, self.duration - self.remaining)

    @property
    def combo_multiplier(self) -> float:
        if self.stats.combo <= 0:
            return 1.0
        step = max(0.0, float(self.scoring.combo_step))
        return min(float(self.scoring.combo_max), 1.0 + step * (self.stats.combo - 1))

    @property
    def error_limit_exceeded(self) -> bool:
        return self.max_errors is not None and self.stats.errors > self.max_errors

    def start(self) -> None:
        self.stats.reset()
        self.remaining = self.duration
        self.status = STATUS_RUNNING
        self.failed = False
        self.score_scale = 1.0
        self.last_event = None
        self._tracking_credit = 0.0

    def update(
        self, dt: float, finalize: bool = True, freeze_time: bool = False
    ) -> bool:
        if not self.running:
            return self.finished
        if self.error_limit_exceeded:
            if finalize:
                self.fail()
            return True
        if not freeze_time:
            self.remaining = max(0.0, self.remaining - max(0.0, float(dt)))
        if self.remaining <= _TIME_EPSILON:
            self.remaining = 0.0
            if finalize:
                self.finish()
            return True
        return False

    def finish(self) -> bool:
        if self.finished:
            return False
        self.remaining = 0.0
        self.failed = False
        self.status = STATUS_FINISHED
        return True

    def fail(self) -> bool:
        if self.finished:
            return False
        self.failed = True
        self.status = STATUS_FINISHED
        return True

    def register_shot(
        self, report: ShotReport, precision_weight: float = 0.0
    ) -> ScoreEvent | None:
        if not self.running or not bool(getattr(report, "fired", True)):
            return None
        scoring = self.scoring
        stats = self.stats
        stats.shots += 1
        if not bool(getattr(report, "hit", False)):
            stats.misses += 1
            if scoring.combo_reset_on_miss:
                stats.combo = 0
            event = ScoreEvent(points=0, multiplier=1.0, combo=stats.combo, hit=False)
            self.last_event = event
            return event
        stats.hits += 1
        if bool(getattr(report, "destroyed", False)):
            stats.destroyed += 1
        radius = float(getattr(report, "target_radius", 0.0) or 0.0)
        distance = float(getattr(report, "distance", 0.0) or 0.0)
        precision = _clamp01(getattr(report, "precision", 0.0))
        small_bonus = (
            int(scoring.small_bonus)
            if 0.0 < radius <= float(scoring.small_radius)
            else 0
        )
        far_bonus = (
            int(scoring.far_bonus) if distance >= float(scoring.far_distance) else 0
        )
        precision_bonus = round(
            int(scoring.base_points) * max(0.0, float(precision_weight)) * precision
        )
        stats.combo += 1
        stats.max_combo = max(stats.max_combo, stats.combo)
        multiplier = self.combo_multiplier * max(1.0, float(self.score_scale))
        points = round(
            (int(scoring.base_points) + small_bonus + far_bonus + precision_bonus)
            * multiplier
        )
        stats.points += points
        event = ScoreEvent(
            points=points,
            multiplier=multiplier,
            combo=stats.combo,
            small_bonus=small_bonus,
            far_bonus=far_bonus,
            precision_bonus=precision_bonus,
            hit=True,
        )
        self.last_event = event
        return event

    def register_escape(self, penalty: int) -> int:
        if not self.running:
            return 0
        self.stats.escaped += 1
        self.stats.combo = 0
        amount = max(0, int(penalty))
        applied = min(amount, int(self.stats.points))
        self.stats.points -= applied
        self.stats.penalty += applied
        return applied

    def register_reaction(self, seconds: float) -> None:
        if not self.running:
            return
        value = max(0.0, float(seconds))
        self.stats.reaction_total += value
        self.stats.reaction_samples += 1
        if self.stats.best_reaction <= 0.0 or value < self.stats.best_reaction:
            self.stats.best_reaction = value

    def register_tracking(self, dt: float, points_per_second: int) -> int:
        if not self.running:
            return 0
        step = max(0.0, float(dt))
        self.stats.tracking_time += step
        self._tracking_credit += (
            step * max(0, int(points_per_second)) * max(1.0, float(self.score_scale))
        )
        points = int(self._tracking_credit)
        if points <= 0:
            return 0
        self._tracking_credit -= points
        self.stats.points += points
        self.stats.tracking_points += points
        self.stats.bonus += points
        return points

    def register_error(self) -> int:
        if not self.running:
            return 0
        self.stats.misses += 1
        self.stats.combo = 0
        return self.stats.errors

    def forgive_error(self) -> bool:
        if self.stats.misses > 0:
            self.stats.misses -= 1
            return True
        if self.stats.escaped > 0:
            self.stats.escaped -= 1
            return True
        return False

    def award_bonus(self, points: int) -> int:
        if self.status == STATUS_IDLE:
            return 0
        amount = max(0, int(points))
        self.stats.points += amount
        self.stats.bonus += amount
        return amount

    def summary(
        self,
        mode: ModeReport | None = None,
        objective_label: str = "",
        objective_completions: int = 0,
        objective_bonus: int = 0,
    ) -> MatchSummary:
        return MatchSummary(
            duration=self.duration,
            difficulty=self.difficulty,
            stats=self.stats.snapshot(),
            mode=mode,
            difficulty_key=self.difficulty_key,
            elapsed=self.elapsed,
            failed=self.failed,
            max_errors=self.max_errors,
            objective_label=objective_label,
            objective_completions=objective_completions,
            objective_bonus=objective_bonus,
        )


def _clamp01(value) -> float:
    try:
        raw = float(value)
    except (TypeError, ValueError):
        return 0.0
    return max(0.0, min(1.0, raw))
