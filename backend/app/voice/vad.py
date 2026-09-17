import numpy as np


class EnergyVAD:
    """Dependency-free RMS-energy voice activity detector — the same fallback
    shiru's SileroVAD degrades to when torch/silero-vad is unavailable
    (shiru/audio/vad.py's SileroVAD._ensure/is_speech). Kept as ShiruVox's
    only VAD backend to avoid a hard torch dependency in the backend; a
    real Silero backend can be added later behind this same interface."""

    def __init__(self, sample_rate: int, activation_threshold: float = 0.5) -> None:
        self.sample_rate = sample_rate
        self.activation_threshold = activation_threshold

    def is_speech(self, frame: np.ndarray) -> bool:
        rms = float(np.sqrt(np.mean(frame ** 2) + 1e-9))
        return rms > (0.01 + self.activation_threshold * 0.04)


class WakeWord:
    def __init__(self, model_path: str | None, threshold: float = 0.5) -> None:
        self.threshold = threshold
        self._model = None
        self._available = False
        if model_path:
            self._init(model_path)

    def _init(self, model_path: str) -> None:
        try:
            from openwakeword.model import Model
            self._model = Model(wakeword_models=[model_path])
            self._available = True
        except Exception:
            self._available = False

    @property
    def available(self) -> bool:
        return self._available

    def detect(self, frame_int16: np.ndarray) -> bool:
        if not self._available:
            return False
        try:
            scores = self._model.predict(frame_int16)
            return any(v >= self.threshold for v in scores.values())
        except Exception:
            return False
