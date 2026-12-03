from __future__ import annotations

import json
import logging
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config.defaults import GALLERY_DB_PATH, RECORDS_PATH

log = logging.getLogger(__name__)
SCHEMA_VERSION = 1
GENERAL_KEY = "general"
DIFFICULTY_LABELS = {
    "easy": "FÁCIL",
    "normal": "NORMAL",
    "hard": "DIFÍCIL",
    "custom": "PERSONALIZADA",
}
_DIFFICULTY_ORDER = ("easy", "normal", "hard", "custom")
_SCHEMA = "\nCREATE TABLE IF NOT EXISTS meta (\n    key TEXT PRIMARY KEY,\n    value TEXT NOT NULL\n);\n\nCREATE TABLE IF NOT EXISTS runs (\n    id INTEGER PRIMARY KEY AUTOINCREMENT,\n    run_uid TEXT NOT NULL UNIQUE,\n    mode_key TEXT NOT NULL,\n    mode_label TEXT NOT NULL,\n    difficulty_key TEXT NOT NULL,\n    difficulty_label TEXT NOT NULL,\n    points INTEGER NOT NULL,\n    accuracy REAL NOT NULL,\n    shots INTEGER NOT NULL,\n    hits INTEGER NOT NULL,\n    misses INTEGER NOT NULL,\n    max_combo INTEGER NOT NULL,\n    reaction REAL NOT NULL,\n    duration REAL NOT NULL,\n    escaped INTEGER NOT NULL DEFAULT 0,\n    legacy_plays INTEGER NOT NULL DEFAULT 1,\n    created_at TEXT NOT NULL\n);\n\nCREATE INDEX IF NOT EXISTS idx_runs_created ON runs(created_at);\nCREATE INDEX IF NOT EXISTS idx_runs_mode ON runs(mode_key, difficulty_key);\n\nCREATE TABLE IF NOT EXISTS records (\n    mode_key TEXT NOT NULL,\n    difficulty_key TEXT NOT NULL,\n    label TEXT NOT NULL,\n    difficulty_label TEXT NOT NULL,\n    plays INTEGER NOT NULL,\n    best_points INTEGER NOT NULL,\n    best_accuracy REAL NOT NULL,\n    best_combo INTEGER NOT NULL,\n    best_reaction REAL NOT NULL,\n    last_points INTEGER NOT NULL,\n    last_accuracy REAL NOT NULL,\n    last_combo INTEGER NOT NULL,\n    last_duration REAL NOT NULL,\n    last_played TEXT NOT NULL,\n    PRIMARY KEY (mode_key, difficulty_key)\n);\n"
_UPSERT_RECORD = "\nINSERT INTO records (\n    mode_key, difficulty_key, label, difficulty_label, plays,\n    best_points, best_accuracy, best_combo, best_reaction,\n    last_points, last_accuracy, last_combo, last_duration, last_played\n) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)\nON CONFLICT(mode_key, difficulty_key) DO UPDATE SET\n    label = excluded.label,\n    difficulty_label = excluded.difficulty_label,\n    plays = records.plays + excluded.plays,\n    best_points = MAX(records.best_points, excluded.best_points),\n    best_accuracy = MAX(records.best_accuracy, excluded.best_accuracy),\n    best_combo = MAX(records.best_combo, excluded.best_combo),\n    best_reaction = CASE\n        WHEN excluded.best_reaction <= 0.0 THEN records.best_reaction\n        WHEN records.best_reaction <= 0.0 THEN excluded.best_reaction\n        ELSE MIN(records.best_reaction, excluded.best_reaction)\n    END,\n    last_points = excluded.last_points,\n    last_accuracy = excluded.last_accuracy,\n    last_combo = excluded.last_combo,\n    last_duration = excluded.last_duration,\n    last_played = excluded.last_played\n"


@dataclass
class ModeRecord:
    key: str = ""
    label: str = ""
    difficulty_key: str = "normal"
    difficulty_label: str = "NORMAL"
    plays: int = 0
    best_points: int = 0
    best_accuracy: float = 0.0
    best_combo: int = 0
    best_reaction: float = 0.0
    last_points: int = 0
    last_accuracy: float = 0.0
    last_combo: int = 0
    last_duration: float = 0.0
    last_played: str = ""


