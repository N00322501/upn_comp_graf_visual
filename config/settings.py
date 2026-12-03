from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import asdict, fields, is_dataclass
from pathlib import Path
from typing import Any, TextIO

from config.defaults import (
    CROSSHAIR_PRESETS,
    DEFAULT_WINDOW_SIZE,
    DIFFICULTY_PRESETS,
    DURATION_MODES,
    FOV_MAX,
    FOV_MIN,
    MIN_WINDOW_SIZE,
    OPTIONAL_OBJECTIVES,
    SENSITIVITY_MAX,
    SENSITIVITY_MIN,
    SETTINGS_PATH,
    TARGET_MOTION_STYLES,
    TRAINING_MODES,
    Settings,
)

log = logging.getLogger(__name__)
_COLOR_RE = re.compile("^#[0-9a-fA-F]{6}$")


def _clamp(
    val: Any, default: Any, lo: float, hi: float, decimals: int | None = None
) -> Any:
    try:
        n = max(lo, min(hi, float(val)))
        if decimals is not None:
            return round(n, decimals)
        return int(n) if isinstance(default, int) else n
    except (TypeError, ValueError):
        return default


def _load_dataclass(cls: type, data: Any) -> Any:
    if not isinstance(data, dict):
        return cls()
    try:
        default_obj = cls()
    except Exception:
        return cls()
    kwargs = {}
    for f in fields(cls):
        if f.name not in data:
            continue
        val = data[f.name]
        default_val = getattr(default_obj, f.name, None)
        if default_val is not None and is_dataclass(default_val):
            kwargs[f.name] = _load_dataclass(type(default_val), val)
        else:
            kwargs[f.name] = val
    try:
        return cls(**kwargs)
    except Exception:
        return default_obj


