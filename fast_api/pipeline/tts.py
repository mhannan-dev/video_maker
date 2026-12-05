"""Scene-level speech generation (Edge TTS or ElevenLabs) and WAV assembly."""
import asyncio
import logging
import edge_tts
import requests

from .config import redact
from .languages import resolve
from .local_tts import synthesize_local
from .media import probe_duration, run_ffmpeg
from .text_normalize import for_tts
from .workspace import atomic_output, atomic_write, write_json

SYNTHESIS_RETRIES = 3
ELEVENLABS_TIMEOUT = (10, 60)
LANGUAGE_CODE_MODELS = frozenset({
    "eleven_v3",
    "eleven_v3_conversational",
    "eleven_v4",
    "eleven_v4_turbo",
    "eleven_flash_v2",
    "eleven_flash_v2_5",
})
# The Create speech reference documents language_code and explicitly excludes
# eleven_multilingual_v2: https://elevenlabs.io/docs/api-reference/text-to-speech/convert
logger = logging.getLogger(__name__)


async def _list_edge_voices():
    for attempt in range(SYNTHESIS_RETRIES + 1):
        try:
            return await edge_tts.list_voices()
        except Exception:
            if attempt == SYNTHESIS_RETRIES:
                raise


def list_edge_voices():
    return asyncio.run(_list_edge_voices())


async def _synthesize(text, path, voice, rate, pitch, language, voices=None):
    voices = await _list_edge_voices() if voices is None else voices
    available = {item["ShortName"]: item for item in voices}
    if voice not in available:
        raise ValueError(f"Unknown TTS voice: {voice}")
    expected = resolve(language)
    locale = available[voice].get("Locale", "")
    if not expected.accepts_locale(locale):
        raise ValueError(
            f"TTS voice {voice} speaks {locale or 'an unknown language'}, not {expected.code}"
        )
    for attempt in range(SYNTHESIS_RETRIES + 1):
        try:
            with atomic_output(path) as temporary:
                communicator = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch)
                await communicator.save(str(temporary))
            return
        except Exception:
            if attempt == SYNTHESIS_RETRIES:
                raise


def synthesize(
    text,
    out_path,
    voice="en-US-AriaNeural",
    rate="+0%",
    pitch="+0Hz",
    language="en",
    voices=None,
):
    asyncio.run(_synthesize(text, out_path, voice, rate, pitch, language, voices))


def synthesize_elevenlabs(
    text,
    out_path,
    api_key,
    voice_id="JBFqnCBsd6RMkjVDRZzb",
    model_id="eleven_multilingual_v2",
    language="en",
):
    if not api_key:
        raise ValueError("ELEVENLABS_API_KEY is required when TTS_PROVIDER=elevenlabs")
    if not voice_id:
        raise ValueError("ELEVENLABS_VOICE_ID is required when TTS_PROVIDER=elevenlabs")
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
    headers = {
        "xi-api-key": api_key,
        "Accept": "audio/mpeg",
        "Content-Type": "application/json",
    }
    payload = {"text": text, "model_id": model_id}
    if model_id in LANGUAGE_CODE_MODELS:
        payload["language_code"] = resolve(language).code
    for attempt in range(SYNTHESIS_RETRIES + 1):
        try:
            with requests.post(
                url,
                headers=headers,
                json=payload,
                stream=True,
                timeout=ELEVENLABS_TIMEOUT,
            ) as response:
                if response.status_code in (400, 401, 403, 404, 422):
                    response.raise_for_status()
                response.raise_for_status()
                size = 0
                with atomic_output(out_path) as temporary:
                    with temporary.open("wb") as handle:
                        for chunk in response.iter_content(chunk_size=65536):
                            if chunk:
                                handle.write(chunk)
                                size += len(chunk)
                    if size == 0:
                        raise IOError("ElevenLabs returned an empty audio stream")
            return
        except requests.HTTPError as exc:
            status = exc.response.status_code if exc.response is not None else None
            if status in (400, 401, 403, 404, 422) or attempt == SYNTHESIS_RETRIES:
                raise
        except (requests.RequestException, OSError):
            if attempt == SYNTHESIS_RETRIES:
                raise


def pad_command(source, destination, gap):
    return ["-i", str(source), "-af", f"apad=pad_dur={gap}", "-ar", "48000",
            "-ac", "1", "-c:a", "pcm_s16le", str(destination)]


