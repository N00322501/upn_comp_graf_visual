from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from config.defaults import OPTIONAL_OBJECTIVES

REWARD_GOLD = (1.0, 0.82, 0.18)
SHOCKWAVE_COLOR = (1.0, 0.55, 0.16)

COMBO_CLUSTER_STEP = 5
CLUSTER_BALL_COUNT = 6
CLUSTER_POINTS_PER_BALL = 120

FRENZY_DESTROY_GOAL = 8
FRENZY_DURATION = 7.0
FRENZY_RADIUS_MULT = 1.45
FRENZY_SCORE_MULT = 2.0

PRECISION_HITS_GOAL = 4
PRECISION_THRESHOLD = 0.58
FREEZE_DURATION = 5.0
FREEZE_BONUS_POINTS = 300

SHOCKWAVE_POINTS_STEP = 1200
SHOCKWAVE_DURATION = 6.0
SHOCKWAVE_BLAST_RADIUS = 4.6
SHOCKWAVE_BONUS_PER_EXTRA = 110


@dataclass(frozen=True)
class ObjectiveSpec:
    key: str
    label: str
    goal_desc: str
    reward_desc: str


OBJECTIVE_SPECS: dict[str, ObjectiveSpec] = {
    "none": ObjectiveSpec(
        key="none",
        label="NINGUNO",
        goal_desc="Sin objetivo opcional activo.",
        reward_desc="Partida estándar sin modificadores de recompensa.",
    ),
    "chain_cluster": ObjectiveSpec(
        key="chain_cluster",
        label="COMBO EXPLOSIVO",
        goal_desc=f"Alcanza rachas de Combo ×{COMBO_CLUSTER_STEP}",
        reward_desc=f"Aparecen {CLUSTER_BALL_COUNT} bolas doradas a la vez; dispara a una y explotan todas",
    ),
    "frenzy_double": ObjectiveSpec(
        key="frenzy_double",
        label="FRENESÍ GIGANTE",
        goal_desc=f"Destruye {FRENZY_DESTROY_GOAL} objetivos",
        reward_desc=f"{int(FRENZY_DURATION)} s de puntos ×2 y dianas +45% más grandes",
    ),
    "time_freeze": ObjectiveSpec(
        key="time_freeze",
        label="CRONO-PRECISIÓN",
        goal_desc=f"Logra {PRECISION_HITS_GOAL} impactos centrados (≥65%)",
        reward_desc=f"Congela reloj y dianas {int(FREEZE_DURATION)} s + {FREEZE_BONUS_POINTS} PTS (-1 error)",
    ),
    "shockwave_ammo": ObjectiveSpec(
        key="shockwave_ammo",
        label="ONDA EXPANSIVA",
        goal_desc=f"Acumula cada {SHOCKWAVE_POINTS_STEP} puntos",
        reward_desc=f"{int(SHOCKWAVE_DURATION)} s de cadencia rápida y disparos que detonan objetivos cercanos",
    ),
}


def normalize_objective(key: str | None) -> str:
    val = str(key or "none").strip().lower()
    return val if val in OPTIONAL_OBJECTIVES else "none"


def objective_spec(key: str | None) -> ObjectiveSpec:
    return OBJECTIVE_SPECS[normalize_objective(key)]


@dataclass(frozen=True)
class ObjectiveHudState:
    enabled: bool = False
    key: str = "none"
    label: str = "NINGUNO"
    status_text: str = ""
    reward_text: str = ""
    progress: float = 0.0
    buff_active: bool = False
    buff_remaining: float = 0.0
    completions: int = 0
    bonus_points: int = 0


