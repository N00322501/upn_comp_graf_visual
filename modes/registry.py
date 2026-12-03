from __future__ import annotations

from dataclasses import dataclass, replace

from gameplay.difficulty import DifficultyProfile, resolve_target_settings

from config.defaults import (
    TRAINING_MODE_LABELS,
    TRAINING_MODE_TAGLINES,
    TRAINING_MODES,
    ModeSettings,
    PrecisionSettings,
    Settings,
    TrackingSettings,
)
from gameplay.raycast import pick_target
from gameplay.session import ModeReport
from modes.base import ModeContext, ModeFrame, ModeRules, TrainingMode

_DIFFICULTY_FACTORS = {
    "FÁCIL": 0.75,
    "NORMAL": 1.0,
    "DIFÍCIL": 1.25,
    "PERSONALIZADA": 1.0,
}


def _clamp(value, low: float, high: float) -> float:
    try:
        raw = float(value)
    except (TypeError, ValueError):
        return low
    return max(low, min(high, raw))


class PrecisionMode(TrainingMode):
    key = "precision"
    label = "PRECISIÓN"
    objective = "Blancos pequeños, estáticos y a distintas distancias."
    play_hint = "A/D MOVERSE · CLIC IZQUIERDO DISPARAR · APUNTA AL CENTRO · ESC PAUSA"

    def __init__(self, config: PrecisionSettings) -> None:
        super().__init__(config)
        self._precision_total = 0.0
        self._precision_samples = 0
        self._distance_total = 0.0
        self._finish_bonus = 0

    def build_rules(self, settings: Settings, profile: DifficultyProfile) -> ModeRules:
        config = self.config
        base = resolve_target_settings(settings.targets, profile)
        radius_min = _clamp(base.radius_min * float(config.radius_scale), 0.15, 3.0)
        radius_max = _clamp(
            base.radius_max * float(config.radius_scale), radius_min, 4.0
        )
        target_settings = replace(
            base,
            max_active=max(1, int(config.max_active)),
            initial_targets=min(max(1, int(config.max_active)), 3),
            spawn_interval=round(max(0.2, float(config.spawn_interval)), 2),
            radius_min=round(radius_min, 2),
            radius_max=round(radius_max, 2),
            min_separation=round(max(1.2, radius_max * 2.8), 2),
            move_speed=0.0,
            lifetime=0.0,
            group_chance=_clamp(config.group_chance, 0.0, 1.0),
            group_size=max(1, int(config.group_size)),
            motion_style="drift",
            motion_variation=0.0,
            direction_period=0.0,
        )
        return ModeRules(
            target_settings=target_settings,
            scoring=settings.scoring,
            duration=settings.match.duration_seconds,
            weapon_enabled=True,
            precision_weight=0.85,
        )

    def initialize(self, context: ModeContext) -> None:
        super().initialize(context)
        self._precision_total = 0.0
        self._precision_samples = 0
        self._distance_total = 0.0
        self._finish_bonus = 0

    def on_hit(self, report, context: ModeContext) -> None:
        if not bool(getattr(report, "hit", False)):
            return
        self._precision_total += _clamp(getattr(report, "precision", 0.0), 0.0, 1.0)
        self._precision_samples += 1
        self._distance_total += max(0.0, float(getattr(report, "distance", 0.0)))

    def finish(self, context: ModeContext) -> None:
        stats = context.session.stats
        accuracy = _clamp(stats.accuracy / 100.0, 0.0, 1.0)
        factor = _DIFFICULTY_FACTORS.get(context.session.difficulty, 1.0)
        bonus = round(int(context.session.scoring.base_points) * accuracy * 2.0 * factor)
        self._finish_bonus = context.session.award_bonus(bonus)

    def render(self, context: ModeContext) -> ModeReport:
        average_precision = (
            self._precision_total / self._precision_samples
            if self._precision_samples
            else 0.0
        )
        average_distance = (
            self._distance_total / self._precision_samples
            if self._precision_samples
            else 0.0
        )
        metrics = (
            ("PRECISIÓN DE IMPACTO", f"{average_precision * 100.0:5.1f}%"),
            ("DISTANCIA MEDIA", f"{average_distance:.1f} m"),
            (
                "BONUS DE CIERRE",
                f"+{self._finish_bonus}" if self._finish_bonus else "—",
            ),
            ("TAMAÑO DE GRUPO", f"{max(1, int(self.config.group_size))}"),
        )
        return self._report(
            context,
            metrics,
            "Los impactos centrados reciben bonificación de precisión.",
        )


