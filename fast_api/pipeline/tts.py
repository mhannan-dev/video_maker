"""Scene-level speech generation (Edge TTS or ElevenLabs) and WAV assembly."""
import asyncio
import edge_tts
import requests

from .media import probe_duration, run_ffmpeg
from .workspace import atomic_output, atomic_write, write_json

SYNTHESIS_RETRIES = 3
ELEVENLABS_TIMEOUT = (10, 60)


async def _synthesize(text, path, voice, rate, pitch):
    for attempt in range(SYNTHESIS_RETRIES + 1):
        try:
            voices = await edge_tts.list_voices()
            break
        except Exception:
            if attempt == SYNTHESIS_RETRIES:
                raise
    if voice not in {v["ShortName"] for v in voices}:
        raise ValueError(f"Unknown TTS voice: {voice}")
    for attempt in range(SYNTHESIS_RETRIES + 1):
        try:
            with atomic_output(path) as temporary:
                communicator = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch)
                await communicator.save(str(temporary))
            return
        except Exception:
            if attempt == SYNTHESIS_RETRIES:
                raise


def synthesize(text, out_path, voice="en-US-AriaNeural", rate="+0%", pitch="+0Hz"):
    asyncio.run(_synthesize(text, out_path, voice, rate, pitch))


def synthesize_elevenlabs(
    text,
    out_path,
    api_key,
    voice_id="JBFqnCBsd6RMkjVDRZzb",
    model_id="eleven_multilingual_v2",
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
    if settings.tts_provider == "elevenlabs" and not settings.elevenlabs_api_key:
        raise ValueError("ELEVENLABS_API_KEY is required when TTS_PROVIDER=elevenlabs")
    workspace.durations.unlink(missing_ok=True)
    workspace.set_timing_mode("measured")
    durations, waves = [], []
    for index, scene in enumerate(script["scenes"], 1):
        if settings.tts_provider == "elevenlabs":
            synthesize_elevenlabs(
                scene["narration"],
                workspace.audio(index),
                settings.elevenlabs_api_key,
                settings.elevenlabs_voice_id,
                settings.elevenlabs_model_id,
            )
        else:
            synthesize(
                scene["narration"],
                workspace.audio(index),
                settings.tts_voice,
                settings.tts_rate,
                settings.tts_pitch,
            )
        wave = workspace.path(f"audio/scene_{index:02d}.wav")
        with atomic_output(wave) as temporary:
            run_ffmpeg(pad_command(workspace.audio(index), temporary, settings.scene_gap))
        durations.append(probe_duration(wave))
        waves.append(wave)
    # Relative paths keep Windows drives and quotes out of the concat syntax.
    concat = workspace.path("audio/concat.txt")
    atomic_write(concat, "".join(f"file 'scene_{index:02d}.wav'\n" for index in range(1, len(waves) + 1)))
    with atomic_output(workspace.voiceover) as temporary:
        run_ffmpeg(["-f", "concat", "-safe", "0", "-i", "audio/concat.txt",
                    "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(temporary)], cwd=workspace.root)
    measured = probe_duration(workspace.voiceover)
    if abs(sum(durations) - measured) > 0.1 * len(durations):
        raise RuntimeError("Scene durations do not match combined voiceover duration")
    write_json(workspace.durations, durations)
    return durations