class OptionalObjectiveController:
    def __init__(self, key: str = "none") -> None:
        self.key = normalize_objective(key)
        self.spec = objective_spec(self.key)
        self.completions = 0
        self.bonus_points = 0
        self._frenzy_remaining = 0.0
        self._freeze_remaining = 0.0
        self._shockwave_remaining = 0.0
        self._destroy_counter = 0
        self._precision_counter = 0
        self._next_points_milestone = SHOCKWAVE_POINTS_STEP
        self._last_combo_milestone = 0
        self._tracking_accum = 0.0
        self._banner_text = ""
        self._banner_timer = 0.0
        self._pending_shake: tuple[float, float] = (0.0, 0.0)

    @property
    def enabled(self) -> bool:
        return self.key != "none"

    @property
    def time_frozen(self) -> bool:
        return self._freeze_remaining > 0.0

    @property
    def score_multiplier(self) -> float:
        return FRENZY_SCORE_MULT if self._frenzy_remaining > 0.0 else 1.0

    @property
    def target_size_multiplier(self) -> float:
        return FRENZY_RADIUS_MULT if self._frenzy_remaining > 0.0 else 1.0

    @property
    def cooldown_multiplier(self) -> float:
        return 0.55 if self._shockwave_remaining > 0.0 else 1.0

    @property
    def shockwave_active(self) -> bool:
        return self._shockwave_remaining > 0.0

    def pop_banner(self) -> str:
        text = self._banner_text
        self._banner_text = ""
        return text

    def pop_shake(self) -> tuple[float, float]:
        shake = self._pending_shake
        self._pending_shake = (0.0, 0.0)
        return shake

    def _trigger_shake(self, intensity: float, duration: float) -> None:
        if intensity > self._pending_shake[0]:
            self._pending_shake = (float(intensity), float(duration))

    def reset(self, key: str | None = None) -> None:
        if key is not None:
            self.key = normalize_objective(key)
            self.spec = objective_spec(self.key)
        self.completions = 0
        self.bonus_points = 0
        self._frenzy_remaining = 0.0
        self._freeze_remaining = 0.0
        self._shockwave_remaining = 0.0
        self._destroy_counter = 0
        self._precision_counter = 0
        self._next_points_milestone = SHOCKWAVE_POINTS_STEP
        self._last_combo_milestone = 0
        self._tracking_accum = 0.0
        self._banner_text = ""
        self._banner_timer = 0.0
        self._pending_shake = (0.0, 0.0)
        self._pending_shake: tuple[float, float] = (0.0, 0.0)

    def update(self, dt: float, targets_manager) -> None:
        if not self.enabled:
            return
        step = max(0.0, float(dt))
        was_frenzy = self._frenzy_remaining > 0.0
        self._frenzy_remaining = max(0.0, self._frenzy_remaining - step)
        self._freeze_remaining = max(0.0, self._freeze_remaining - step)
        self._shockwave_remaining = max(0.0, self._shockwave_remaining - step)
        self._banner_timer = max(0.0, self._banner_timer - step)
        size_mult = self.target_size_multiplier
        if was_frenzy or size_mult > 1.0:
            for target in targets_manager.targets:
                if not target.is_reward:
                    target.size_boost = size_mult

    def on_shot(
        self,
        report,
        hit_target,
        eye: Sequence[float],
        targets_manager,
        session,
        effects,
    ) -> list[str]:
        sounds: list[str] = []
        if not self.enabled or not bool(getattr(report, "fired", False)):
            return sounds
        if not bool(getattr(report, "hit", False)):
            self._last_combo_milestone = 0
            return sounds

        # 1) Check if the player hit a chain-explosion reward sphere!
        cluster_id = int(getattr(hit_target, "reward_cluster_id", 0) or 0)
        if cluster_id > 0:
            origin_pos = np.asarray(
                getattr(hit_target, "position", eye), dtype=np.float64
            )
            extra = targets_manager.detonate_cluster(
                cluster_id, origin_pos, effects, exclude_id=int(getattr(hit_target, "id", 0))
            )
            total_balls = 1 + extra
            pts = round(total_balls * CLUSTER_POINTS_PER_BALL * self.score_multiplier)
            awarded = session.award_bonus(pts)
            session.stats.destroyed += extra
            self.bonus_points += awarded
            self._banner_text = f"¡EXPLOSIÓN EN CADENA! ×{total_balls} BOLAS  +{awarded} PTS"
            self._banner_timer = 2.4
            self._trigger_shake(1.0, 0.36)
            if effects is not None:
                effects.popup(
                    origin_pos + np.array([0.0, 0.35, 0.0]),
                    f"+{awarded} EXPLOSIÓN",
                    color=(255, 208, 56),
                    subtext=f"×{total_balls} EN CADENA",
                    life=1.35,
                    rise_speed=1.55,
                    scale_mult=1.42,
                )
            sounds.append("destroy")
            sounds.append("record")

        # 2) If Shockwave Overdrive buff is active, detonate nearby normal targets!
        if self.shockwave_active and hit_target is not None and cluster_id == 0:
            origin_pos = np.asarray(hit_target.position, dtype=np.float64)
            blasted = targets_manager.detonate_nearby(
                origin_pos,
                SHOCKWAVE_BLAST_RADIUS,
                effects,
                exclude_id=int(getattr(hit_target, "id", 0)),
            )
            if blasted > 0:
                pts = round(blasted * SHOCKWAVE_BONUS_PER_EXTRA * self.score_multiplier)
                awarded = session.award_bonus(pts)
                session.stats.destroyed += blasted
                self.bonus_points += awarded
                self._trigger_shake(0.72, 0.24)
                if effects is not None:
                    effects.popup(
                        origin_pos + np.array([0.0, 0.32, 0.0]),
                        f"+{awarded} EXPLOSIÓN",
                        color=(255, 168, 56),
                        subtext=f"ONDA ×{blasted}",
                        life=1.18,
                        rise_speed=1.45,
                        scale_mult=1.28,
                    )
                sounds.append("destroy")

        # 3) Check objective completion conditions
        if self.key == "chain_cluster":
            combo = int(session.stats.combo)
            if (
                combo >= COMBO_CLUSTER_STEP
                and combo % COMBO_CLUSTER_STEP == 0
                and combo != self._last_combo_milestone
            ):
                self._last_combo_milestone = combo
                spawned = targets_manager.spawn_reward_cluster(
                    eye, count=CLUSTER_BALL_COUNT, effects=effects
                )
                if spawned > 0:
                    self.completions += 1
                    self._banner_text = (
                        f"¡OBJETIVO CUMPLIDO! {spawned} BOLAS EXPLOSIVAS — ¡DISPARA A UNA!"
                    )
                    self._banner_timer = 2.6
                    sounds.append("spawn")

        elif self.key == "frenzy_double" and self._frenzy_remaining <= 0.0:
            if bool(getattr(report, "destroyed", False)) and cluster_id == 0:
                self._destroy_counter += 1
                if self._destroy_counter >= FRENZY_DESTROY_GOAL:
                    self._destroy_counter = 0
                    self._frenzy_remaining = FRENZY_DURATION
                    self.completions += 1
                    for target in targets_manager.targets:
                        if not target.is_reward:
                            target.size_boost = FRENZY_RADIUS_MULT
                    self._banner_text = "¡RECOMPENSA! FRENESÍ PUNTOS ×2 + MEGA DIANAS"
                    self._banner_timer = 2.6
                    sounds.append("record")

        elif self.key == "time_freeze" and self._freeze_remaining <= 0.0:
            if float(getattr(report, "precision", 0.0)) >= PRECISION_THRESHOLD:
                self._precision_counter += 1
                if self._precision_counter >= PRECISION_HITS_GOAL:
                    self._precision_counter = 0
                    self._activate_freeze(session, sounds)

        elif self.key == "shockwave_ammo":
            self._check_points_milestone(session, sounds)

        return sounds

    def on_tracking_step(
        self,
        dt: float,
        locked_target,
        eye: Sequence[float],
        targets_manager,
        session,
        effects,
    ) -> list[str]:
        sounds: list[str] = []
        if not self.enabled or locked_target is None:
            return sounds

        # In TrackingMode (no weapon), touching a golden cluster ball detonates all of them!
        cluster_id = int(getattr(locked_target, "reward_cluster_id", 0) or 0)
        if cluster_id > 0:
            origin_pos = np.asarray(locked_target.position, dtype=np.float64)
            locked_target.destroy()
            targets_manager.register_destruction()
            extra = targets_manager.detonate_cluster(
                cluster_id, origin_pos, effects, exclude_id=int(locked_target.id)
            )
            total_balls = 1 + extra
            pts = round(total_balls * CLUSTER_POINTS_PER_BALL * self.score_multiplier)
            awarded = session.award_bonus(pts)
            session.stats.destroyed += total_balls
            self.bonus_points += awarded
            self._banner_text = f"¡EXPLOSIÓN EN CADENA! ×{total_balls} BOLAS  +{awarded} PTS"
            self._banner_timer = 2.4
            self._trigger_shake(1.0, 0.36)
            if effects is not None:
                effects.popup(
                    origin_pos + np.array([0.0, 0.35, 0.0]),
                    f"+{awarded} EXPLOSIÓN",
                    color=(255, 208, 56),
                    subtext=f"×{total_balls} EN CADENA",
                    life=1.35,
                    rise_speed=1.55,
                    scale_mult=1.42,
                )
            sounds.extend(("destroy", "record"))
            return sounds

        self._tracking_accum += max(0.0, float(dt))
        if self.key == "chain_cluster" and self._tracking_accum >= 4.5:
            self._tracking_accum = 0.0
            spawned = targets_manager.spawn_reward_cluster(
                eye, count=CLUSTER_BALL_COUNT, effects=effects
            )
            if spawned > 0:
                self.completions += 1
                self._banner_text = (
                    f"¡OBJETIVO CUMPLIDO! {spawned} BOLAS EXPLOSIVAS — ¡APUNTA A UNA!"
                )
                self._banner_timer = 2.6
                sounds.append("spawn")
        elif (
            self.key == "frenzy_double"
            and self._frenzy_remaining <= 0.0
            and self._tracking_accum >= 5.0
        ):
            self._tracking_accum = 0.0
            self._frenzy_remaining = FRENZY_DURATION
            self.completions += 1
            for target in targets_manager.targets:
                if not target.is_reward:
                    target.size_boost = FRENZY_RADIUS_MULT
            self._banner_text = "¡RECOMPENSA! FRENESÍ PUNTOS ×2 + MEGA DIANAS"
            self._banner_timer = 2.6
            sounds.append("record")
        elif (
            self.key == "time_freeze"
            and self._freeze_remaining <= 0.0
            and self._tracking_accum >= 5.0
        ):
            self._tracking_accum = 0.0
            self._activate_freeze(session, sounds)
        elif self.key == "shockwave_ammo":
            self._check_points_milestone(session, sounds)

        return sounds

    def _activate_freeze(self, session, sounds: list[str]) -> None:
        self._freeze_remaining = FREEZE_DURATION
        self.completions += 1
        awarded = session.award_bonus(
            round(FREEZE_BONUS_POINTS * self.score_multiplier)
        )
        self.bonus_points += awarded
        forgiven = session.forgive_error()
        extra_msg = " · -1 ERROR" if forgiven else ""
        self._banner_text = (
            f"¡RECOMPENSA! TIEMPO CONGELADO {int(FREEZE_DURATION)} s  +{awarded} PTS{extra_msg}"
        )
        self._banner_timer = 2.6
        sounds.append("record")

    def _check_points_milestone(self, session, sounds: list[str]) -> None:
        if session.stats.points >= self._next_points_milestone:
            while self._next_points_milestone <= session.stats.points:
                self._next_points_milestone += SHOCKWAVE_POINTS_STEP
            self._shockwave_remaining = SHOCKWAVE_DURATION
            self.completions += 1
            self._trigger_shake(0.85, 0.32)
            self._banner_text = (
                f"¡RECOMPENSA! ONDA EXPANSIVA ACTIVA ({int(SHOCKWAVE_DURATION)} s)"
            )
            self._banner_timer = 2.6
            sounds.append("record")

    def hud_state(self, session, targets_manager) -> ObjectiveHudState:
        if not self.enabled:
            return ObjectiveHudState(enabled=False)

        if self._frenzy_remaining > 0.0:
            return ObjectiveHudState(
                enabled=True,
                key=self.key,
                label=self.spec.label,
                status_text=f"¡ACTIVO! PUNTOS ×2 + MEGA DIANAS ({self._frenzy_remaining:.1f} s)",
                reward_text=self.spec.reward_desc,
                progress=self._frenzy_remaining / FRENZY_DURATION,
                buff_active=True,
                buff_remaining=self._frenzy_remaining,
                completions=self.completions,
                bonus_points=self.bonus_points,
            )
        if self._freeze_remaining > 0.0:
            return ObjectiveHudState(
                enabled=True,
                key=self.key,
                label=self.spec.label,
                status_text=f"¡ACTIVO! TIEMPO CONGELADO ({self._freeze_remaining:.1f} s)",
                reward_text=self.spec.reward_desc,
                progress=self._freeze_remaining / FREEZE_DURATION,
                buff_active=True,
                buff_remaining=self._freeze_remaining,
                completions=self.completions,
                bonus_points=self.bonus_points,
            )
        if self._shockwave_remaining > 0.0:
            return ObjectiveHudState(
                enabled=True,
                key=self.key,
                label=self.spec.label,
                status_text=f"¡ACTIVO! DISPARO EXPLOSIVO ({self._shockwave_remaining:.1f} s)",
                reward_text=self.spec.reward_desc,
                progress=self._shockwave_remaining / SHOCKWAVE_DURATION,
                buff_active=True,
                buff_remaining=self._shockwave_remaining,
                completions=self.completions,
                bonus_points=self.bonus_points,
            )

        active_reward_balls = sum(
            1 for t in targets_manager.targets if t.active and t.is_reward
        )
        if self.key == "chain_cluster" and active_reward_balls > 0:
            return ObjectiveHudState(
                enabled=True,
                key=self.key,
                label=self.spec.label,
                status_text=f"¡DISPARA A UNA BOLA DORADA! ({active_reward_balls} ACTIVAS)",
                reward_text=self.spec.reward_desc,
                progress=1.0,
                buff_active=True,
                completions=self.completions,
                bonus_points=self.bonus_points,
            )

        if self.key == "chain_cluster":
            combo = int(session.stats.combo)
            in_cycle = combo % COMBO_CLUSTER_STEP
            status = f"COMBO {in_cycle} / {COMBO_CLUSTER_STEP}  →  {CLUSTER_BALL_COUNT} BOLAS EXPLOSIVAS"
            prog = in_cycle / COMBO_CLUSTER_STEP
        elif self.key == "frenzy_double":
            status = f"BAJAS {self._destroy_counter} / {FRENZY_DESTROY_GOAL}  →  FRENESÍ ×2"
            prog = self._destroy_counter / FRENZY_DESTROY_GOAL
        elif self.key == "time_freeze":
            status = f"CENTROS {self._precision_counter} / {PRECISION_HITS_GOAL}  →  CONGELAR 5 S"
            prog = self._precision_counter / PRECISION_HITS_GOAL
        else:
            prev_base = self._next_points_milestone - SHOCKWAVE_POINTS_STEP
            cur = max(0, int(session.stats.points) - prev_base)
            status = f"PUNTOS {int(session.stats.points)} / {self._next_points_milestone}  →  ONDA"
            prog = min(1.0, cur / max(1, SHOCKWAVE_POINTS_STEP))

        return ObjectiveHudState(
            enabled=True,
            key=self.key,
            label=self.spec.label,
            status_text=status,
            reward_text=self.spec.reward_desc,
            progress=max(0.0, min(1.0, prog)),
            buff_active=False,
            completions=self.completions,
            bonus_points=self.bonus_points,
        )
