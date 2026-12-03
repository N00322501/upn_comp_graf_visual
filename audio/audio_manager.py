from __future__ import annotations

import logging
import time
from pathlib import Path

import pygame

from config.defaults import SOUNDS_DIR, AudioSettings

log = logging.getLogger(__name__)
_MUSIC_CHANNEL = 0
_EFFECT_CHANNELS = 16
_ALIASES = {
    "menu": "menu_select",
    "menu_click": "menu_select",
    "hit": "impact",
    "kill": "destroy",
    "spawn_target": "spawn",
    "count": "countdown",
    "end": "finish",
    "new_record": "record",
}
_MIN_INTERVAL = {
    "shot": 0.0,
    "impact": 0.012,
    "destroy": 0.018,
    "spawn": 0.04,
    "escape": 0.08,
    "countdown": 0.18,
    "menu_move": 0.025,
    "menu_select": 0.035,
}
_SOUND_NAMES = (
    "shot",
    "impact",
    "destroy",
    "spawn",
    "escape",
    "countdown",
    "start",
    "finish",
    "record",
    "menu_move",
    "menu_select",
)


class AudioManager:
    def __init__(
        self, settings: AudioSettings | None = None, sounds_dir: Path | None = None
    ) -> None:
        self.settings = settings or AudioSettings()
        self.sounds_dir = Path(sounds_dir or SOUNDS_DIR)
        self.available = False
        self.status = "sin inicializar"
        self._sounds: dict[str, pygame.mixer.Sound] = {}
        self._music: pygame.mixer.Sound | None = None
        self._music_channel: pygame.mixer.Channel | None = None
        self._last_played: dict[str, float] = {}
        self._volume_key: tuple[float, float, float, bool] | None = None
        self._music_playing = False

    def initialize(self) -> bool:
        try:
            if pygame.mixer.get_init() is None:
                pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=512)
            info = pygame.mixer.get_init()
            if info is None:
                raise pygame.error("mezclador no disponible")
            frequency, _format, channels = info
            sample_rate = max(8000, int(frequency))
            channel_count = max(1, int(channels))
            pygame.mixer.set_num_channels(_EFFECT_CHANNELS)
            pygame.mixer.set_reserved(1)
            self._music_channel = pygame.mixer.Channel(_MUSIC_CHANNEL)
            self._sounds = {}
            for name in _SOUND_NAMES:
                wav_path = self.sounds_dir / f"{name}.wav"
                if wav_path.is_file():
                    self._sounds[name] = pygame.mixer.Sound(str(wav_path))
            ambient_path = self.sounds_dir / "ambient.wav"
            if ambient_path.is_file():
                self._music = pygame.mixer.Sound(str(ambient_path))
            self.available = True
            self.status = f"activo · {sample_rate} Hz · {channel_count} canales · {len(self._sounds)} SFX"
            self.apply_settings(self.settings, force=True)
            log.info("Audio inicializado: %s", self.status)
            return True
        except Exception as exc:
            self.available = False
            self.status = f"silencioso · {exc}"
            self._sounds.clear()
            self._music = None
            self._music_channel = None
            log.warning("Audio no disponible (%s); se continúa en silencio", exc)
            return False

    def shutdown(self) -> None:
        try:
            self.stop_music(0)
            pygame.mixer.stop()
        except pygame.error:
            pass
        self._sounds.clear()
        self._music = None
        self._music_channel = None
        self._music_playing = False
        self.available = False
        try:
            if pygame.mixer.get_init() is not None:
                pygame.mixer.quit()
        except pygame.error:
            pass

    @property
    def effects_volume(self) -> float:
        return _clamp01(
            float(self.settings.master_volume) * float(self.settings.effects_volume)
        )

    @property
    def music_volume(self) -> float:
        return _clamp01(
            float(self.settings.master_volume) * float(self.settings.music_volume)
        )

    def apply_settings(
        self, settings: AudioSettings | None = None, force: bool = False
    ) -> None:
        if settings is not None:
            self.settings = settings
        key = (
            round(float(self.settings.master_volume), 2),
            round(float(self.settings.effects_volume), 2),
            round(float(self.settings.music_volume), 2),
            bool(self.settings.music_enabled),
        )
        if not force and key == self._volume_key:
            return
        self._volume_key = key
        if not self.available:
            return
        if self.settings.music_enabled and self.music_volume > 0.0:
            self.start_music()
        else:
            self.stop_music()

    def start_music(self) -> bool:
        if (
            not self.available
            or self._music is None
            or self._music_channel is None
            or (not self.settings.music_enabled)
            or (self.music_volume <= 0.0)
        ):
            return False
        if self._music_channel.get_busy():
            self._music_channel.set_volume(self.music_volume)
            return True
        try:
            self._music_channel.set_volume(self.music_volume)
            self._music_channel.play(self._music, loops=-1, fade_ms=700)
            self._music_playing = True
            return True
        except pygame.error as exc:
            log.warning("No se pudo iniciar la música ambiental: %s", exc)
            return False

    def stop_music(self, fade_ms: int = 320) -> None:
        if self._music_channel is None:
            return
        try:
            if self._music_channel.get_busy():
                if fade_ms > 0:
                    self._music_channel.fadeout(int(fade_ms))
                else:
                    self._music_channel.stop()
        except pygame.error:
            pass
        self._music_playing = False

    @property
    def music_playing(self) -> bool:
        return bool(
            self.available
            and self._music_channel is not None
            and self._music_channel.get_busy()
        )

    def play(self, event: str) -> bool:
        if not self.available:
            return False
        name = _ALIASES.get(str(event), str(event))
        sound = self._sounds.get(name)
        if sound is None or self.effects_volume <= 0.0:
            return False
        now = time.perf_counter()
        interval = _MIN_INTERVAL.get(name, 0.0)
        if now - self._last_played.get(name, -1000.0) < interval:
            return False
        self._last_played[name] = now
        try:
            sound.set_volume(self.effects_volume)
            sound.play()
            return True
        except pygame.error as exc:
            log.debug("Fallo reproduciendo %s: %s", name, exc)
            return False


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))
