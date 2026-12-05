import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from pipeline import local_tts
from pipeline.config import Settings


def test_piper_status_is_bengali_only_and_does_not_download(monkeypatch, tmp_path):
    monkeypatch.setattr(local_tts, "_module_available", lambda name: name == "piper")
    settings = Settings(language="bn", piper_data_dir=str(tmp_path))
    status = local_tts.fallback_status(settings)
    assert status[-1]["ready"] is True
    assert "77 MB" in status[-1]["hint"]

    settings = Settings(language="en", piper_data_dir=str(tmp_path))
    status = local_tts.fallback_status(settings)
    assert status[-1]["ready"] is False
    assert "Bengali" in status[-1]["hint"]


def test_piper_adapter_synthesizes_bengali_locally(monkeypatch, tmp_path):
    settings = Settings(language="bn", piper_data_dir=str(tmp_path))
    model_path = tmp_path / "voice.onnx"
    calls = []
    voice = Mock()

    def write_audio(text, wav_file):
        calls.append(text)
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(22050)
        wav_file.writeframes(b"\0\0" * 16)

    voice.synthesize_wav.side_effect = write_audio
    monkeypatch.setattr(local_tts, "ensure_piper_bengali_voice", lambda *_: model_path)
    monkeypatch.setattr(local_tts, "_load_piper", lambda *_: voice)
    output = tmp_path / "scene.wav"
    local_tts.synthesize_piper("বাংলা গল্প", output, settings, "bn")
    assert output.stat().st_size > 44
    assert calls == ["বাংলা গল্প"]


def test_piper_skips_unsupported_language_and_missing_runtime(monkeypatch, tmp_path):
    settings = Settings(language="en", piper_data_dir=str(tmp_path))
    with pytest.raises(local_tts.LocalTTSUnavailable, match="Bengali only"):
        local_tts.synthesize_piper("hello", tmp_path / "scene.wav", settings, "en")

    settings = Settings(language="bn", piper_data_dir=str(tmp_path))
    monkeypatch.setattr(local_tts, "_module_available", lambda _name: False)
    with pytest.raises(local_tts.LocalTTSUnavailable, match="requirements-tts-piper"):
        local_tts.ensure_piper_bengali_voice(settings)


def test_piper_uses_cached_voice_without_downloader(monkeypatch, tmp_path):
    settings = Settings(language="bn", piper_data_dir=str(tmp_path))
    model, config = local_tts.piper_voice_paths(settings)
    model.write_bytes(b"m" * 1_000_001)
    config.write_text(json.dumps({"language":{"code":"bn_BD"}}), encoding="utf-8")
    run = Mock(side_effect=AssertionError("must not download a cached model"))
    monkeypatch.setattr(local_tts.subprocess, "run", run)
    assert local_tts.ensure_piper_bengali_voice(settings) == model
    run.assert_not_called()


