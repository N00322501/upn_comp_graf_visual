from __future__ import annotations

import math
import random
from collections.abc import Sequence

import numpy as np

from config.defaults import (
    FRONTAL_HALF_WIDTH,
    FRONTAL_MAX_PITCH_DEG,
    FRONTAL_MAX_YAW_DEG,
    FRONTAL_MIN_DEPTH,
    PLAYER_EYE,
    PLAYER_FORWARD,
    ROOM_CENTER_Z,
    ROOM_DEPTH,
    ROOM_HEIGHT,
    ROOM_WIDTH,
    SPAWN_MARGIN,
    TargetSettings,
)
from entities.target import (
    KIND_COLORS,
    KIND_SPHERE,
    TARGET_KINDS,
    Target,
    motion_amplitude,
)

_REWARD_GOLD = (1.0, 0.82, 0.18)
_SHOCKWAVE_ORANGE = (1.0, 0.55, 0.16)
_MIN_APPARENT_TAN = 0.033

_MAX_SPAWN_ATTEMPTS = 64
_STRICT_MOTION_ATTEMPTS = 48
_RETRY_SECONDS = 0.35
_GALLERY_EYE = np.asarray(PLAYER_EYE, dtype=np.float64)
_FRONT_FORWARD = np.asarray(PLAYER_FORWARD, dtype=np.float64)
_FRONT_RIGHT = np.array([1.0, 0.0, 0.0], dtype=np.float64)
_FRONT_UP = np.array([0.0, 1.0, 0.0], dtype=np.float64)
_TAN_MAX_YAW = math.tan(math.radians(FRONTAL_MAX_YAW_DEG))
_TAN_MAX_PITCH = math.tan(math.radians(FRONTAL_MAX_PITCH_DEG))


