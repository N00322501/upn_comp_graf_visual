from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

KIND_SPHERE = "sphere"
KIND_DISC = "disc"
KIND_GEOMETRIC = "geometric"
TARGET_KINDS = (KIND_SPHERE, KIND_DISC, KIND_GEOMETRIC)
MOTION_STYLES = ("drift", "orbit", "zigzag", "mixed")
STATE_SPAWNING = "spawning"
STATE_ACTIVE = "active"
STATE_DESTROYING = "destroying"
STATE_DEAD = "dead"
COLOR_CYAN = (0.14, 0.9, 1.0)
COLOR_MAGENTA = (1.0, 0.23, 0.83)
COLOR_VIOLET = (0.62, 0.42, 1.0)
KIND_COLORS = {
    KIND_SPHERE: COLOR_CYAN,
    KIND_DISC: COLOR_MAGENTA,
    KIND_GEOMETRIC: COLOR_VIOLET,
}


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def motion_amplitude(
    move_speed: float, motion_style: str = "drift", motion_variation: float = 0.0
) -> np.ndarray:
    if float(move_speed) <= 0.0:
        return np.zeros(3, dtype=np.float64)
    variation = max(0.0, min(0.9, float(motion_variation)))
    if motion_style == "orbit":
        radius = 0.85 + 1.35 * variation
        return np.array([radius, radius * 0.55, radius * 0.7], dtype=np.float64)
    if motion_style == "zigzag":
        amplitude = 0.95 + 1.6 * variation
        return np.array([amplitude, 0.45, 0.35], dtype=np.float64)
    if motion_style == "mixed":
        orbit_r = 0.8 + 1.1 * variation
        return np.array(
            [
                0.85 + 1.2 * variation,
                max(orbit_r * 0.55, 0.5),
                max(orbit_r * 0.7, 0.4),
            ],
            dtype=np.float64,
        )
    scale = 1.0 + 0.9 * variation
    return np.array([0.55 * scale, 0.35 * scale, 0.45 * scale], dtype=np.float64)


