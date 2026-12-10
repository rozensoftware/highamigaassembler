"""Audio playback for WAV, MP3, 8SVX, and MOD (API-ready)."""

from __future__ import annotations

import logging
import struct
import tempfile
import wave
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer

from .tool_loader import load_tool

log = logging.getLogger(__name__)


class AudioPlaybackService(QObject):
    """Play host-audible assets. MP3/WAV via Qt; 8SVX via temp WAV; MOD stubbed."""

    status_changed = Signal(str)
    error_occurred = Signal(str)

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._player = QMediaPlayer(self)
        self._audio_out = QAudioOutput(self)
        self._player.setAudioOutput(self._audio_out)
        self._audio_out.setVolume(0.8)
        self._temp_files: list[Path] = []
        self._player.errorOccurred.connect(self._on_player_error)

    def play(self, path: Path) -> None:
        path = Path(path)
        if not path.is_file():
            self.error_occurred.emit(f"File not found: {path}")
            return

        suffix = path.suffix.lower()
        try:
            if suffix in {".wav", ".mp3"}:
                self._play_url(path)
            elif suffix in {".8svx"} or (suffix == ".iff" and self._is_8svx(path)):
                wav_path = self._8svx_to_wav(path)
                self._play_url(wav_path)
            elif suffix == ".mod":
                self._play_mod(path)
            elif suffix == ".raw":
                wav_path = self._raw_s8_to_wav(path, sample_rate=8000)
                self._play_url(wav_path)
            else:
                raise ValueError(f"Unsupported audio format: {suffix}")
        except Exception as exc:  # noqa: BLE001
            log.exception("Audio play failed")
            self.error_occurred.emit(str(exc))
            self.status_changed.emit(f"Error: {exc}")

    def stop(self) -> None:
        self._player.stop()
        self.status_changed.emit("Stopped")

    def is_playing(self) -> bool:
        return self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState

    def _play_url(self, path: Path) -> None:
        self._player.setSource(QUrl.fromLocalFile(str(path.resolve())))
        self._player.play()
        self.status_changed.emit(f"Playing {path.name}")

    def _play_mod(self, path: Path) -> None:
        # API-ready: attempt optional backends, else clear message.
        try:
            import openmpt  # type: ignore  # noqa: F401
        except ImportError:
            msg = (
                f"MOD playback needs libopenmpt/pyopenmpt (not installed). "
                f"File: {path.name}"
            )
            self.error_occurred.emit(msg)
            self.status_changed.emit(msg)
            return
        raise NotImplementedError("openmpt binding present but not wired yet")

    def _8svx_to_wav(self, path: Path) -> Path:
        extract = load_tool("extract_8svx", "extract_8svx.py")
        data = path.read_bytes()
        body, sample_rate = extract._parse_8svx(data)  # noqa: SLF001
        rate = int(sample_rate) if sample_rate else 8000
        return self._pcm_s8_to_wav(body, rate, stem=path.stem)

    def _raw_s8_to_wav(self, path: Path, sample_rate: int) -> Path:
        return self._pcm_s8_to_wav(path.read_bytes(), sample_rate, stem=path.stem)

    def _pcm_s8_to_wav(self, pcm: bytes, sample_rate: int, stem: str) -> Path:
        # Convert signed 8-bit mono PCM to 16-bit WAV for QMediaPlayer.
        samples = memoryview(pcm).cast("b")
        tmp = Path(tempfile.gettempdir()) / f"rozgefac_{stem}_{sample_rate}.wav"
        with wave.open(str(tmp), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            frames = bytearray()
            for s in samples:
                frames.extend(struct.pack("<h", int(s) << 8))
            wf.writeframes(bytes(frames))
        self._temp_files.append(tmp)
        return tmp

    @staticmethod
    def _is_8svx(path: Path) -> bool:
        data = path.read_bytes()[:12]
        return len(data) >= 12 and data[0:4] == b"FORM" and data[8:12] == b"8SVX"

    def _on_player_error(self, error, error_string: str = "") -> None:  # noqa: ANN001
        text = error_string or str(error)
        self.error_occurred.emit(text)
        self.status_changed.emit(f"Player error: {text}")