@dataclass(frozen=True)
class RecordUpdate:
    key: str
    label: str
    is_new_record: bool
    previous_best: int
    best_points: int
    plays: int
    difficulty_key: str = "normal"
    difficulty_label: str = "NORMAL"
    is_new_accuracy: bool = False
    is_new_combo: bool = False
    is_new_reaction: bool = False
    duplicate: bool = False
    best_accuracy: float = 0.0
    best_combo: int = 0
    best_reaction: float = 0.0


@dataclass(frozen=True)
class RunEntry:
    run_id: str
    mode_key: str
    mode_label: str
    difficulty_key: str
    difficulty_label: str
    points: int
    accuracy: float
    shots: int
    hits: int
    misses: int
    max_combo: int
    reaction: float
    duration: float
    escaped: int
    legacy_plays: int
    created_at: str

    @property
    def weight(self) -> int:
        return max(1, int(self.legacy_plays))


@dataclass(frozen=True)
class GeneralStats:
    total_matches: int = 0
    total_time: float = 0.0
    total_shots: int = 0
    total_hits: int = 0
    average_accuracy: float = 0.0
    best_score: int = 0
    favorite_mode: str = ""
    favorite_mode_label: str = ""
    total_runs: int = 0


class RecordStore:
    def __init__(
        self, path: Path = GALLERY_DB_PATH, legacy_path: Path = RECORDS_PATH
    ) -> None:
        self.path = Path(path)
        self.legacy_path = Path(legacy_path)
        self.available = False
        self.last_error = ""
        self._connection: sqlite3.Connection | None = None
        self._records: dict[tuple[str, str], ModeRecord] = {}
        self._runs: list[RunEntry] = []
        self._run_ids: set[str] = set()
        self._open()
        if self._connection is not None:
            self._load_cache()
            self._migrate_legacy()

    def _connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(str(self.path), timeout=3.0)
        try:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA busy_timeout = 3000")
            connection.execute("PRAGMA foreign_keys = ON")
            try:
                connection.execute("PRAGMA journal_mode = WAL")
            except sqlite3.DatabaseError:
                pass
            connection.executescript(_SCHEMA)
            connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            connection.commit()
            return connection
        except BaseException:
            try:
                connection.close()
            except sqlite3.Error:
                pass
            raise

    def _open(self) -> None:
        for attempt in (0, 1):
            try:
                self._connection = self._connect()
                self.available = True
                self.last_error = ""
                return
            except (sqlite3.Error, OSError) as exc:
                self.last_error = str(exc)
                self._close_connection()
                if attempt == 0 and _looks_corrupt(exc) and self.path.exists():
                    self._backup_corrupt()
        self._connection = None
        self.available = False
        log.warning(
            "Sin persistencia SQLite en %s (%s); usando caché en memoria",
            self.path,
            self.last_error,
        )

    def _backup_corrupt(self) -> None:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        backup = self.path.with_name(f"{self.path.name}.corrupt-{stamp}.bak")
        try:
            self.path.replace(backup)
            log.warning("Base de datos corrupta respaldada en %s", backup)
            for suffix in ("-wal", "-shm"):
                sidecar = self.path.with_name(self.path.name + suffix)
                if sidecar.exists():
                    try:
                        sidecar.replace(backup.with_name(backup.name + suffix))
                    except OSError:
                        pass
        except OSError as exc:
            log.warning("No se pudo respaldar base corrupta: %s", exc)

    def _close_connection(self) -> None:
        if self._connection is not None:
            try:
                self._connection.close()
            except sqlite3.Error:
                pass
            self._connection = None

    def close(self) -> None:
        self._close_connection()
        self.available = False

    def _load_cache(self) -> None:
        self._records.clear()
        self._runs.clear()
        self._run_ids.clear()
        if self._connection is None:
            return
        try:
            for row in self._connection.execute("SELECT * FROM records").fetchall():
                rec = _record_from_row(row)
                self._records[rec.key, rec.difficulty_key] = rec
            for row in self._connection.execute(
                "SELECT * FROM runs ORDER BY id"
            ).fetchall():
                run = _run_from_row(row)
                self._runs.append(run)
                self._run_ids.add(run.run_id)
        except sqlite3.Error as exc:
            self.last_error = str(exc)
            log.warning("No se pudo leer la caché de SQLite: %s", exc)

    def _migrate_legacy(self) -> None:
        if (
            not self._connection
            or not self.legacy_path.exists()
            or self._meta("json_migrated") == "1"
        ):
            return
        try:
            with self.legacy_path.open("r", encoding="utf-8") as f:
                data = json.load(f)
            modes = data.get("modes", {}) if isinstance(data, dict) else {}
            with self._connection:
                for key, val in modes.items():
                    if not isinstance(val, dict):
                        continue
                    rec = _legacy_record(str(key), val)
                    plays = max(1, int(val.get("plays", 0) or 0))
                    if rec.best_points <= 0 and plays <= 0:
                        continue
                    self._connection.execute(
                        "\n                        INSERT OR IGNORE INTO runs (\n                            run_uid, mode_key, mode_label, difficulty_key,\n                            difficulty_label, points, accuracy, shots, hits,\n                            misses, max_combo, reaction, duration, escaped,\n                            legacy_plays, created_at\n                        ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, 0, 0, ?, ?, ?, 0, ?, ?)\n                        ",
                        (
                            f"legacy:{rec.key}:{rec.difficulty_key}",
                            rec.key,
                            rec.label,
                            rec.difficulty_key,
                            rec.difficulty_label,
                            rec.best_points,
                            rec.best_accuracy,
                            rec.best_combo,
                            rec.best_reaction,
                            rec.last_duration,
                            plays,
                            rec.last_played or _utc_now(),
                        ),
                    )
                    self._connection.execute(_UPSERT_RECORD, _record_params(rec, plays))
                self._connection.execute(
                    "INSERT OR REPLACE INTO meta(key, value) VALUES('json_migrated', '1')"
                )
            self._load_cache()
            log.info("Migración legacy completada desde %s", self.legacy_path.name)
        except Exception as exc:
            self.last_error = str(exc)
            log.warning("Error al migrar records.json: %s", exc)

    def _meta(self, key: str) -> str:
        if self._connection is None:
            return ""
        try:
            row = self._connection.execute(
                "SELECT value FROM meta WHERE key = ?", (str(key),)
            ).fetchone()
            return str(row["value"]) if row is not None else ""
        except sqlite3.Error:
            return ""

    def for_mode(
        self, key: str, difficulty_key: str | None = None
    ) -> ModeRecord | None:
        normalized = _normalize_mode(key)
        if difficulty_key is None:
            return self._best_for_mode(normalized)
        return self._records.get((normalized, _normalize_difficulty(difficulty_key)))

    def best_points(self, key: str, difficulty_key: str | None = None) -> int:
        record = self.for_mode(key, difficulty_key)
        return int(record.best_points) if record is not None else 0

    def records_for_mode(self, key: str) -> list[ModeRecord]:
        normalized = _normalize_mode(key)
        records = [r for (mkey, _), r in self._records.items() if mkey == normalized]
        return sorted(records, key=lambda item: _difficulty_sort(item.difficulty_key))

    def all_entries(self) -> list[ModeRecord]:
        return sorted(
            self._records.values(),
            key=lambda item: (item.key, _difficulty_sort(item.difficulty_key)),
        )

    def all_records(self) -> dict[str, ModeRecord]:
        best: dict[str, ModeRecord] = {}
        for record in self._records.values():
            cur = best.get(record.key)
            if cur is None or _better(record, cur):
                best[record.key] = record
        return best

    def total_plays(self) -> int:
        return sum((max(0, int(record.plays)) for record in self._records.values()))

    def best_overall(self) -> tuple[ModeRecord | None, int]:
        best: ModeRecord | None = None
        for record in self._records.values():
            if record.key != GENERAL_KEY and (best is None or _better(record, best)):
                best = record
        return (best, int(best.best_points) if best is not None else 0)

    def general_stats(self) -> GeneralStats:
        runs = self._runs
        total_matches = sum((run.weight for run in runs))
        total_time = sum((run.duration * run.weight for run in runs))
        total_shots = sum((run.shots * run.weight for run in runs))
        total_hits = sum((run.hits * run.weight for run in runs))
        if total_shots > 0:
            average_accuracy = total_hits / total_shots * 100.0
        else:
            weighted = [(r.accuracy, r.weight) for r in runs if r.accuracy > 0.0]
            w_sum = sum((w for _, w in weighted))
            average_accuracy = (
                sum((acc * w for acc, w in weighted)) / w_sum if w_sum > 0 else 0.0
            )
        best_score = max((r.points for r in runs), default=0)
        if best_score <= 0:
            best_score = max((r.best_points for r in self._records.values()), default=0)
        counts: dict[str, int] = {}
        labels: dict[str, str] = {}
        for run in runs:
            counts[run.mode_key] = counts.get(run.mode_key, 0) + run.weight
            labels.setdefault(run.mode_key, run.mode_label)
        favorite_mode = max(counts, key=counts.get) if counts else ""
        return GeneralStats(
            total_matches=int(total_matches),
            total_time=float(total_time),
            total_shots=int(total_shots),
            total_hits=int(total_hits),
            average_accuracy=float(average_accuracy),
            best_score=int(best_score),
            favorite_mode=favorite_mode,
            favorite_mode_label=labels.get(favorite_mode, ""),
            total_runs=len(runs),
        )

    def recent_runs(self, limit: int = 5) -> list[RunEntry]:
        count = max(0, int(limit))
        return list(reversed(self._runs[-count:])) if count > 0 else []

    def score_evolution(self, limit: int = 24) -> list[RunEntry]:
        count = max(0, int(limit))
        return list(self._runs[-count:]) if count > 0 else []

    def history_for(
        self, mode_key: str, difficulty_key: str, limit: int = 8
    ) -> list[RunEntry]:
        count = max(0, int(limit))
        if count <= 0:
            return []
        key = _normalize_mode(mode_key)
        dkey = _normalize_difficulty(difficulty_key)
        runs = [r for r in self._runs if r.mode_key == key and r.difficulty_key == dkey]
        return list(reversed(runs[-count:]))

    def record_match(
        self,
        mode_key: str,
        mode_label: str,
        points: int,
        accuracy: float,
        max_combo: int,
        reaction: float = 0.0,
        duration: float = 0.0,
        difficulty: str = "",
        *,
        shots: int = 0,
        hits: int = 0,
        misses: int = 0,
        escaped: int = 0,
        difficulty_key: str = "",
        run_id: str | None = None,
    ) -> RecordUpdate:
        key = _normalize_mode(mode_key)
        label = str(mode_label or key.upper())[:48]
        dkey = _normalize_difficulty(
            difficulty_key or _difficulty_key_from_label(difficulty)
        )
        dlabel = str(difficulty or DIFFICULTY_LABELS.get(dkey, dkey.upper()))[:32]
        safe_points = max(0, int(points))
        safe_accuracy = round(_clamp(accuracy, 0.0, 100.0), 2)
        safe_combo = max(0, int(max_combo))
        safe_reaction = round(max(0.0, float(reaction)), 4)
        safe_duration = round(max(0.0, float(duration)), 1)
        safe_shots = max(0, int(shots))
        safe_hits = max(0, min(safe_shots, int(hits)))
        safe_misses = max(0, int(misses))
        safe_escaped = max(0, int(escaped))
        identifier = str(run_id or uuid.uuid4().hex)
        current = self._records.get((key, dkey))
        if identifier in self._run_ids:
            return _duplicate_update(key, label, dkey, dlabel, current)
        prev_pts = int(current.best_points) if current else 0
        is_new_rec = current is None or current.plays <= 0 or safe_points > prev_pts
        is_new_acc = current is None or safe_accuracy > float(current.best_accuracy)
        is_new_cmb = current is None or safe_combo > int(current.best_combo)
        is_new_rxn = bool(
            safe_reaction > 0.0
            and (
                current is None
                or float(current.best_reaction) <= 0.0
                or safe_reaction < float(current.best_reaction)
            )
        )
        now = _utc_now()
        record = ModeRecord(
            key=key,
            label=label,
            difficulty_key=dkey,
            difficulty_label=dlabel,
            plays=(int(current.plays) if current else 0) + 1,
            best_points=max(prev_pts, safe_points),
            best_accuracy=max(
                float(current.best_accuracy) if current else 0.0, safe_accuracy
            ),
            best_combo=max(int(current.best_combo) if current else 0, safe_combo),
            best_reaction=_best_reaction(current, safe_reaction),
            last_points=safe_points,
            last_accuracy=safe_accuracy,
            last_combo=safe_combo,
            last_duration=safe_duration,
            last_played=now,
        )
        run = RunEntry(
            run_id=identifier,
            mode_key=key,
            mode_label=label,
            difficulty_key=dkey,
            difficulty_label=dlabel,
            points=safe_points,
            accuracy=safe_accuracy,
            shots=safe_shots,
            hits=safe_hits,
            misses=safe_misses,
            max_combo=safe_combo,
            reaction=safe_reaction,
            duration=safe_duration,
            escaped=safe_escaped,
            legacy_plays=1,
            created_at=now,
        )
        self._records[key, dkey] = record
        self._runs.append(run)
        self._run_ids.add(identifier)
        self._persist_run(run, record)
        return RecordUpdate(
            key=key,
            label=label,
            is_new_record=is_new_rec,
            previous_best=prev_pts,
            best_points=int(record.best_points),
            plays=int(record.plays),
            difficulty_key=dkey,
            difficulty_label=dlabel,
            is_new_accuracy=is_new_acc,
            is_new_combo=is_new_cmb,
            is_new_reaction=is_new_rxn,
            duplicate=False,
            best_accuracy=float(record.best_accuracy),
            best_combo=int(record.best_combo),
            best_reaction=float(record.best_reaction),
        )

    def _persist_run(self, run: RunEntry, record: ModeRecord) -> bool:
        if self._connection is None:
            return False
        try:
            with self._connection:
                self._connection.execute(
                    "\n                    INSERT INTO runs (\n                        run_uid, mode_key, mode_label, difficulty_key,\n                        difficulty_label, points, accuracy, shots, hits,\n                        misses, max_combo, reaction, duration, escaped,\n                        legacy_plays, created_at\n                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)\n                    ",
                    (
                        run.run_id,
                        run.mode_key,
                        run.mode_label,
                        run.difficulty_key,
                        run.difficulty_label,
                        run.points,
                        run.accuracy,
                        run.shots,
                        run.hits,
                        run.misses,
                        run.max_combo,
                        run.reaction,
                        run.duration,
                        run.escaped,
                        run.legacy_plays,
                        run.created_at,
                    ),
                )
                self._connection.execute(
                    _UPSERT_RECORD, _record_params(record, run.legacy_plays)
                )
            return True
        except sqlite3.Error as exc:
            self.last_error = str(exc)
            log.warning("Error al guardar partida en SQLite: %s", exc)
            return False

    def _best_for_mode(self, key: str) -> ModeRecord | None:
        best: ModeRecord | None = None
        for (mkey, _), rec in self._records.items():
            if mkey == key and (best is None or _better(rec, best)):
                best = rec
        return best


