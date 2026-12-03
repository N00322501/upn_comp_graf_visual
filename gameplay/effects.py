from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

import numpy as np

Color = tuple[float, float, float]
_SPARK_COLOR = (1.0, 0.78, 0.42)


@dataclass
class Flash:
    position: np.ndarray
    color: Color
    size: float
    life: float
    age: float = 0.0

    @property
    def progress(self) -> float:
        return min(1.0, max(0.0, self.age / max(0.0001, self.life)))

    @property
    def alive(self) -> bool:
        return self.age < self.life


@dataclass
class Particle:
    position: np.ndarray
    velocity: np.ndarray
    color: Color
    size: float
    life: float
    gravity: float = -5.5
    age: float = 0.0

    @property
    def progress(self) -> float:
        return min(1.0, max(0.0, self.age / max(0.0001, self.life)))

    @property
    def alive(self) -> bool:
        return self.age < self.life

    def update(self, dt: float) -> None:
        self.age += dt
        self.velocity[1] += self.gravity * dt
        self.position += self.velocity * dt


@dataclass
class Tracer:
    start: np.ndarray
    end: np.ndarray
    color: Color
    life: float
    width: float
    age: float = 0.0

    @property
    def progress(self) -> float:
        return min(1.0, max(0.0, self.age / max(0.0001, self.life)))

    @property
    def alive(self) -> bool:
        return self.age < self.life


@dataclass
class Pulse:
    position: np.ndarray
    color: Color
    start_size: float
    end_size: float
    life: float
    age: float = 0.0

    @property
    def progress(self) -> float:
        return min(1.0, max(0.0, self.age / max(0.0001, self.life)))

    @property
    def size(self) -> float:
        t = 1.0 - (1.0 - self.progress) ** 2
        return self.start_size + (self.end_size - self.start_size) * t

    @property
    def alive(self) -> bool:
        return self.age < self.life


@dataclass
class FloatingPopup:
    position: np.ndarray
    text: str
    color: tuple[int, int, int] = (0, 229, 255)
    subtext: str = ""
    life: float = 0.95
    rise_speed: float = 1.35
    scale_mult: float = 1.0
    age: float = 0.0

    @property
    def progress(self) -> float:
        return min(1.0, max(0.0, self.age / max(0.0001, self.life)))

    @property
    def alive(self) -> bool:
        return self.age < self.life

    @property
    def alpha(self) -> float:
        p = self.progress
        if p < 0.1:
            return p / 0.1
        if p < 0.42:
            return 1.0
        fade = (1.0 - p) / 0.58
        return max(0.0, min(1.0, fade * fade))

    @property
    def pop_scale(self) -> float:
        p = self.progress
        punch = 1.0 + 0.24 * max(0.0, 1.0 - p / 0.16)
        return punch * max(0.5, float(self.scale_mult))

    def update(self, dt: float) -> None:
        self.age += dt
        speed = self.rise_speed * (1.0 - 0.48 * self.progress)
        self.position[1] += np.float32(speed * dt)


