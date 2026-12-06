"""One FIFO worker, isolated CLI subprocesses, and process-tree cancellation."""
import os
from pathlib import Path
import queue
import random
import re
import signal
import subprocess
import sys
import threading

from pipeline.config import Settings, redact
from pipeline.paths import CLI_SCRIPT
from pipeline.workspace import read_json, write_json
from .jobs import STEPS, now


def stop_tree(process):
    if process.poll() is not None:
        return
    if os.name == "nt":
        try:
            result = subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                capture_output=True, timeout=15, check=False)
            failed = result.returncode != 0
        except subprocess.TimeoutExpired:
            # A slow taskkill must not crash the worker; fall back to the direct child.
            failed = True
        if failed and process.poll() is None:
            process.kill()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                raise RuntimeError("Could not stop the job process tree") from None
    else:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            return
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
    process.wait(timeout=3)


class JobRunner:
    def __init__(self, store, runner_cmd=None):
        self.store = store
        self.command = list(runner_cmd or [sys.executable, str(CLI_SCRIPT)])
        self.queue = queue.Queue()
        self.stop = threading.Event()
        self.processes = {}
        self.thread = threading.Thread(target=self._work, name="video-worker", daemon=True)

    def start(self):
        self.thread.start()

    def enqueue(self, job):
        self.queue.put((job.id, job.queue_generation))

    def queue_position(self, job_id):
        with self.queue.mutex:
            entries = list(self.queue.queue)
        position = 0
        with self.store.lock:
            for identifier, generation in entries:
                try:
                    job = self.store.get(identifier)
                except KeyError:
                    continue
                if job.status == "queued" and job.queue_generation == generation:
                    position += 1
                    if identifier == job_id:
                        return position
        return None

    def command_for(self, job):
        options = job.options
        command = [*self.command, job.topic, "--resume", str(self.store.workspace(job.id).root),
            "--duration", str(options["duration"]), "--format", options["format"], "--voice", options["voice"],
            "--resolution", options.get("resolution", "1080p"),
            # Always explicit: a job keeps its stored rate even if FRAME_RATE changes later.
            "--fps", str(options.get("frame_rate", 30)),
            "--effects", options.get("effects_mode", "off")]
        if options.get("language"):
            # Legacy jobs without a stored language let the CLI use the installation default.
            command += ["--language", options["language"]]
        if options.get("frame_fit") is not None:
            # Legacy jobs without a stored choice use the installation default.
            command += ["--frame-fit", options["frame_fit"]]
        command += ["--stock-search-mode",options.get("stock_search_mode","standard"),
                    "--stock-search-model",options.get("stock_search_model","deepseek-flash"),
                    "--stock-max-queries",str(options.get("stock_max_queries",3)),
                    "--stock-max-candidates",str(options.get("stock_max_candidates",30)),
                    "--stock-min-short-side",str(options.get("stock_min_short_side",360))]
        command += ["--visual-generation-mode", options.get("visual_generation_mode", "off")]
        voiceover_enabled = options.get("voiceover_enabled", True)
        if not isinstance(voiceover_enabled, bool):
            raise ValueError("Saved voiceover_enabled option must be a boolean")
        command.append("--voiceover" if voiceover_enabled else "--no-voiceover")
        command.append("--subtitles" if voiceover_enabled and options.get("subtitles_enabled", True)
                       else "--no-subtitles")
        for key, flag in (
            ("subtitle_style", "--subtitle-style"),
            ("subtitle_position", "--subtitle-position"),
            ("subtitle_size", "--subtitle-size"),
            ("subtitle_color", "--subtitle-color"),
            ("subtitle_highlight_color", "--subtitle-highlight-color"),
        ):
            value = options.get(key)
            if value is not None:
                command += [flag, str(value)]
        if options.get("subtitle_words") is not None:
            command += ["--subtitle-words", str(options["subtitle_words"])]
        if options.get("burn_subtitles") is False:
            command.append("--no-burn-subtitles")
        provider = options.get("tts_provider", "edge")
        command += ["--tts-provider", provider]
        if provider == "elevenlabs":
            command += ["--elevenlabs-voice", options["voice"]]
        music = options.get("bgm", "random")
        if music == "none":
            command.append("--no-bgm")
        elif music == "random":
            command.append("--random-bgm")
        else:
            # Re-validate persisted options at execution, including symlinks.
            from .options import bgm_files
            if music not in bgm_files(self.store.root):
                raise ValueError("Selected BGM is no longer available")
            command += ["--bgm", str((self.store.root / "assets/bgm" / music).resolve())]
        return command

    def cancel(self, job_id):
        with self.store.lock:
            job = self.store.get(job_id)
            if job.status not in {"queued", "running"}:
                raise ValueError(f"Cannot cancel a {job.status} job")
            process = self.processes.get(job_id)
            job.status = "cancelled"
            job.updated_at = now()
            self.store.save(job)
        if process is not None:
            stop_tree(process)
        return self.store.get(job_id)

    def resume(self, job_id):
        with self.store.lock:
            job = self.store.get(job_id)
            if job.status not in {"failed", "cancelled", "interrupted"} or not job.resumable:
                raise ValueError(f"Cannot resume a {job.status} job")
            # The old process must be reaped before reusing its workspace.
            if job_id in self.processes:
                raise ValueError("The previous attempt is still stopping; try again shortly")
            job.status, job.error, job.failed_step = "queued", None, None
            job.source = "ui"
            job.steps = dict.fromkeys(STEPS, "pending")
            job.queue_generation += 1
            job.updated_at = now()
            job = self.store.save(job)
            self.enqueue(job)
            return job

    def _line(self, job_id, line):
        line = redact(line.rstrip("\r\n"))
        with self.store.lock:
            workspace = self.store.workspace(job_id)
            with workspace.path("job.log").open("a", encoding="utf-8") as handle:
                handle.write(line + "\n")
            job = self.store.get(job_id)
            if job.status != "running":
                return
            for wording, state in (("Starting step", "running"), ("Finished step", "done"),
                                    ("Skipping completed step", "skipped")):
                match = re.search(r"\b" + wording + r" (\w+)\b", line)
                if match and match[1] in STEPS:
                    job.steps[match[1]] = state
                    break
            match = re.search(r"\bStep (\w+) failed\b", line)
            if match:
                job.failed_step, job.error = match[1], line
                if match[1] in STEPS:
                    job.steps[match[1]] = "failed"
            elif "Configuration failed" in line:
                job.failed_step, job.error = "configuration", line
            job.updated_at = now()
            self.store.save(job)

    def _execute(self, job_id, generation):
        process = None
        try:
            with self.store.lock:
                job = self.store.get(job_id)
                if job.status != "queued" or job.queue_generation != generation or self.stop.is_set():
                    return
                settings = Settings.load(self.store.root / ".env")
                if job.options.get("bgm", "random") == "random":
                    # Legacy jobs may still contain an unresolved random choice.
                    # Save the selected track and its credits before launching it.
                    from .options import bgm_files
                    from .audio_library import track_info
                    tracks = bgm_files(self.store.root)
                    selected = random.choice(tracks) if tracks else "none"
                    info = track_info(self.store.root, selected) or {}
                    job.options.update(bgm=selected, bgm_attribution=info.get("attribution", ""),
                                       bgm_title=info.get("title", ""))
                command = self.command_for(job)
                history_file = self.store.workspace(job.id).path("history.json")
                history_file.unlink(missing_ok=True)
                history = self.store.media_history(job.id, settings.dedupe_history_days)
                if history is not None:
                    write_json(history_file, history)
                    command += ["--history", str(history_file)]
                job.status, job.updated_at = "running", now()
                job.attempts.append({"started_at": now(), "ended_at": None, "exit_code": None})
                self.store.save(job)
                group = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
                process = subprocess.Popen(command, cwd=self.store.root, stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", bufsize=1,
            env={**os.environ, "VIDEO_MAKER_ROOT": str(self.store.root),
                         "ELEVENLABS_MODEL_ID":job.options.get("elevenlabs_model_id", "eleven_multilingual_v2")}, **group)
                self.processes[job_id] = process
            for line in process.stderr:
                self._line(job_id, line)
            exit_code = process.wait()
            with self.store.lock:
                job = self.store.get(job_id)
                job.attempts[-1].update(ended_at=now(), exit_code=exit_code)
                workspace = self.store.workspace(job_id)
                output = workspace.output_path(self.store.root / "output")
                if job.status == "running":
                    if self.stop.is_set():
                        job.status = "interrupted"
                    elif exit_code == 0 and output.is_file():
                        job.status, job.output_file = "succeeded", output.name
                        job.title = read_json(workspace.script).get("title")
                        if workspace.sources.is_file():
                            source_records = read_json(workspace.sources)
                            if not isinstance(source_records, list):
                                raise ValueError("Invalid source records in workspace")
                            self.store.replace_sources(job.id, source_records, record_usage=True)
                    else:
                        job.status = "failed"
                        job.failed_step = job.failed_step or next((s for s in STEPS if job.steps[s] == "running"), "preflight")
                        job.error = job.error or f"Pipeline exited with code {exit_code}; no finished video available"
                job.updated_at = now()
                self.store.save(job)
        except Exception as error:
            with self.store.lock:
                job = self.store.get(job_id)
                if job.status != "cancelled":
                    job.status, job.error = "failed", redact(error)
                    job.failed_step = job.failed_step or "configuration"
                if job.attempts and job.attempts[-1]["ended_at"] is None:
                    job.attempts[-1].update(ended_at=now(), exit_code=process.poll() if process else None)
                self.store.save(job)
        finally:
            if process is not None:
                if process.poll() is None:
                    stop_tree(process)
                if process.stderr:
                    process.stderr.close()
            with self.store.lock:
                self.processes.pop(job_id, None)

    def _work(self):
        while not self.stop.is_set():
            try:
                item = self.queue.get(timeout=0.1)
            except queue.Empty:
                continue
            try:
                self._execute(*item)
            finally:
                self.queue.task_done()

    def close(self):
        self.stop.set()
        with self.store.lock:
            processes = list(self.processes.values())
        for process in processes:
            stop_tree(process)
        if self.thread.is_alive():
            self.thread.join(timeout=9)
