from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field, replace
from pathlib import Path

APP_TITLE = "Galería de Tiro 3D"
APP_VERSION = "0.7.0"
WINDOW_CAPTION = f"{APP_TITLE} — Fase 7 · Audio, estadísticas y persistencia"
if getattr(sys, "frozen", False):
    BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    EXE_DIR = Path(sys.executable).resolve().parent
    DATA_DIR = Path(os.environ.get("GALLERY_DATA_DIR", EXE_DIR / "data"))
else:
    BASE_DIR = Path(__file__).resolve().parent.parent
    DATA_DIR = Path(os.environ.get("GALLERY_DATA_DIR", BASE_DIR / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
SHADERS_DIR = BASE_DIR / "assets" / "shaders"
SOUNDS_DIR = BASE_DIR / "assets" / "sounds"
MODELS_DIR = BASE_DIR / "assets" / "models"
UI_DIR = BASE_DIR / "assets" / "ui"
SETTINGS_PATH = DATA_DIR / "settings.json"
GALLERY_DB_PATH = DATA_DIR / "gallery.db"
RECORDS_PATH = DATA_DIR / "records.json"
TARGET_FPS = 144
MIN_WINDOW_SIZE = (960, 540)
DEFAULT_WINDOW_SIZE = (1920, 1080)
ROOM_WIDTH = 24.0
ROOM_HEIGHT = 8.0
ROOM_DEPTH = 28.0
ROOM_CENTER_Z = -6.0
SPAWN_MARGIN = 1.2
RESOLUTION_PRESETS: tuple[tuple[int, int], ...] = (
    (1280, 720),
    (1366, 768),
    (1600, 900),
    (1920, 1080),
    (2560, 1440),
    (3840, 2160),
)
CROSSHAIR_PRESETS: tuple[tuple[str, str], ...] = (
    ("#22E6FF", "Cian"),
    ("#FF3BD4", "Magenta"),
    ("#8B5CFF", "Violeta"),
    ("#EAF9FF", "Blanco"),
)
PLAYER_EYE = (0.0, 1.7, 7.0)
PLAYER_FORWARD = (0.0, 0.0, -1.0)
PLAYER_STRAFE_LIMIT = 4.5
PLAYER_STRAFE_SPEED = 5.2
PLAYER_STRAFE_ACCEL = 42.0
PLAYER_STRAFE_DECEL = 38.0
FRONTAL_HALF_WIDTH = 7.0
FRONTAL_MIN_DEPTH = 4.0
FRONTAL_MAX_YAW_DEG = 28.0
FRONTAL_MAX_PITCH_DEG = 22.0
MOUSE_DEG_PER_PIXEL = 0.022
PITCH_LIMIT_DEG = 89.0
FOV_MIN = 70.0
FOV_MAX = 110.0
SENSITIVITY_MIN = 0.1
SENSITIVITY_MAX = 5.0
DURATION_PRESETS = ("30", "60", "90")
DURATION_MODES = (*DURATION_PRESETS, "custom")
DIFFICULTY_PRESETS = ("easy", "normal", "hard", "custom")
DIFFICULTY_LABELS = {
    "easy": "FÁCIL",
    "normal": "NORMAL",
    "hard": "DIFÍCIL",
    "custom": "PERSONALIZADA",
}
TRAINING_MODES = ("precision", "reflex", "speed", "tracking")
TRAINING_MODE_LABELS = {
    "precision": "PRECISIÓN",
    "reflex": "REFLEJOS",
    "speed": "VELOCIDAD",
    "tracking": "SEGUIMIENTO",
}
TRAINING_MODE_TAGLINES = {
    "precision": "Blancos pequeños, estáticos y a distintas distancias.",
    "reflex": "Objetivos aleatorios con tiempo de permanencia limitado.",
    "speed": "Aparición continua, combos y multiplicadores.",
    "tracking": "Mantén la retícula sobre objetivos en movimiento.",
}
TARGET_MOTION_STYLES = ("drift", "orbit", "zigzag", "mixed")
OPTIONAL_OBJECTIVES = (
    "none",
    "chain_cluster",
    "frenzy_double",
    "time_freeze",
    "shockwave_ammo",
)
OPTIONAL_OBJECTIVE_LABELS = {
    "none": "NINGUNO",
    "chain_cluster": "COMBO EXPLOSIVO",
    "frenzy_double": "FRENESÍ GIGANTE",
    "time_freeze": "CRONO-PRECISIÓN",
    "shockwave_ammo": "ONDA EXPANSIVA",
}


@dataclass
class WindowSettings:
    width: int = DEFAULT_WINDOW_SIZE[0]
    height: int = DEFAULT_WINDOW_SIZE[1]
    fullscreen: bool = False
    vsync: bool = True
    resizable: bool = True


@dataclass
class CameraSettings:
    mouse_sensitivity: float = 1.0
    fov: float = 90.0
    invert_y: bool = False


@dataclass
class CrosshairSettings:
    color: str = "#22E6FF"
    gap: int = 8
    length: int = 12
    thickness: int = 2
    dot: int = 2


@dataclass
class UISettings:
    show_fps: bool = True


@dataclass
class AudioSettings:
    master_volume: float = 0.8
    effects_volume: float = 0.9
    music_volume: float = 0.35
    music_enabled: bool = True


@dataclass
class TargetSettings:
    max_active: int = 7
    initial_targets: int = 3
    spawn_interval: float = 1.0
    min_distance: float = 6.5
    max_distance: float = 21.0
    min_separation: float = 2.8
    radius_min: float = 0.64
    radius_max: float = 1.14
    spawn_duration: float = 0.45
    destruction_duration: float = 0.6
    move_speed: float = 0.35
    lifetime: float = 0.0
    group_chance: float = 0.0
    group_size: int = 1
    motion_style: str = "drift"
    motion_variation: float = 0.0
    direction_period: float = 0.0


@dataclass
class ShootingSettings:
    max_range: float = 80.0
    fire_cooldown: float = 0.13
    tracer_life: float = 0.08
    tracer_width: float = 0.018


@dataclass
class MatchSettings:
    duration_mode: str = "60"
    custom_duration: int = 60
    max_errors: int = 5
    optional_objective: str = "chain_cluster"
    countdown: float = 3.0

    @property
    def duration_seconds(self) -> int:
        if self.duration_mode in DURATION_PRESETS:
            return int(self.duration_mode)
        return int(self.custom_duration)


@dataclass
class ScoringSettings:
    base_points: int = 100
    small_bonus: int = 50
    far_bonus: int = 50
    small_radius: float = 0.75
    far_distance: float = 14.0
    combo_step: float = 0.25
    combo_max: float = 4.0
    combo_reset_on_miss: bool = True


@dataclass
class DifficultySettings:
    preset: str = "normal"
    radius_scale: float = 1.0
    move_speed: float = 0.35
    spawn_interval_scale: float = 1.0
    max_active_delta: int = 0
    distance_scale: float = 1.0


@dataclass
class PrecisionSettings:
    group_chance: float = 0.35
    group_size: int = 3
    radius_scale: float = 0.76
    max_active: int = 5
    spawn_interval: float = 1.15


@dataclass
class ReflexSettings:
    lifetime: float = 2.4
    penalty: int = 75
    spawn_interval: float = 0.85
    max_active: int = 2
    radius_scale: float = 0.95


@dataclass
class SpeedSettings:
    duration: int = 60
    spawn_interval: float = 0.55
    max_active: int = 5
    initial_targets: int = 4
    radius_min: float = 0.52
    radius_max: float = 1.12
    combo_step: float = 0.35
    combo_max: float = 5.0


@dataclass
class TrackingSettings:
    lifetime: float = 12.0
    move_speed_min: float = 0.55
    move_speed_max: float = 1.15
    direction_period: float = 2.0
    points_per_second: int = 45
    radius_scale: float = 1.15


@dataclass
class ModeSettings:
    selected: str = "precision"
    precision: PrecisionSettings = field(default_factory=PrecisionSettings)
    reflex: ReflexSettings = field(default_factory=ReflexSettings)
    speed: SpeedSettings = field(default_factory=SpeedSettings)
    tracking: TrackingSettings = field(default_factory=TrackingSettings)


@dataclass
class Settings:
    version: int = 7
    window: WindowSettings = field(default_factory=WindowSettings)
    camera: CameraSettings = field(default_factory=CameraSettings)
    crosshair: CrosshairSettings = field(default_factory=CrosshairSettings)
    ui: UISettings = field(default_factory=UISettings)
    audio: AudioSettings = field(default_factory=AudioSettings)
    targets: TargetSettings = field(default_factory=TargetSettings)
    shooting: ShootingSettings = field(default_factory=ShootingSettings)
    match: MatchSettings = field(default_factory=MatchSettings)
    scoring: ScoringSettings = field(default_factory=ScoringSettings)
    difficulty: DifficultySettings = field(default_factory=DifficultySettings)
    modes: ModeSettings = field(default_factory=ModeSettings)


EASY = "easy"
NORMAL = "normal"
HARD = "hard"
CUSTOM = "custom"


@dataclass(frozen=True)
class DifficultyProfile:
    key: str
    label: str
    radius_scale: float
    move_speed: float
    spawn_interval_scale: float
    max_active_delta: int
    distance_scale: float


PROFILES: dict[str, DifficultyProfile] = {
    EASY: DifficultyProfile(EASY, "FÁCIL", 1.3, 0.0, 1.4, -2, 0.85),
    NORMAL: DifficultyProfile(NORMAL, "NORMAL", 1.0, 0.35, 1.0, 0, 1.0),
    HARD: DifficultyProfile(HARD, "DIFÍCIL", 0.84, 0.85, 0.68, 2, 1.12),
    CUSTOM: DifficultyProfile(CUSTOM, "PERSONALIZADA", 1.0, 0.35, 1.0, 0, 1.0),
}


def profile_for(settings: DifficultySettings) -> DifficultyProfile:
    if settings.preset == CUSTOM:
        return DifficultyProfile(
            CUSTOM,
            PROFILES[CUSTOM].label,
            float(settings.radius_scale),
            float(settings.move_speed),
            float(settings.spawn_interval_scale),
            int(settings.max_active_delta),
            float(settings.distance_scale),
        )
    return PROFILES.get(settings.preset, PROFILES[NORMAL])


def difficulty_label(settings: DifficultySettings) -> str:
    return profile_for(settings).label


def resolve_target_settings(
    base: TargetSettings, profile: DifficultyProfile
) -> TargetSettings:

    def _c(val: float, lo: float, hi: float) -> float:
        return max(lo, min(hi, float(val)))

    radius_scale = _c(profile.radius_scale, 0.4, 2.0)
    radius_min = _c(base.radius_min * radius_scale, 0.15, 3.0)
    radius_max = _c(base.radius_max * radius_scale, radius_min, 4.0)
    max_active = int(_c(base.max_active + profile.max_active_delta, 1, 24))
    initial_targets = int(_c(base.initial_targets, 0, max_active))
    spawn_interval = _c(base.spawn_interval * profile.spawn_interval_scale, 0.2, 10.0)
    distance_scale = _c(profile.distance_scale, 0.5, 1.6)
    min_dist = _c(base.min_distance * distance_scale, 2.0, 30.0)
    max_dist = _c(base.max_distance * distance_scale, min_dist + 1.0, 60.0)
    return replace(
        base,
        max_active=max_active,
        initial_targets=initial_targets,
        spawn_interval=round(spawn_interval, 2),
        min_distance=round(min_dist, 1),
        max_distance=round(max_dist, 1),
        radius_min=round(radius_min, 2),
        radius_max=round(radius_max, 2),
        move_speed=round(_c(profile.move_speed, 0.0, 3.0), 2),
    )
