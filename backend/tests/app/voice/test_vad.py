import numpy as np

from app.voice.vad import EnergyVAD, WakeWord


def test_energy_vad_detects_loud_frame_as_speech():
    vad = EnergyVAD(sample_rate=16_000)
    loud_frame = (np.random.rand(320).astype(np.float32) - 0.5) * 2.0  # full-scale noise
    assert vad.is_speech(loud_frame) is True


def test_energy_vad_treats_silence_as_not_speech():
    vad = EnergyVAD(sample_rate=16_000)
    silence = np.zeros(320, dtype=np.float32)
    assert vad.is_speech(silence) is False


def test_wake_word_degrades_gracefully_when_no_model_is_configured():
    wake = WakeWord(model_path=None, threshold=0.5)
    assert wake.available is False
    assert wake.detect(np.zeros(320, dtype=np.int16)) is False
