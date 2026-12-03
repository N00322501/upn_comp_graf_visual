from __future__ import annotations

from dataclasses import dataclass

from gameplay.session import MatchSummary


@dataclass(frozen=True)
class RankTier:
    tier: int
    key: str
    label: str
    color: tuple[int, int, int]
    min_rating: float
    min_accuracy: float
    tagline: str


RANK_TIERS: tuple[RankTier, ...] = (
    RankTier(0, "bronze", "BRONCE", (208, 134, 78), 0.0, 0.0, "EN CALENTAMIENTO"),
    RankTier(1, "silver", "PLATA", (194, 210, 230), 24.0, 35.0, "BUENA BASE DE TIRO"),
    RankTier(2, "gold", "ORO", (255, 208, 56), 42.0, 50.0, "PUNTERÍA SÓLIDA"),
    RankTier(3, "platinum", "PLATINO", (52, 232, 208), 60.0, 64.0, "CONTROL DESTACADO"),
    RankTier(4, "diamond", "DIAMANTE", (92, 186, 255), 76.0, 75.0, "NIVEL COMPETITIVO"),
    RankTier(5, "master", "MAESTRO", (236, 82, 255), 90.0, 85.0, "PRECISIÓN DE ÉLITE"),
)

# Target points-per-minute (PPM) representing a 100% score rating in each mode
_MODE_MASTER_PPM: dict[str, float] = {
    "precision": 18500.0,
    "reflex": 16500.0,
    "speed": 25000.0,
    "tracking": 2350.0,
}


@dataclass(frozen=True)
class RankEvaluation:
    tier: int
    key: str
    label: str
    color: tuple[int, int, int]
    rating: float
    effective_accuracy: float
    progress_to_next: float
    next_label: str
    tagline: str


def evaluate_rank(summary: MatchSummary) -> RankEvaluation:
    stats = summary.stats
    mode_key = (
        str(summary.mode.key).strip().lower()
        if summary.mode is not None and getattr(summary.mode, "key", "")
        else "precision"
    )
    duration = max(10.0, float(summary.duration or 60.0))
    ppm = max(0.0, float(stats.points)) * (60.0 / duration)
    master_ppm = _MODE_MASTER_PPM.get(mode_key, 18500.0)
    score_norm = min(108.0, (ppm / max(1.0, master_ppm)) * 100.0)

    if mode_key == "tracking":
        denom = max(1.0, float(summary.elapsed if summary.failed else duration))
        eff_acc = max(0.0, min(100.0, float(stats.tracking_time) / denom * 100.0))
    else:
        eff_acc = max(0.0, min(100.0, float(stats.accuracy)))

    if int(stats.points) <= 0 and eff_acc <= 0.0:
        rating = 0.0
    else:
        rating = max(0.0, min(100.0, score_norm * 0.65 + eff_acc * 0.35))

    chosen_idx = 0
    for idx, tier in enumerate(RANK_TIERS):
        if rating >= tier.min_rating and eff_acc >= tier.min_accuracy:
            chosen_idx = idx

    capped_by_defeat = False
    if bool(getattr(summary, "failed", False)) and chosen_idx > 2:
        chosen_idx = 2
        capped_by_defeat = True

    current = RANK_TIERS[chosen_idx]
    if chosen_idx >= len(RANK_TIERS) - 1:
        progress = 1.0
        next_lbl = ""
    else:
        nxt = RANK_TIERS[chosen_idx + 1]
        span = max(1.0, nxt.min_rating - current.min_rating)
        progress = max(0.0, min(0.99, (rating - current.min_rating) / span))
        next_lbl = nxt.label

    tagline = "LIMITADO POR DERROTA" if capped_by_defeat else current.tagline
    return RankEvaluation(
        tier=current.tier,
        key=current.key,
        label=current.label,
        color=current.color,
        rating=round(rating, 1),
        effective_accuracy=round(eff_acc, 1),
        progress_to_next=progress,
        next_label=next_lbl,
        tagline=tagline,
    )