def voiceover(script, settings, workspace):
    from .custom_media import load_manifest, recorded_voiceover
    manifest = load_manifest(workspace)
    if manifest is not None and manifest.get("voice"):
        # The creator's own recording is the narration: no text-to-speech provider is called.
        return recorded_voiceover(script, settings, workspace, manifest)
    workspace.set_timing_mode("measured")
    model_id = (
        settings.elevenlabs_model_id_bn or settings.elevenlabs_model_id
        if settings.language == "bn"
        else settings.elevenlabs_model_id
    )
    providers = [settings.tts_provider, *settings.tts_fallback_providers]
    failures = []

    for provider_index, provider in enumerate(providers):
        _clear_voiceover_attempt(script, workspace)
        try:
            if provider == "elevenlabs" and not settings.elevenlabs_api_key:
                raise ValueError("ELEVENLABS_API_KEY is required when TTS_PROVIDER=elevenlabs")
            edge_voices = list_edge_voices() if provider == "edge" else None
            durations, waves = [], []
            for index, scene in enumerate(script["scenes"], 1):
                narration = for_tts(scene["narration"], settings.language)
                if provider == "elevenlabs":
                    synthesize_elevenlabs(
                        narration, workspace.audio(index), settings.elevenlabs_api_key,
                        settings.elevenlabs_voice_id, model_id, settings.language,
                    )
                elif provider == "edge":
                    synthesize(
                        narration, workspace.audio(index), settings.tts_voice,
                        settings.tts_rate, settings.tts_pitch, settings.language, edge_voices,
                    )
                else:
                    synthesize_local(provider, narration, workspace.audio(index), settings, settings.language)
                wave = workspace.path(f"audio/scene_{index:02d}.wav")
                with atomic_output(wave) as temporary:
                    run_ffmpeg(pad_command(workspace.audio(index), temporary, settings.scene_gap))
                durations.append(probe_duration(wave))
                waves.append(wave)
            # Relative paths keep Windows drives and quotes out of the concat syntax.
            concat = workspace.path("audio/concat.txt")
            atomic_write(concat, "".join(
                f"file 'scene_{index:02d}.wav'\n" for index in range(1, len(waves) + 1)
            ))
            with atomic_output(workspace.voiceover) as temporary:
                run_ffmpeg(["-f", "concat", "-safe", "0", "-i", "audio/concat.txt",
                            "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(temporary)], cwd=workspace.root)
            measured = probe_duration(workspace.voiceover)
            if abs(sum(durations) - measured) > 0.1 * len(durations):
                raise RuntimeError("Scene durations do not match combined voiceover duration")
            write_json(workspace.durations, durations)
            verify_spoken_language(settings, workspace)
            logger.info("Voiceover synthesized with %s", provider)
            return durations
        except Exception as error:
            failures.append(f"{provider}: {redact(error)}")
            _clear_voiceover_attempt(script, workspace)
            if provider_index < len(providers) - 1:
                logger.warning("TTS provider %s failed; trying the next provider: %s", provider, redact(error))

    raise RuntimeError("Voiceover synthesis failed. " + "; ".join(failures)) from None


def _clear_voiceover_attempt(script, workspace):
    for index, _scene in enumerate(script["scenes"], 1):
        workspace.audio(index).unlink(missing_ok=True)
        workspace.path(f"audio/scene_{index:02d}.wav").unlink(missing_ok=True)
    for path in (workspace.path("audio/concat.txt"), workspace.voiceover,
                 workspace.durations, workspace.voice_check):
        path.unlink(missing_ok=True)


def verify_spoken_language(settings, workspace):
    if not settings.verify_tts_language:
        return None
    if workspace.voice_check.is_file():
        return workspace.voice_check
    try:
        import whisper
    except ImportError:
        logger.warning("Whisper is unavailable; skipping the TTS language check")
        result = {"status": "skipped", "reason": "whisper_unavailable"}
        write_json(workspace.voice_check, result)
        return result

    model = whisper.load_model(settings.whisper_model)
    audio = whisper.load_audio(str(workspace.voiceover))[: 30 * 16_000]
    mel = whisper.log_mel_spectrogram(whisper.pad_or_trim(audio)).to(model.device)
    _, probabilities = model.detect_language(mel)
    detected, confidence = max(probabilities.items(), key=lambda item: item[1])
    expected = resolve(settings.language).whisper
    result = {
        "status": "passed" if detected == expected or confidence < 0.6 else "failed",
        "expected": expected,
        "detected": detected,
        "confidence": float(confidence),
    }
    write_json(workspace.voice_check, result)
    if result["status"] == "failed":
        raise ValueError(
            f"Voiceover language check failed: expected {expected}, "
            f"detected {detected} ({confidence:.2f})"
        )
    return result