def _better(candidate: ModeRecord, current: ModeRecord) -> bool:
    return (
        int(candidate.best_points),
        float(candidate.best_accuracy),
        int(candidate.plays),
    ) > (int(current.best_points), float(current.best_accuracy), int(current.plays))


def _best_reaction(current: ModeRecord | None, value: float) -> float:
    if value <= 0.0:
        return float(current.best_reaction) if current else 0.0
    if current is None or float(current.best_reaction) <= 0.0:
        return value
    return min(float(current.best_reaction), value)


def _duplicate_update(
    key: str,
    label: str,
    difficulty_key: str,
    difficulty_label: str,
    current: ModeRecord | None,
) -> RecordUpdate:
    pts = int(current.best_points) if current else 0
    return RecordUpdate(
        key=key,
        label=label,
        is_new_record=False,
        previous_best=pts,
        best_points=pts,
        plays=int(current.plays) if current else 0,
        difficulty_key=difficulty_key,
        difficulty_label=difficulty_label,
        duplicate=True,
        best_accuracy=float(current.best_accuracy) if current else 0.0,
        best_combo=int(current.best_combo) if current else 0,
        best_reaction=float(current.best_reaction) if current else 0.0,
    )


def _record_params(record: ModeRecord, plays_delta: int) -> tuple[Any, ...]:
    return (
        record.key,
        record.difficulty_key,
        record.label,
        record.difficulty_label,
        max(1, int(plays_delta)),
        int(record.best_points),
        float(record.best_accuracy),
        int(record.best_combo),
        float(record.best_reaction),
        int(record.last_points),
        float(record.last_accuracy),
        int(record.last_combo),
        float(record.last_duration),
        record.last_played,
    )