@dataclass
class Target:
    id: int
    kind: str
    position: np.ndarray
    radius: float
    color: tuple[float, float, float]
    spawn_duration: float = 0.45
    destruction_duration: float = 0.6
    move_speed: float = 0.0
    motion_phase: float = 0.0
    age: float = 0.0
    destroy_age: float = 0.0
    state: str = STATE_SPAWNING
    lifetime: float = 0.0
    motion_style: str = "drift"
    motion_variation: float = 0.0
    direction_period: float = 0.0
    reward_cluster_id: int = 0
    is_reward: bool = False
    size_boost: float = 1.0
    anchor: np.ndarray = field(init=False, repr=False)
    motion_time: float = field(default=0.0, init=False)
    pulse_time: float = field(default=0.0, init=False)
    life_age: float = field(default=0.0, init=False)
    expired: bool = field(default=False, init=False)
    _expired_reported: bool = field(default=False, init=False, repr=False)

    def __post_init__(self) -> None:
        self.position = np.asarray(self.position, dtype=np.float32).reshape(3)
        self.anchor = self.position.copy()
        self.radius = max(0.05, float(self.radius))
        self.spawn_duration = max(0.001, float(self.spawn_duration))
        self.destruction_duration = max(0.001, float(self.destruction_duration))
        self.move_speed = max(0.0, float(self.move_speed))
        self.motion_phase = float(self.motion_phase)
        self.lifetime = max(0.0, float(self.lifetime))
        self.motion_variation = max(0.0, min(0.9, float(self.motion_variation)))
        self.direction_period = max(0.0, float(self.direction_period))
        self.motion_style = (
            self.motion_style if self.motion_style in MOTION_STYLES else "drift"
        )
        self.color = tuple(float(channel) for channel in self.color)

    @property
    def active(self) -> bool:
        return self.state in (STATE_SPAWNING, STATE_ACTIVE)

    @property
    def collidable(self) -> bool:
        return self.active

    @property
    def alive(self) -> bool:
        return self.state != STATE_DEAD

    @property
    def spawn_progress(self) -> float:
        if self.state != STATE_SPAWNING:
            return 1.0
        return _clamp01(self.age / self.spawn_duration)

    @property
    def destruction_progress(self) -> float:
        if self.state != STATE_DESTROYING:
            return 0.0
        return _clamp01(self.destroy_age / self.destruction_duration)

    @property
    def render_scale(self) -> float:
        boost = max(0.5, float(self.size_boost))
        if self.state == STATE_SPAWNING:
            t = self.spawn_progress
            eased = 1.0 - (1.0 - t) ** 3
            return max(0.02, 0.18 + 0.82 * eased + 0.1 * np.sin(np.pi * t)) * boost
        if self.state == STATE_DESTROYING:
            t = self.destruction_progress
            return max(0.02, (1.0 - t) ** 1.35) * boost
        if self.state == STATE_DEAD:
            return 0.0
        return boost

    @property
    def collision_radius(self) -> float:
        return self.radius * max(0.5, float(self.size_boost))

    @property
    def flash_strength(self) -> float:
        if self.state == STATE_SPAWNING:
            fade = max(0.001, self.spawn_duration * 0.35)
            return _clamp01(1.0 - self.age / fade) * 0.75
        if self.state == STATE_DESTROYING:
            return _clamp01(1.0 - self.destruction_progress)
        if self.is_reward and self.state == STATE_ACTIVE:
            return 0.22 + 0.16 * math.sin(self.pulse_time * 6.5 + self.motion_phase)
        return 0.0

    @property
    def render_color(self) -> tuple[float, float, float]:
        flash = self.flash_strength
        return tuple(channel + (1.0 - channel) * flash for channel in self.color)

    def update(self, dt: float, freeze_motion: bool = False) -> None:
        dt = max(0.0, float(dt))
        self.pulse_time += dt
        if self.state == STATE_SPAWNING:
            self.age += dt
            if self.age >= self.spawn_duration:
                self.age = self.spawn_duration
                self.state = STATE_ACTIVE
        elif self.state == STATE_DESTROYING:
            self.destroy_age += dt
            if self.destroy_age >= self.destruction_duration:
                self.destroy_age = self.destruction_duration
                self.state = STATE_DEAD
            return
        if self.state == STATE_DEAD or freeze_motion:
            return
            return
        if self.state == STATE_ACTIVE and self.lifetime > 0.0:
            self.life_age += dt
            if self.life_age >= self.lifetime:
                self.expire()
                return
        if self.move_speed <= 0.0:
            return
        self.motion_time += dt
        self.position = self.anchor + self._motion_offset(
            self.motion_time + self.motion_phase
        )

    def _motion_offset(self, t: float) -> np.ndarray:
        omega = self.move_speed
        variation = self.motion_variation
        if self.motion_style == "orbit":
            radius = 0.85 + 1.35 * variation
            return np.array(
                [
                    np.cos(t * omega) * radius,
                    np.sin(t * omega * 0.8 + 1.1) * radius * 0.55,
                    np.sin(t * omega * 0.65) * radius * 0.7,
                ],
                dtype=np.float32,
            )
        if self.motion_style == "zigzag":
            period = self.direction_period
            if period <= 0.0:
                period = max(0.4, math.pi / max(omega, 0.001))
            step = t / period
            fraction = step - math.floor(step)
            triangle = 1.0 - 4.0 * abs(fraction - 0.5)
            amplitude = 0.95 + 1.6 * variation
            return np.array(
                [
                    triangle * amplitude,
                    np.sin(t * omega * 1.25 + 0.4) * 0.45,
                    np.cos(t * omega * 0.7) * 0.35,
                ],
                dtype=np.float32,
            )
        if self.motion_style == "mixed":
            radius = 0.8 + 1.1 * variation
            orbit = np.array(
                [
                    np.cos(t * omega) * radius,
                    np.sin(t * omega * 0.8 + 1.1) * radius * 0.55,
                    np.sin(t * omega * 0.65) * radius * 0.7,
                ],
                dtype=np.float32,
            )
            period = max(0.4, math.pi / max(omega, 0.001))
            step = t / period
            fraction = step - math.floor(step)
            zigzag = np.array(
                [
                    (1.0 - 4.0 * abs(fraction - 0.5)) * (0.85 + 1.2 * variation),
                    np.sin(t * omega * 1.25 + 0.4) * 0.5,
                    np.cos(t * omega * 0.7) * 0.4,
                ],
                dtype=np.float32,
            )
            blend = 0.5 + 0.5 * math.sin(t * 0.31 + self.motion_phase)
            return orbit * blend + zigzag * (1.0 - blend)
        scale = 1.0 + 0.9 * variation
        return np.array(
            [
                np.sin(t * omega) * 0.55 * scale,
                np.sin(t * omega * 0.7 + 1.3) * 0.35 * scale,
                np.cos(t * omega * 0.55 + 0.7) * 0.45 * scale,
            ],
            dtype=np.float32,
        )

    def expire(self) -> bool:
        if not self.collidable:
            return False
        self.expired = True
        self.state = STATE_DESTROYING
        self.destroy_age = 0.0
        return True

    def take_expired(self) -> bool:
        if not self.expired or self._expired_reported:
            return False
        self._expired_reported = True
        return True

    def destroy(self) -> bool:
        if not self.collidable:
            return False
        self.state = STATE_DESTROYING
        self.destroy_age = 0.0
        return True
