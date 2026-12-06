"""Removing a job also removes the files the render step writes next to its MP4."""
from tests.api.test_api import client, wait_job  # noqa: F401  (pytest fixture)


def test_remove_job_deletes_subtitle_and_credits_sidecars(client, tmp_path):
    created = client.post("/api/jobs", json={"topic": "Sidecar check", "duration": 15, "bgm": "none",
                                             "subtitles_enabled": True}).json()
    job = wait_job(client, created["id"], "succeeded")
    output = tmp_path / "output" / job["output_file"]
    srt, credits = output.with_suffix(".srt"), output.with_suffix(".credits.txt")
    srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nHi\n", encoding="utf-8")  # the fake pipeline writes none
    assert output.is_file() and credits.is_file()
    unrelated = output.with_name("someone-else.credits.txt")
    unrelated.write_text("keep", encoding="utf-8")

    assert client.delete(f"/api/jobs/{job['id']}").status_code == 204

    assert not output.exists() and not srt.exists() and not credits.exists()
    assert unrelated.is_file()