def _record_from_row(row: sqlite3.Row) -> ModeRecord:
    d = dict(row)
    return ModeRecord(
        key=_normalize_mode(d.get("mode_key")),
        label=str(d.get("label") or "")[:48],
        difficulty_key=_normalize_difficulty(d.get("difficulty_key")),
        difficulty_label=str(d.get("difficulty_label") or "")[:32],
        plays=int(d.get("plays", 0)),
        best_points=int(d.get("best_points", 0)),
        best_accuracy=round(float(d.get("best_accuracy", 0.0)), 2),
        best_combo=int(d.get("best_combo", 0)),
        best_reaction=round(float(d.get("best_reaction", 0.0)), 4),
        last_points=int(d.get("last_points", 0)),
        last_accuracy=round(float(d.get("last_accuracy", 0.0)), 2),
        last_combo=int(d.get("last_combo", 0)),
        last_duration=round(float(d.get("last_duration", 0.0)), 1),
        last_played=str(d.get("last_played") or "")[:64],
    )


def _run_from_row(row: sqlite3.Row) -> RunEntry:
    d = dict(row)
    return RunEntry(
        run_id=str(d["run_uid"]),
        mode_key=_normalize_mode(d.get("mode_key")),
        mode_label=str(d.get("mode_label") or "")[:48],
        difficulty_key=_normalize_difficulty(d.get("difficulty_key")),
        difficulty_label=str(d.get("difficulty_label") or "")[:32],
        points=int(d.get("points", 0)),
        accuracy=round(float(d.get("accuracy", 0.0)), 2),
        shots=int(d.get("shots", 0)),
        hits=int(d.get("hits", 0)),
        misses=int(d.get("misses", 0)),
        max_combo=int(d.get("max_combo", 0)),
        reaction=round(float(d.get("reaction", 0.0)), 4),
        duration=round(float(d.get("duration", 0.0)), 1),
        escaped=int(d.get("escaped", 0)),
        legacy_plays=int(d.get("legacy_plays", 1)),
        created_at=str(d.get("created_at") or "")[:64],
    )