class ReflexMode(TrainingMode):
    key = "reflex"
    label = "REFLEJOS"
    objective = "Objetivos aleatorios con tiempo de permanencia limitado."
    play_hint = "A/D MOVERSE · CLIC IZQUIERDO DISPARAR · NO DEJES QUE ESCAPEN · ESC PAUSA"
    track_reaction = True

    def build_rules(self, settings: Settings, profile: DifficultyProfile) -> ModeRules:
        config = self.config
        base = resolve_target_settings(settings.targets, profile)
        radius_min = _clamp(base.radius_min * float(config.radius_scale), 0.15, 3.0)
        radius_max = _clamp(
            base.radius_max * float(config.radius_scale), radius_min, 4.0
        )
        target_settings = replace(
            base,
            max_active=max(1, int(config.max_active)),
            initial_targets=1,
            spawn_interval=round(max(0.2, float(config.spawn_interval)), 2),
            radius_min=round(radius_min, 2),
            radius_max=round(radius_max, 2),
            move_speed=0.0,
            lifetime=round(max(0.25, float(config.lifetime)), 2),
            group_chance=0.0,
            group_size=1,
            motion_style="drift",
            motion_variation=0.0,
            direction_period=0.0,
        )
        return ModeRules(
            target_settings=target_settings,
            scoring=settings.scoring,
            duration=settings.match.duration_seconds,
            weapon_enabled=True,
            precision_weight=0.3,
        )

    def on_escape(self, target, context: ModeContext) -> None:
        context.session.register_escape(int(self.config.penalty))

    def render(self, context: ModeContext) -> ModeReport:
        stats = context.session.stats
        average = stats.average_reaction * 1000.0
        best = stats.best_reaction * 1000.0
        metrics = (
            ("REACCIÓN MEDIA", f"{average:.0f} ms" if average > 0.0 else "—"),
            ("MEJOR REACCIÓN", f"{best:.0f} ms" if best > 0.0 else "—"),
            ("OBJETIVOS ESCAPADOS", f"{stats.escaped}"),
            (
                "PENALIZACIÓN APLICADA",
                f"-{stats.penalty} PTS" if stats.penalty else "0 PTS",
            ),
            ("VIDA DEL OBJETIVO", f"{float(self.config.lifetime):.2f} s"),
        )
        return self._report(
            context, metrics, "Un objetivo que expira rompe el combo y resta puntos."
        )


class SpeedMode(TrainingMode):
    key = "speed"
    label = "VELOCIDAD"
    objective = "Aparición continua, objetivos de tamaños variados y combos."
    play_hint = "A/D MOVERSE · CLIC IZQUIERDO DISPARAR · ENCADENA ACIERTOS · ESC PAUSA"

    def build_rules(self, settings: Settings, profile: DifficultyProfile) -> ModeRules:
        config = self.config
        base = resolve_target_settings(settings.targets, profile)
        max_active = max(1, int(config.max_active))
        radius_min = _clamp(config.radius_min, 0.15, 2.0)
        radius_max = max(radius_min, _clamp(config.radius_max, radius_min, 3.0))
        target_settings = replace(
            base,
            max_active=max_active,
            initial_targets=min(max(0, int(config.initial_targets)), max_active),
            spawn_interval=round(max(0.15, float(config.spawn_interval)), 2),
            radius_min=round(radius_min, 2),
            radius_max=round(radius_max, 2),
            min_separation=1.8,
            move_speed=min(float(base.move_speed), 0.45),
            lifetime=0.0,
            group_chance=0.0,
            group_size=1,
            motion_style="drift",
            motion_variation=0.0,
            direction_period=0.0,
        )
        scoring = replace(
            settings.scoring,
            combo_step=_clamp(config.combo_step, 0.0, 1.0),
            combo_max=_clamp(config.combo_max, 1.0, 10.0),
            combo_reset_on_miss=True,
        )
        return ModeRules(
            target_settings=target_settings,
            scoring=scoring,
            duration=max(15, int(config.duration)),
            weapon_enabled=True,
            precision_weight=0.15,
        )

    def render(self, context: ModeContext) -> ModeReport:
        stats = context.session.stats
        metrics = (
            ("COMBO MÁXIMO", f"{stats.max_combo}"),
            ("MULTIPLICADOR ACTUAL", f"×{context.session.combo_multiplier:.2f}"),
            ("OBJETIVOS DESTRUIDOS", f"{stats.destroyed}"),
            ("APARICIONES", f"{context.targets.total_spawned}"),
            ("PRECISIÓN", f"{stats.accuracy:5.1f}%"),
        )
        return self._report(
            context,
            metrics,
            "Cada fallo reinicia el combo; el multiplicador premia las rachas.",
        )