def _validate_settings(s: Settings) -> Settings:
    w, c, cr = (s.window, s.camera, s.crosshair)
    w.width = _clamp(w.width, DEFAULT_WINDOW_SIZE[0], MIN_WINDOW_SIZE[0], 3840)
    w.height = _clamp(w.height, DEFAULT_WINDOW_SIZE[1], MIN_WINDOW_SIZE[1], 2160)
    w.fullscreen = bool(w.fullscreen)
    w.vsync = bool(w.vsync)
    w.resizable = True
    c.mouse_sensitivity = _clamp(
        c.mouse_sensitivity, 1.0, SENSITIVITY_MIN, SENSITIVITY_MAX, 2
    )
    c.fov = _clamp(c.fov, 90.0, FOV_MIN, FOV_MAX, 1)
    c.invert_y = bool(c.invert_y)
    if not isinstance(cr.color, str) or not _COLOR_RE.match(cr.color):
        cr.color = CROSSHAIR_PRESETS[0][0]
    cr.gap = _clamp(cr.gap, 8, 0, 40)
    cr.length = _clamp(cr.length, 12, 4, 40)
    cr.thickness = _clamp(cr.thickness, 2, 1, 8)
    cr.dot = _clamp(cr.dot, 2, 0, 10)
    s.ui.show_fps = bool(s.ui.show_fps)
    a = s.audio
    a.master_volume = _clamp(a.master_volume, 0.8, 0.0, 1.0, 2)
    a.effects_volume = _clamp(a.effects_volume, 0.9, 0.0, 1.0, 2)
    a.music_volume = _clamp(a.music_volume, 0.35, 0.0, 1.0, 2)
    a.music_enabled = bool(a.music_enabled)
    t = s.targets
    t.max_active = _clamp(t.max_active, 7, 1, 24)
    t.initial_targets = _clamp(t.initial_targets, 3, 0, 12)
    t.spawn_interval = _clamp(t.spawn_interval, 1.0, 0.2, 10.0, 2)
    t.min_distance = _clamp(t.min_distance, 6.5, 2.0, 30.0, 1)
    t.max_distance = _clamp(t.max_distance, 21.0, t.min_distance + 1.0, 60.0, 1)
    t.min_separation = _clamp(t.min_separation, 2.8, 1.0, 12.0, 1)
    t.radius_min = _clamp(t.radius_min, 0.64, 0.2, 3.0, 2)
    t.radius_max = _clamp(t.radius_max, 1.14, t.radius_min, 4.0, 2)
    t.spawn_duration = _clamp(t.spawn_duration, 0.45, 0.1, 3.0, 2)
    t.destruction_duration = _clamp(t.destruction_duration, 0.6, 0.1, 3.0, 2)
    t.move_speed = _clamp(t.move_speed, 0.35, 0.0, 3.0, 2)
    t.lifetime = _clamp(t.lifetime, 0.0, 0.0, 60.0, 2)
    t.group_chance = _clamp(t.group_chance, 0.0, 0.0, 1.0, 2)
    t.group_size = _clamp(t.group_size, 1, 1, 8)
    t.motion_style = (
        t.motion_style if t.motion_style in TARGET_MOTION_STYLES else "drift"
    )
    t.motion_variation = _clamp(t.motion_variation, 0.0, 0.0, 0.9, 2)
    t.direction_period = _clamp(t.direction_period, 0.0, 0.0, 10.0, 2)
    sh = s.shooting
    sh.max_range = _clamp(sh.max_range, 80.0, 10.0, 200.0, 1)
    sh.fire_cooldown = _clamp(sh.fire_cooldown, 0.13, 0.04, 2.0, 3)
    sh.tracer_life = _clamp(sh.tracer_life, 0.08, 0.02, 1.0, 3)
    sh.tracer_width = _clamp(sh.tracer_width, 0.018, 0.004, 0.2, 3)
    m = s.match
    m_mode = str(m.duration_mode).strip().lower()
    m.duration_mode = m_mode if m_mode in DURATION_MODES else "60"
    m.custom_duration = _clamp(m.custom_duration, 60, 15, 600)
    m.max_errors = _clamp(m.max_errors, 5, -1, 50)
    opt_key = str(getattr(m, "optional_objective", "chain_cluster")).strip().lower()
    m.optional_objective = (
        opt_key if opt_key in OPTIONAL_OBJECTIVES else "chain_cluster"
    )
    m.countdown = _clamp(m.countdown, 3.0, 1.0, 5.0, 1)
    sc = s.scoring
    sc.base_points = _clamp(sc.base_points, 100, 10, 2000)
    sc.small_bonus = _clamp(sc.small_bonus, 50, 0, 1000)
    sc.far_bonus = _clamp(sc.far_bonus, 50, 0, 1000)
    sc.small_radius = _clamp(sc.small_radius, 0.75, 0.2, 2.0, 2)
    sc.far_distance = _clamp(sc.far_distance, 14.0, 2.0, 60.0, 1)
    sc.combo_step = _clamp(sc.combo_step, 0.25, 0.0, 1.0, 2)
    sc.combo_max = _clamp(sc.combo_max, 4.0, 1.0, 10.0, 2)
    sc.combo_reset_on_miss = bool(sc.combo_reset_on_miss)
    d = s.difficulty
    d.preset = d.preset if d.preset in DIFFICULTY_PRESETS else "normal"
    d.radius_scale = _clamp(d.radius_scale, 1.0, 0.4, 2.0, 2)
    d.move_speed = _clamp(d.move_speed, 0.35, 0.0, 3.0, 2)
    d.spawn_interval_scale = _clamp(d.spawn_interval_scale, 1.0, 0.3, 2.5, 2)
    d.max_active_delta = _clamp(d.max_active_delta, 0, -6, 6)
    d.distance_scale = _clamp(d.distance_scale, 1.0, 0.5, 1.6, 2)
    mo = s.modes
    mo.selected = mo.selected if mo.selected in TRAINING_MODES else "precision"
    prec = mo.precision
    prec.group_chance = _clamp(prec.group_chance, 0.35, 0.0, 1.0, 2)
    prec.group_size = _clamp(prec.group_size, 3, 1, 6)
    prec.radius_scale = _clamp(prec.radius_scale, 0.76, 0.3, 1.5, 2)
    prec.max_active = _clamp(prec.max_active, 5, 1, 12)
    prec.spawn_interval = _clamp(prec.spawn_interval, 1.15, 0.25, 6.0, 2)
    ref = mo.reflex
    ref.lifetime = _clamp(ref.lifetime, 2.4, 0.5, 10.0, 2)
    ref.penalty = _clamp(ref.penalty, 75, 0, 1000)
    ref.spawn_interval = _clamp(ref.spawn_interval, 0.85, 0.25, 6.0, 2)
    ref.max_active = _clamp(ref.max_active, 2, 1, 8)
    ref.radius_scale = _clamp(ref.radius_scale, 0.95, 0.4, 2.0, 2)
    sp = mo.speed
    sp.duration = _clamp(sp.duration, 60, 15, 600)
    sp.spawn_interval = _clamp(sp.spawn_interval, 0.55, 0.15, 4.0, 2)
    sp.max_active = _clamp(sp.max_active, 5, 1, 16)
    sp.initial_targets = _clamp(sp.initial_targets, 4, 0, max(1, sp.max_active))
    sp.radius_min = _clamp(sp.radius_min, 0.52, 0.15, 2.0, 2)
    sp.radius_max = _clamp(sp.radius_max, 1.12, sp.radius_min, 3.0, 2)
    sp.combo_step = _clamp(sp.combo_step, 0.35, 0.0, 1.0, 2)
    sp.combo_max = _clamp(sp.combo_max, 5.0, 1.0, 10.0, 2)
    tr = mo.tracking
    tr.lifetime = _clamp(tr.lifetime, 12.0, 2.0, 60.0, 2)
    tr.move_speed_min = _clamp(tr.move_speed_min, 0.55, 0.05, 3.0, 2)
    tr.move_speed_max = _clamp(tr.move_speed_max, 1.15, tr.move_speed_min, 3.0, 2)
    tr.direction_period = _clamp(tr.direction_period, 2.0, 0.4, 10.0, 2)
    tr.points_per_second = _clamp(tr.points_per_second, 45, 0, 500)
    tr.radius_scale = _clamp(tr.radius_scale, 1.15, 0.4, 2.0, 2)
    if int(getattr(s, "version", 0) or 0) < 7:
        if abs(t.radius_min - 0.55) < 1e-03:
            t.radius_min = 0.64
        if abs(t.radius_max - 1.05) < 1e-03:
            t.radius_max = max(t.radius_min, 1.14)
        if abs(prec.radius_scale - 0.62) < 1e-03:
            prec.radius_scale = 0.76
        if abs(ref.radius_scale - 0.9) < 1e-03:
            ref.radius_scale = 0.95
        if abs(sp.radius_min - 0.38) < 1e-03:
            sp.radius_min = 0.52
        if abs(sp.radius_max - 1.05) < 1e-03:
            sp.radius_max = max(sp.radius_min, 1.12)
        if d.preset == "hard":
            d.radius_scale = 0.84
            d.distance_scale = 1.12
    s.version = 7
    return s


