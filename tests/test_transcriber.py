import sys
import types

from ly_live_minutes_ai import transcriber


def test_resolve_compute_defaults_to_int8_on_cpu() -> None:
    device, compute = transcriber._resolve_compute("cpu", "auto")
    assert device == "cpu"
    assert compute == "int8"


def test_resolve_compute_respects_explicit_values() -> None:
    assert transcriber._resolve_compute("cuda", "float16") == ("cuda", "float16")


def test_load_model_is_cached(monkeypatch) -> None:
    calls = {"n": 0}

    class FakeModel:
        def __init__(self, size, device=None, compute_type=None):
            calls["n"] += 1
            self.size = size

    fake_module = types.ModuleType("faster_whisper")
    fake_module.WhisperModel = FakeModel
    monkeypatch.setitem(sys.modules, "faster_whisper", fake_module)
    monkeypatch.setattr(transcriber, "_model_cache", {})

    first = transcriber.load_model("small", device="cpu", compute_type="int8")
    second = transcriber.load_model("small", device="cpu", compute_type="int8")

    assert first is second  # 同設定回傳同一個快取實例
    assert calls["n"] == 1  # 只建構一次
