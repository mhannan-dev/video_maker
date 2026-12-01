"""Code root vs data root after the fast_api/ reorganisation."""
import importlib

from pipeline import cli, paths
from pipeline.workspace import Workspace


def test_code_root_is_fast_api_and_data_root_is_repo(monkeypatch):
    monkeypatch.delenv("VIDEO_MAKER_ROOT", raising=False)
    module = importlib.reload(paths)
    assert module.CODE_ROOT.name == "fast_api"
    assert module.CLI_SCRIPT == module.CODE_ROOT / "main.py" and module.CLI_SCRIPT.is_file()
    assert module.PROJECT_ROOT == module.CODE_ROOT.parent
    assert (module.PROJECT_ROOT / ".env.example").is_file()


def test_data_root_override(monkeypatch, tmp_path):
    monkeypatch.setenv("VIDEO_MAKER_ROOT", str(tmp_path))
    try:
        assert importlib.reload(paths).PROJECT_ROOT == tmp_path.resolve()
    finally:
        monkeypatch.delenv("VIDEO_MAKER_ROOT")
        importlib.reload(paths)


def test_relative_resume_path_is_made_absolute(monkeypatch, tmp_path):
    # Render runs FFmpeg with cwd=workspace, so a relative --resume path must be resolved up front.
    ws = Workspace.create(tmp_path / "assets/temp", "topic")
    monkeypatch.chdir(tmp_path)
    seen = {}
    monkeypatch.setattr(cli, "run_pipeline", lambda topic, settings, workspace, root, resume, cleanup:
                        seen.setdefault("root", workspace.root) and 0)
    relative = ws.root.relative_to(tmp_path)
    assert cli.main(["--resume", str(relative)], project_root=tmp_path) == 0
    assert seen["root"].is_absolute() and seen["root"] == ws.root.resolve()