class TrackingMode(TrainingMode):
    key = "tracking"
    label = "SEGUIMIENTO"
    objective = "Mantén la retícula sobre objetivos en movimiento."
    play_hint = "A/D MOVERSE · MANTÉN LA RETÍCULA SOBRE EL OBJETIVO · ESC PAUSA"

    def __init__(self, config: TrackingSettings) -> None:
        super().__init__(config)
        self._switches = 0
        self._last_target_id = 0
        self._locked = False
        self._off_target_time = 0.0

    def build_rules(self, settings: Settings, profile: DifficultyProfile) -> ModeRules:
        config = self.config
        base = resolve_target_settings(settings.targets, profile)
        radius_min = _clamp(base.radius_min * float(config.radius_scale), 0.15, 3.0)
        radius_max = _clamp(
            base.radius_max * float(config.radius_scale), radius_min, 4.0
        )
        min_distance = max(float(base.min_distance), 7.0)
        max_distance = max(float(base.max_distance), min_distance + 8.0)
        speed_min = max(0.05, float(config.move_speed_min))
        speed_max = max(speed_min, float(config.move_speed_max))
        variation = _clamp(1.0 - speed_min / speed_max, 0.0, 0.9)
        target_settings = replace(
            base,
            max_active=1,
            initial_targets=1,
            spawn_interval=0.5,
            min_distance=round(min_distance, 1),
            max_distance=round(max_distance, 1),
            radius_min=round(radius_min, 2),
            radius_max=round(radius_max, 2),
            move_speed=round(speed_max, 2),
            lifetime=round(max(2.0, float(config.lifetime)), 2),
            group_chance=0.0,
            group_size=1,
            motion_style="mixed",
            motion_variation=round(variation, 2),
            direction_period=round(max(0.4, float(config.direction_period)), 2),
        )
        return ModeRules(
            target_settings=target_settings,
            scoring=settings.scoring,
            duration=settings.match.duration_seconds,
            weapon_enabled=False,
            precision_weight=0.0,
        )

    def initialize(self, context: ModeContext) -> None:
        super().initialize(context)
        self._switches = 0
        self._last_target_id = 0
        self._locked = False
        self._off_target_time = 0.0

    def on_update(self, dt: float, context: ModeContext, frame: ModeFrame) -> None:
        hit = pick_target(
            frame.origin,
            frame.forward,
            context.targets.targets,
            context.settings.shooting.max_range,
        )
        if hit is None:
            self._last_target_id = 0
            self._locked = False
            context.locked_target = None
            if (
                context.session.max_errors is not None
                and context.targets.active_count > 0
                and not context.freeze_targets
            ):
                self._off_target_time += max(0.0, float(dt))
                if self._off_target_time >= 1.5:
                    self._off_target_time = 0.0
                    context.session.register_error()
                    context.events.append("escape")
            return
        self._off_target_time = 0.0
        context.locked_target = hit.target
        target_id = int(getattr(hit.target, "id", 0) or 0)
        if target_id != self._last_target_id:
            self._switches += 1
            self._last_target_id = target_id
        self._locked = True
        context.session.register_tracking(dt, int(self.config.points_per_second))

    def render(self, context: ModeContext) -> ModeReport:
        stats = context.session.stats
        elapsed = max(1e-06, float(context.session.elapsed))
        coverage = min(100.0, stats.tracking_time / elapsed * 100.0)
        metrics = (
            ("TIEMPO SOBRE OBJETIVO", f"{stats.tracking_time:5.1f} s"),
            ("COBERTURA", f"{coverage:5.1f}%"),
            ("CAMBIOS DE OBJETIVO", f"{self._switches}"),
            ("PUNTOS POR SEGUNDO", f"{int(self.config.points_per_second)}"),
            ("ESTADO", "SIGUIENDO" if self._locked else "BUSCANDO"),
        )
        return self._report(
            context,
            metrics,
            "Sin disparos: la retícula debe permanecer dentro del objetivo.",
        )


MODE_CLASSES: dict[str, type[TrainingMode]] = {
    PrecisionMode.key: PrecisionMode,
    ReflexMode.key: ReflexMode,
    SpeedMode.key: SpeedMode,
    TrackingMode.key: TrackingMode,
}


@dataclass(frozen=True)
class ModeInfo:
    key: str
    label: str
    objective: str
    tagline: str


def normalize_mode(key: str) -> str:
    normalized = str(key).strip().lower()
    return normalized if normalized in MODE_CLASSES else PrecisionMode.key


def create_mode(key: str, mode_settings: ModeSettings) -> TrainingMode:
    selected = normalize_mode(key)
    config = getattr(mode_settings, selected)
    return MODE_CLASSES[selected](config)


def mode_label(key: str) -> str:
    return TRAINING_MODE_LABELS.get(normalize_mode(key), normalize_mode(key).upper())


def mode_entries() -> tuple[ModeInfo, ...]:
    entries: list[ModeInfo] = []
    for key in TRAINING_MODES:
        mode_class = MODE_CLASSES[key]
        entries.append(
            ModeInfo(
                key=key,
                label=TRAINING_MODE_LABELS.get(key, key.upper()),
                objective=mode_class.objective,
                tagline=TRAINING_MODE_TAGLINES.get(key, ""),
            )
        )
    return tuple(entries)