def settings_from_dict(raw: dict[str, Any] | None) -> Settings:
    return _validate_settings(
        _load_dataclass(Settings, raw if isinstance(raw, dict) else {})
    )


def load_settings(path: Path = SETTINGS_PATH) -> Settings:
    path = Path(path)
    if not path.exists():
        settings = Settings()
        save_settings(settings, path)
        return settings
    try:
        with path.open("r", encoding="utf-8") as handle:
            raw = json.load(handle)
        if not isinstance(raw, dict):
            raise ValueError("El JSON raíz debe ser un objeto")  # noqa: TRY004
        return settings_from_dict(raw)
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        log.warning(
            "Configuración inválida en %s (%s); usando valores por defecto", path, exc
        )
        backup = path.with_name(path.name + ".bak")
        try:
            path.replace(backup)
        except OSError:
            pass
        settings = Settings()
        save_settings(settings, path)
        return settings


def save_settings(settings: Settings, path: Path = SETTINGS_PATH) -> bool:
    path = Path(path)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(asdict(settings), indent=2, ensure_ascii=False) + "\n"
        temporary = path.with_name(path.name + ".tmp")
        with temporary.open("w", encoding="utf-8") as handle:
            handle.write(payload)
            handle.flush()
            _fsync(handle)
        temporary.replace(path)
        return True
    except OSError as exc:
        log.error("No se pudo guardar la configuración en %s: %s", path, exc)
        return False


def _fsync(handle: TextIO) -> None:
    try:
        os.fsync(handle.fileno())
    except (AttributeError, OSError):
        pass