def _legacy_record(key: str, raw: dict[str, Any]) -> ModeRecord:
    dkey = _difficulty_key_from_label(raw.get("last_difficulty"))
    dlabel = str(raw.get("last_difficulty") or DIFFICULTY_LABELS.get(dkey, "NORMAL"))[
        :32
    ]
    return ModeRecord(
        key=_normalize_mode(key),
        label=str(raw.get("label", key.upper()))[:48],
        difficulty_key=dkey,
        difficulty_label=dlabel,
        plays=int(raw.get("plays", 0) or 0),
        best_points=int(raw.get("best_points", 0) or 0),
        best_accuracy=round(float(raw.get("best_accuracy", 0.0) or 0.0), 2),
        best_combo=int(raw.get("best_combo", 0) or 0),
        best_reaction=round(float(raw.get("best_reaction", 0.0) or 0.0), 4),
        last_points=int(raw.get("last_points", 0) or 0),
        last_accuracy=round(float(raw.get("last_accuracy", 0.0) or 0.0), 2),
        last_combo=int(raw.get("last_combo", 0) or 0),
        last_duration=round(float(raw.get("last_duration", 0.0) or 0.0), 1),
        last_played=str(raw.get("last_played", ""))[:64],
    )


def _normalize_mode(value: Any) -> str:
    return str(value or GENERAL_KEY).strip().lower() or GENERAL_KEY


def _normalize_difficulty(value: Any) -> str:
    text = str(value or "").strip().lower()
    return text if text in DIFFICULTY_LABELS else _difficulty_key_from_label(text)


def _difficulty_key_from_label(value: Any) -> str:
    text = str(value or "").strip().upper()
    for key, label in DIFFICULTY_LABELS.items():
        if text in (key.upper(), label.upper()):
            return key
    return "normal"


def _difficulty_sort(value: str) -> int:
    return (
        _DIFFICULTY_ORDER.index(value)
        if value in _DIFFICULTY_ORDER
        else len(_DIFFICULTY_ORDER)
    )


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _looks_corrupt(exc: BaseException) -> bool:
    msg = str(exc).lower()
    return "malformed" in msg or "not a database" in msg or "corrupt" in msg


def _clamp(value: Any, low: float, high: float) -> float:
    try:
        return max(low, min(high, float(value)))
    except (TypeError, ValueError):
        return low