def test_piper_downloads_fixed_voice_to_cache(monkeypatch, tmp_path):
    settings = Settings(language="bn", piper_data_dir=str(tmp_path))
    monkeypatch.setattr(local_tts, "_module_available", lambda name: name == "piper")
    commands = []

    def download(command, **kwargs):
        commands.append(command)
        staging = Path(command[command.index("--data-dir") + 1])
        (staging / "bn_BD-google-medium.onnx").write_bytes(b"m" * 1_000_001)
        (staging / "bn_BD-google-medium.onnx.json").write_text(
            json.dumps({"language":{"code":"bn_BD"}}), encoding="utf-8"
        )
        return Mock(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(local_tts.subprocess, "run", download)
    model = local_tts.ensure_piper_bengali_voice(settings)
    assert model.is_file()
    assert model.stat().st_size == 1_000_001
    assert model.with_suffix(".onnx.json").is_file()
    assert "bn_BD-google-medium" in commands[0]
    assert commands[0][0:3] == [local_tts.sys.executable, "-m", "piper.download_voices"]
    assert not list(tmp_path.glob("piper-download-*"))


def test_piper_replaces_corrupt_cached_voice(monkeypatch, tmp_path):
    settings = Settings(language="bn", piper_data_dir=str(tmp_path))
    model, config = local_tts.piper_voice_paths(settings)
    model.write_bytes(b"partial")
    config.write_text("not-json", encoding="utf-8")
    monkeypatch.setattr(local_tts, "_module_available", lambda name: name == "piper")

    def repair(command, **kwargs):
        staging = Path(command[command.index("--data-dir") + 1])
        (staging / model.name).write_bytes(b"m" * 1_000_001)
        (staging / config.name).write_text(
            json.dumps({"language":{"code":"bn_BD"}}), encoding="utf-8"
        )
        return Mock(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(local_tts.subprocess, "run", repair)
    assert not local_tts.piper_voice_cached(settings)
    assert local_tts.ensure_piper_bengali_voice(settings) == model
    assert local_tts.piper_voice_cached(settings)


def test_piper_opt_out_and_download_failure_are_clean(monkeypatch, tmp_path):
    monkeypatch.setattr(local_tts, "_module_available", lambda name: name == "piper")
    disabled = Settings(language="bn", piper_data_dir=str(tmp_path), piper_auto_download=False)
    with pytest.raises(local_tts.LocalTTSUnavailable, match="disabled"):
        local_tts.ensure_piper_bengali_voice(disabled)

    enabled = Settings(language="bn", piper_data_dir=str(tmp_path))

    def fail_download(command, **kwargs):
        staging = Path(command[command.index("--data-dir") + 1])
        (staging / "bn_BD-google-medium.onnx").write_bytes(b"partial")
        return Mock(returncode=1, stdout="", stderr="network detail")

    monkeypatch.setattr(local_tts.subprocess, "run", fail_download)
    with pytest.raises(local_tts.LocalTTSUnavailable, match="download failed"):
        local_tts.ensure_piper_bengali_voice(enabled)
    model, config = local_tts.piper_voice_paths(enabled)
    assert not model.exists() and not config.exists()
    assert not list(tmp_path.glob("piper-download-*"))


def test_piper_rejects_invalid_downloaded_voice_config(monkeypatch, tmp_path):
    settings = Settings(language="bn", piper_data_dir=str(tmp_path))
    monkeypatch.setattr(local_tts, "_module_available", lambda name: name == "piper")

    def wrong_voice(command, **kwargs):
        staging = Path(command[command.index("--data-dir") + 1])
        (staging / "bn_BD-google-medium.onnx").write_bytes(b"m" * 1_000_001)
        (staging / "bn_BD-google-medium.onnx.json").write_text(
            json.dumps({"language":{"code":"en_US"}}), encoding="utf-8"
        )
        return Mock(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(local_tts.subprocess, "run", wrong_voice)
    with pytest.raises(local_tts.LocalTTSUnavailable, match="not a Bengali"):
        local_tts.ensure_piper_bengali_voice(settings)
    assert not local_tts.piper_voice_paths(settings)[0].exists()


def test_piper_download_timeout_is_bounded_and_cleans_staging(monkeypatch, tmp_path):
    settings = Settings(language="bn", piper_data_dir=str(tmp_path), piper_download_timeout_seconds=60)
    monkeypatch.setattr(local_tts, "_module_available", lambda name: name == "piper")
    run = Mock(side_effect=local_tts.subprocess.TimeoutExpired("piper", 60))
    monkeypatch.setattr(local_tts.subprocess, "run", run)
    with pytest.raises(local_tts.LocalTTSUnavailable, match="timed out"):
        local_tts.ensure_piper_bengali_voice(settings)
    assert run.call_args.kwargs["timeout"] == 60
    assert not list(tmp_path.glob("piper-download-*"))


def test_coqui_requires_explicit_language_and_local_files(monkeypatch, tmp_path):
    model_path, config_path = tmp_path / "model.pth", tmp_path / "config.json"
    model_path.touch()
    config_path.touch()
    model = Mock()
    monkeypatch.setattr(local_tts, "_load_coqui", lambda *args: model)
    out = tmp_path / "scene.wav"
    model.tts_to_file.side_effect = lambda **kwargs: Path(kwargs["file_path"]).write_bytes(b"wav" * 20)
    settings = Settings(
        coqui_tts_model_path=str(model_path), coqui_tts_config_path=str(config_path),
        coqui_tts_language="bn",
    )
    local_tts.synthesize_coqui("বাংলা", out, settings, "bn")
    model.tts_to_file.assert_called_once_with(text="বাংলা", file_path=str(out), language="bn")

    with pytest.raises(local_tts.LocalTTSUnavailable, match="does not support"):
        local_tts.synthesize_coqui("hello", out, settings, "en")