class TargetManager:
    def __init__(self, settings: TargetSettings, seed: int | None = None) -> None:
        self.settings = settings
        self._rng = random.Random(seed)
        self.targets: list[Target] = []
        self._spawn_timer = 0.0
        self._initial_remaining = 0
        self._next_id = 1
        self._next_cluster_id = 1
        self._spawn_events: list[Target] = []
        self._escaped_events: list[Target] = []
        self.total_spawned = 0
        self.total_destroyed = 0
        self.total_escaped = 0
        self.failed_spawns = 0
        half_w = min(FRONTAL_HALF_WIDTH, ROOM_WIDTH * 0.5 - SPAWN_MARGIN)
        half_d = ROOM_DEPTH * 0.5 - SPAWN_MARGIN
        min_y = max(0.85, SPAWN_MARGIN * 0.75)
        max_y = min(ROOM_HEIGHT - SPAWN_MARGIN, 5.8)
        min_z = ROOM_CENTER_Z - half_d
        max_z = min(ROOM_CENTER_Z + half_d, PLAYER_EYE[2] - FRONTAL_MIN_DEPTH)
        self.bounds_min = np.array([-half_w, min_y, min_z], dtype=np.float32)
        self.bounds_max = np.array([half_w, max_y, max_z], dtype=np.float32)
        self._reset_schedule()

    @property
    def active_count(self) -> int:
        return sum(
            1 for target in self.targets if target.active and not target.is_reward
        )

    @property
    def visible_active_count(self) -> int:
        return sum(1 for target in self.targets if target.active)

    @property
    def alive_count(self) -> int:
        return len(self.targets)

    def _reset_schedule(self) -> None:
        self._spawn_timer = max(0.2, float(self.settings.spawn_interval))
        self._initial_remaining = min(
            max(0, int(self.settings.initial_targets)),
            max(1, int(self.settings.max_active)),
        )

    def apply_settings(self, settings: TargetSettings) -> None:
        self.settings = settings
        self._reset_schedule()

    def reset(self) -> None:
        self.targets.clear()
        self._spawn_events.clear()
        self._escaped_events.clear()
        self._next_id = 1
        self._next_cluster_id = 1
        self.total_spawned = 0
        self.total_destroyed = 0
        self.total_escaped = 0
        self.failed_spawns = 0
        self._reset_schedule()

    def clear(self) -> None:
        self.targets.clear()
        self._spawn_events.clear()
        self._escaped_events.clear()
        self._reset_schedule()

    def take_spawn_events(self) -> list[Target]:
        events = self._spawn_events
        self._spawn_events = []
        return events

    def take_escape_events(self) -> list[Target]:
        events = self._escaped_events
        self._escaped_events = []
        return events

    def register_destruction(self) -> None:
        self.total_destroyed += 1

    def update(
        self,
        dt: float,
        origin: Sequence[float],
        forward: Sequence[float],
        right: Sequence[float],
        up: Sequence[float],
        fov_deg: float,
        aspect: float,
        freeze_targets: bool = False,
    ) -> None:
        dt = max(0.0, float(dt))
        eye = self._resolve_eye(origin)
        for target in self.targets:
            target.update(dt, freeze_motion=freeze_targets and not target.is_reward)
            if target.alive and target.move_speed > 0.0:
                target.position = self._clamp_to_frontal_zone(
                    target.position, _GALLERY_EYE, target.radius
                )
            if target.take_expired() and not target.is_reward:
                self._escaped_events.append(target)
                self.total_escaped += 1
        self.targets = [target for target in self.targets if target.alive]
        if self.active_count >= self.settings.max_active:
            self._spawn_timer = max(self._spawn_timer, 0.0)
            return
        while (
            self._initial_remaining > 0 and self.active_count < self.settings.max_active
        ):
            self._initial_remaining -= 1
            if not self._spawn_one(eye):
                self._initial_remaining = 0
                self._spawn_timer = _RETRY_SECONDS
                return
        self._spawn_timer -= dt
        if self._spawn_timer > 0.0 or self.active_count >= self.settings.max_active:
            return
        if self._spawn_one(eye):
            self._spawn_timer = max(0.2, float(self.settings.spawn_interval))
        else:
            self._spawn_timer = _RETRY_SECONDS

    def _resolve_eye(self, origin: Sequence[float]) -> np.ndarray:
        eye = np.asarray(origin, dtype=np.float64).reshape(3)
        if not np.all(np.isfinite(eye)):
            return np.asarray(PLAYER_EYE, dtype=np.float64)
        if float(eye[2]) <= float(self.bounds_min[2]) + FRONTAL_MIN_DEPTH + 1.0:
            return np.asarray(PLAYER_EYE, dtype=np.float64)
        return eye

    def _spawn_one(
        self,
        eye: Sequence[float],
        allow_group: bool = True,
    ) -> bool:
        settings = self.settings
        eye_v = self._resolve_eye(eye)
        speed = float(settings.move_speed)
        if speed > 0.0 and settings.motion_variation > 0.0:
            floor = max(0.05, 1.0 - float(settings.motion_variation))
            speed *= self._rng.uniform(floor, 1.0)
        extents = motion_amplitude(
            speed, str(settings.motion_style), float(settings.motion_variation)
        )
        zero_extents = np.zeros(3, dtype=np.float64)
        r_lo = min(float(settings.radius_min), float(settings.radius_max))
        r_hi = max(float(settings.radius_min), float(settings.radius_max))
        for attempt in range(_MAX_SPAWN_ATTEMPTS):
            base_radius = self._rng.uniform(r_lo, r_hi)
            active_extents = (
                extents if attempt < _STRICT_MOTION_ATTEMPTS else zero_extents
            )
            est_radius = (
                min(base_radius, 1.5)
                if attempt >= _STRICT_MOTION_ATTEMPTS
                else base_radius
            )
            point = self._sample_frontal_point(eye_v, active_extents + est_radius)
            if point is None:
                continue
            dist = float(np.linalg.norm(point - eye_v))
            far_t = max(0.0, min(1.0, (dist - 10.0) / 14.0))
            min_apparent = dist * _MIN_APPARENT_TAN
            radius = max(base_radius * (1.0 + 0.22 * far_t), min_apparent)
            radius = min(radius, max(r_hi * 1.28, min_apparent))
            eff_radius = (
                min(radius, 1.5) if attempt >= _STRICT_MOTION_ATTEMPTS else radius
            )
            if radius > base_radius:
                point = self._clamp_to_frontal_zone(
                    point, _GALLERY_EYE, eff_radius + float(active_extents[0])
                ).astype(np.float64)
                point = self._clamp_to_frontal_zone(
                    point, eye_v, eff_radius + float(active_extents[0])
                ).astype(np.float64)
            if not self._inside_frontal_zone(point, eye_v, eff_radius, active_extents):
                continue
            if not self._separated(point, radius):
                continue
            kind = self._rng.choice(TARGET_KINDS)
            self._append_target(point, radius, kind, speed)
            if (
                allow_group
                and settings.group_chance > 0.0
                and (settings.group_size > 1)
                and (self._rng.random() < float(settings.group_chance))
            ):
                self._spawn_group(
                    point,
                    radius,
                    kind,
                    speed,
                    eye=eye_v,
                    extents=active_extents,
                )
            return True
        self.failed_spawns += 1
        return False

    def _sample_frontal_point(
        self, eye: np.ndarray, margin: np.ndarray
    ) -> np.ndarray | None:
        mx, my, mz = (float(margin[0]), float(margin[1]), float(margin[2]))
        gx, gy, gz = (
            float(_GALLERY_EYE[0]),
            float(_GALLERY_EYE[1]),
            float(_GALLERY_EYE[2]),
        )
        ex, ey, ez = (float(eye[0]), float(eye[1]), float(eye[2]))
        ref_z = min(gz, ez)
        z_lo = float(self.bounds_min[2]) + mz
        z_hi = min(
            float(self.bounds_max[2]) - mz,
            ref_z - (FRONTAL_MIN_DEPTH + mz),
        )
        if z_lo > z_hi:
            return None
        bmin_x = float(self.bounds_min[0]) + mx
        bmax_x = float(self.bounds_max[0]) - mx
        if bmin_x > bmax_x:
            return None
        strafe_half = 0.5 * abs(ex - gx)
        box_gap = max(0.0, ex - bmax_x, bmin_x - ex, gx - bmax_x, bmin_x - gx)
        need_cone_dx = max(strafe_half, box_gap)
        cone_depth_floor = max(
            (mx + need_cone_dx) / max(1e-04, _TAN_MAX_YAW),
            (my + 0.5 * abs(ey - gy)) / max(1e-04, _TAN_MAX_PITCH),
        )
        allowed_depth_lo = max(ref_z - z_hi, cone_depth_floor)
        allowed_depth_hi = ref_z - z_lo
        if allowed_depth_lo > allowed_depth_hi:
            return None
        min_dist = max(FRONTAL_MIN_DEPTH, float(self.settings.min_distance))
        max_dist = max(min_dist + 0.5, float(self.settings.max_distance))
        want_lo = max(allowed_depth_lo, min_dist / 1.12)
        want_hi = min(allowed_depth_hi, max_dist)
        if want_lo <= want_hi:
            depth_lo, depth_hi = (want_lo, want_hi)
        else:
            depth_lo = min(max(allowed_depth_lo, min_dist), allowed_depth_hi)
            depth_hi = max(depth_lo, allowed_depth_hi)
        depth = self._rng.uniform(depth_lo, depth_hi)
        z = ref_z - depth
        cone_dx = max(0.0, depth * _TAN_MAX_YAW - mx)
        x_lo = max(bmin_x, gx - cone_dx, ex - cone_dx)
        x_hi = min(bmax_x, gx + cone_dx, ex + cone_dx)
        cone_dy = max(0.0, depth * _TAN_MAX_PITCH - my)
        y_lo = max(float(self.bounds_min[1]) + my, gy - cone_dy, ey - cone_dy)
        y_hi = min(float(self.bounds_max[1]) - my, gy + cone_dy, ey + cone_dy)
        if x_lo > x_hi or y_lo > y_hi:
            return None
        x = self._rng.uniform(x_lo, x_hi)
        y = self._rng.uniform(y_lo, y_hi)
        return np.array([x, y, z], dtype=np.float64)

    def _append_target(
        self, point: np.ndarray, radius: float, kind: str, speed: float
    ) -> Target:
        settings = self.settings
        target = Target(
            id=self._next_id,
            kind=kind,
            position=point.astype(np.float32),
            radius=radius,
            color=KIND_COLORS[kind],
            spawn_duration=float(settings.spawn_duration),
            destruction_duration=float(settings.destruction_duration),
            move_speed=speed,
            motion_phase=self._rng.uniform(0.0, math.tau),
            lifetime=float(settings.lifetime),
            motion_style=str(settings.motion_style),
            motion_variation=float(settings.motion_variation),
            direction_period=float(settings.direction_period),
        )
        self._next_id += 1
        self.targets.append(target)
        self._spawn_events.append(target)
        self.total_spawned += 1
        return target

    def _spawn_group(
        self,
        anchor: np.ndarray,
        radius: float,
        kind: str,
        speed: float,
        *,
        eye: np.ndarray,
        extents: np.ndarray,
    ) -> None:
        settings = self.settings
        spacing = max(max(1.0, float(settings.min_separation)), radius * 2.0 + 0.35)
        eff_radius = min(radius, 1.5)
        for _extra in range(max(0, int(settings.group_size)) - 1):
            if self.active_count >= int(settings.max_active):
                return
            for _attempt in range(16):
                angle = self._rng.uniform(0.0, math.tau)
                distance = spacing * self._rng.uniform(1.0, 1.45)
                candidate = (
                    anchor
                    + _FRONT_RIGHT * (math.cos(angle) * distance)
                    + _FRONT_UP * (math.sin(angle) * distance)
                )
                if not self._inside_frontal_zone(
                    candidate, eye, eff_radius, extents
                ):
                    continue
                if not self._separated(candidate, radius):
                    continue
                self._append_target(candidate, radius, kind, speed)
                break
            else:
                return

    def _inside_bounds(self, point: np.ndarray, margin: np.ndarray | float = 0.0) -> bool:
        lo = self.bounds_min.astype(np.float64) + margin
        hi = self.bounds_max.astype(np.float64) - margin
        if np.any(lo > hi):
            return False
        return bool(np.all(point >= lo) and np.all(point <= hi))

    def _inside_frontal_zone(
        self,
        point: np.ndarray,
        eye: np.ndarray,
        radius: float = 0.0,
        extents: Sequence[float] | None = None,
    ) -> bool:
        ext = (
            np.zeros(3, dtype=np.float64)
            if extents is None
            else np.asarray(extents, dtype=np.float64).reshape(3)
        )
        margin = ext + max(0.0, float(radius))
        if not self._inside_bounds(point, margin):
            return False
        for ref_eye in (_GALLERY_EYE, eye):
            offset = point - ref_eye
            depth = float(np.dot(offset, _FRONT_FORWARD))
            if depth - float(margin[2]) < FRONTAL_MIN_DEPTH - 1e-06:
                return False
            lateral = abs(float(np.dot(offset, _FRONT_RIGHT))) + float(margin[0])
            vertical = abs(float(np.dot(offset, _FRONT_UP))) + float(margin[1])
            if (
                lateral > depth * _TAN_MAX_YAW + 1e-06
                or vertical > depth * _TAN_MAX_PITCH + 1e-06
            ):
                return False
        return True

    def _clamp_to_frontal_zone(
        self, point: np.ndarray, eye: np.ndarray, radius: float
    ) -> np.ndarray:
        r = min(max(0.0, float(radius)), 1.5)
        z_lo = float(self.bounds_min[2]) + r
        z_hi = min(
            float(self.bounds_max[2]) - r,
            float(eye[2]) - (FRONTAL_MIN_DEPTH + r),
        )
        z = (z_lo + z_hi) * 0.5 if z_lo > z_hi else min(max(float(point[2]), z_lo), z_hi)
        depth = max(FRONTAL_MIN_DEPTH, float(eye[2]) - z)
        cone_dx = max(0.0, depth * _TAN_MAX_YAW - r)
        x_lo = max(float(self.bounds_min[0]) + r, float(eye[0]) - cone_dx)
        x_hi = min(float(self.bounds_max[0]) - r, float(eye[0]) + cone_dx)
        x = (x_lo + x_hi) * 0.5 if x_lo > x_hi else min(max(float(point[0]), x_lo), x_hi)
        cone_dy = max(0.0, depth * _TAN_MAX_PITCH - r)
        y_lo = max(float(self.bounds_min[1]) + r, float(eye[1]) - cone_dy)
        y_hi = min(float(self.bounds_max[1]) - r, float(eye[1]) + cone_dy)
        y = (y_lo + y_hi) * 0.5 if y_lo > y_hi else min(max(float(point[1]), y_lo), y_hi)
        return np.array([x, y, z], dtype=np.float32)

    def spawn_reward_cluster(
        self,
        eye: Sequence[float],
        count: int = 6,
        effects=None,
    ) -> int:
        eye_v = self._resolve_eye(eye)
        total = max(2, int(count))
        cluster_id = self._next_cluster_id
        self._next_cluster_id += 1
        radius = 0.6
        ref_z = min(float(_GALLERY_EYE[2]), float(eye_v[2]))
        depth = 10.6
        cz = ref_z - depth
        cx = max(-2.0, min(2.0, float(eye_v[0]) * 0.45))
        cy = 2.65
        center = np.array([cx, cy, cz], dtype=np.float64)
        ring_count = total - 1
        ring_radius = 1.62
        offsets = [np.zeros(3, dtype=np.float64)]
        phase_base = self._rng.uniform(0.0, math.tau)
        for idx in range(ring_count):
            angle = phase_base + math.tau * idx / max(1, ring_count)
            offsets.append(
                _FRONT_RIGHT * (math.cos(angle) * ring_radius)
                + _FRONT_UP * (math.sin(angle) * ring_radius * 0.85)
            )
        spawned = 0
        for idx, offset in enumerate(offsets):
            raw_pt = center + offset
            clamped = self._clamp_to_frontal_zone(raw_pt, _GALLERY_EYE, radius)
            clamped = self._clamp_to_frontal_zone(clamped, eye_v, radius)
            target = Target(
                id=self._next_id,
                kind=KIND_SPHERE,
                position=clamped,
                radius=radius,
                color=_REWARD_GOLD,
                spawn_duration=0.28,
                destruction_duration=0.62,
                move_speed=0.28,
                motion_phase=phase_base + idx * 0.7,
                lifetime=11.0,
                motion_style="drift",
                reward_cluster_id=cluster_id,
                is_reward=True,
            )
            self._next_id += 1
            self.targets.append(target)
            self.total_spawned += 1
            spawned += 1
            if effects is not None:
                effects.spawn(target.position, _REWARD_GOLD, radius * 1.3)
        return spawned

    def detonate_cluster(
        self,
        cluster_id: int,
        origin_pos: Sequence[float],
        effects=None,
        exclude_id: int = 0,
    ) -> int:
        if int(cluster_id) <= 0:
            return 0
        src = np.asarray(origin_pos, dtype=np.float32).reshape(3)
        detonated = 0
        for target in self.targets:
            if (
                target.reward_cluster_id != cluster_id
                or target.id == exclude_id
                or not target.collidable
            ):
                continue
            if target.destroy():
                detonated += 1
                self.register_destruction()
                if effects is not None:
                    effects.tracer(src, target.position, _REWARD_GOLD, 0.32, 0.036)
                    effects.impact(target.position, (0.0, 0.0, 1.0), _REWARD_GOLD)
                    effects.destruction(
                        target.position, _REWARD_GOLD, target.radius * 1.35
                    )
        return detonated

    def detonate_nearby(
        self,
        origin_pos: Sequence[float],
        blast_radius: float,
        effects=None,
        exclude_id: int = 0,
    ) -> int:
        src = np.asarray(origin_pos, dtype=np.float64).reshape(3)
        limit = max(0.5, float(blast_radius))
        detonated = 0
        for target in self.targets:
            if (
                target.id == exclude_id
                or target.is_reward
                or not target.collidable
            ):
                continue
            dist = float(np.linalg.norm(target.position.astype(np.float64) - src))
            if dist <= limit + float(target.collision_radius) and target.destroy():
                detonated += 1
                self.register_destruction()
                if effects is not None:
                    effects.tracer(
                        src.astype(np.float32),
                        target.position,
                        _SHOCKWAVE_ORANGE,
                        0.22,
                        0.028,
                    )
                    effects.destruction(
                        target.position, target.color, target.radius * 1.15
                    )
        return detonated

    def _separated(self, point: np.ndarray, radius: float) -> bool:
        minimum = max(1.0, float(self.settings.min_separation))
        for other in self.targets:
            if not other.alive:
                continue
            required = max(minimum, float(other.radius) + radius + 0.35)
            if float(np.linalg.norm(point - other.position)) < required:
                return False
        return True