@dataclass
class Effects:
    seed: int | None = None
    flashes: list[Flash] = field(default_factory=list)
    particles: list[Particle] = field(default_factory=list)
    tracers: list[Tracer] = field(default_factory=list)
    pulses: list[Pulse] = field(default_factory=list)
    popups: list[FloatingPopup] = field(default_factory=list)
    _rng: random.Random = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._rng = random.Random(self.seed)

    def clear(self) -> None:
        self.flashes.clear()
        self.particles.clear()
        self.tracers.clear()
        self.pulses.clear()
        self.popups.clear()

    def update(self, dt: float) -> None:
        dt = max(0.0, float(dt))
        for particle in self.particles:
            particle.update(dt)
        for popup in self.popups:
            popup.update(dt)
        for effect in (*self.flashes, *self.tracers, *self.pulses):
            effect.age += dt
        self.flashes = [effect for effect in self.flashes if effect.alive]
        self.particles = [effect for effect in self.particles if effect.alive]
        self.tracers = [effect for effect in self.tracers if effect.alive]
        self.pulses = [effect for effect in self.pulses if effect.alive]
        self.popups = [effect for effect in self.popups if effect.alive]

    def popup(
        self,
        position,
        text: str,
        color: tuple[int, int, int] = (0, 229, 255),
        subtext: str = "",
        life: float = 0.95,
        rise_speed: float = 1.35,
        scale_mult: float = 1.0,
    ) -> None:
        if not text:
            return
        pt = np.asarray(position, dtype=np.float32).reshape(3).copy()
        if len(self.popups) >= 24:
            self.popups.pop(0)
        self.popups.append(
            FloatingPopup(
                position=pt,
                text=str(text),
                color=(int(color[0]), int(color[1]), int(color[2])),
                subtext=str(subtext),
                life=max(0.25, float(life)),
                rise_speed=float(rise_speed),
                scale_mult=float(scale_mult),
            )
        )

    def tracer(self, start, end, color: Color, life: float, width: float) -> None:
        self.tracers.append(
            Tracer(
                start=np.asarray(start, dtype=np.float32),
                end=np.asarray(end, dtype=np.float32),
                color=color,
                life=max(0.02, float(life)),
                width=max(0.004, float(width)),
            )
        )

    def impact(self, position, normal, color: Color) -> None:
        point = np.asarray(position, dtype=np.float32)
        surface = np.asarray(normal, dtype=np.float64)
        length = float(np.linalg.norm(surface))
        surface = surface / length if length > 1e-08 else np.array([0.0, 0.0, 1.0])
        self.flashes.append(Flash(point.copy(), color, 0.34, 0.16))
        self.pulses.append(Pulse(point.copy(), color, 0.05, 0.55, 0.18))
        for _ in range(14):
            direction = surface + _random_unit(self._rng) * 0.95
            direction = _unit(direction)
            speed = self._rng.uniform(1.8, 5.2)
            self.particles.append(
                Particle(
                    position=point.copy(),
                    velocity=(direction * speed).astype(np.float32),
                    color=color if self._rng.random() < 0.55 else _SPARK_COLOR,
                    size=self._rng.uniform(0.045, 0.1),
                    life=self._rng.uniform(0.22, 0.5),
                )
            )

    def miss(self, position, color: Color) -> None:
        point = np.asarray(position, dtype=np.float32)
        self.flashes.append(Flash(point.copy(), color, 0.16, 0.12))
        for _ in range(4):
            direction = _unit(_random_unit(self._rng) + np.array([0.0, 0.35, 0.0]))
            self.particles.append(
                Particle(
                    position=point.copy(),
                    velocity=(direction * self._rng.uniform(1.0, 2.6)).astype(
                        np.float32
                    ),
                    color=color,
                    size=self._rng.uniform(0.025, 0.055),
                    life=self._rng.uniform(0.14, 0.28),
                )
            )

    def spawn(self, position, color: Color, radius: float) -> None:
        point = np.asarray(position, dtype=np.float32)
        radius = max(0.1, float(radius))
        self.pulses.append(Pulse(point.copy(), color, radius * 0.3, radius * 3.2, 0.42))
        self.flashes.append(Flash(point.copy(), color, radius * 1.4, 0.22))

    def destruction(self, position, color: Color, radius: float) -> None:
        point = np.asarray(position, dtype=np.float32)
        radius = max(0.1, float(radius))
        self.flashes.append(Flash(point.copy(), (1.0, 1.0, 1.0), radius * 3.4, 0.28))
        self.pulses.append(Pulse(point.copy(), color, radius, radius * 5.5, 0.48))
        for _ in range(28):
            direction = _unit(_random_unit(self._rng))
            speed = self._rng.uniform(2.2, 7.5)
            self.particles.append(
                Particle(
                    position=point.copy(),
                    velocity=(direction * speed).astype(np.float32),
                    color=color if self._rng.random() < 0.6 else _SPARK_COLOR,
                    size=self._rng.uniform(0.05, 0.14),
                    life=self._rng.uniform(0.3, 0.7),
                )
            )


def _random_unit(rng: random.Random) -> np.ndarray:
    theta = rng.uniform(0.0, math.tau)
    z = rng.uniform(-1.0, 1.0)
    planar = math.sqrt(max(0.0, 1.0 - z * z))
    return np.array([planar * math.cos(theta), z, planar * math.sin(theta)])


def _unit(vector) -> np.ndarray:
    value = np.asarray(vector, dtype=np.float64)
    length = float(np.linalg.norm(value))
    if length <= 1e-08:
        return np.array([1.0, 0.0, 0.0])
    return value / length
