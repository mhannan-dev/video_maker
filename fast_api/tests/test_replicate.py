from __future__ import annotations

import pytest

from pipeline import replicate


class JsonResponse:
    status_code = 200

    def __init__(self, body):
        self.body = body

    def raise_for_status(self):
        pass

    def json(self):
        return self.body


def test_prediction_returns_immediate_model_output(monkeypatch):
    captured = {}

    def post(url, **kwargs):
        captured.update(url=url, **kwargs)
        return JsonResponse({"id": "abc123", "status": "succeeded",
                             "output": "https://replicate.delivery/out/image.jpg"})

    monkeypatch.setattr(replicate.requests, "post", post)
    output, identifier = replicate.prediction_output("hidden-token", "org/model", {"prompt": "scene"}, 30)
    assert output == "https://replicate.delivery/out/image.jpg"
    assert identifier == "abc123"
    assert captured["headers"]["Authorization"] == "Bearer hidden-token"
    assert captured["json"] == {"input": {"prompt": "scene"}}


def test_prediction_polls_until_succeeded(monkeypatch):
    monkeypatch.setattr(replicate.requests, "post", lambda *args, **kwargs:
                        JsonResponse({"id": "abc123", "status": "processing"}))
    monkeypatch.setattr(replicate.requests, "get", lambda *args, **kwargs:
                        JsonResponse({"id": "abc123", "status": "succeeded", "output": ["https://replicate.delivery/x.mp4"]}))
    monkeypatch.setattr(replicate.time, "sleep", lambda *_: None)
    output, _ = replicate.prediction_output("token", "org/model", {}, 120)
    assert output.endswith("x.mp4")


def test_prediction_failure_and_timeout_are_safe(monkeypatch):
    monkeypatch.setattr(replicate.requests, "post", lambda *args, **kwargs:
                        JsonResponse({"id": "abc123", "status": "failed"}))
    with pytest.raises(replicate.ReplicateError, match="failed"):
        replicate.prediction_output("hidden-token", "org/model", {}, 30)

    monkeypatch.setattr(replicate.requests, "post", lambda *args, **kwargs:
                        JsonResponse({"id": "abc123", "status": "processing"}))
    moments = iter((0, 31))
    monkeypatch.setattr(replicate.time, "monotonic", lambda: next(moments))
    with pytest.raises(replicate.ReplicateError, match="timed out"):
        replicate.prediction_output("hidden-token", "org/model", {}, 30)


@pytest.mark.parametrize("url", [
    "http://replicate.delivery/file.jpg",
    "https://replicate.delivery.evil.test/file.jpg",
    "https://user@replicate.delivery/file.jpg",
    "https://replicate.delivery:444/file.jpg",
])
def test_output_url_must_be_https_replicate_delivery(url, tmp_path):
    with pytest.raises(replicate.ReplicateError, match="unsafe"):
        replicate.download_output(url, tmp_path / "scene.jpg", "image")


def test_output_download_checks_type_and_nonempty_bytes(monkeypatch, tmp_path):
    class DownloadResponse(JsonResponse):
        def __init__(self, content_type, chunks):
            super().__init__({})
            self.headers = {"Content-Type": content_type}
            self.chunks = chunks

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def iter_content(self, chunk_size):
            return iter(self.chunks)

    target = tmp_path / "scene.jpg"
    monkeypatch.setattr(replicate.requests, "get", lambda *args, **kwargs:
                        DownloadResponse("image/jpeg", [b"image-bytes"]))
    replicate.download_output("https://replicate.delivery/out.jpg", target, "image")
    assert target.read_bytes() == b"image-bytes"
    monkeypatch.setattr(replicate.requests, "get", lambda *args, **kwargs:
                        DownloadResponse("text/html", [b"oops"]))
    with pytest.raises(replicate.ReplicateError, match="content type"):
        replicate.download_output("https://replicate.delivery/out.jpg", target, "image")
    monkeypatch.setattr(replicate.requests, "get", lambda *args, **kwargs:
                        DownloadResponse("image/jpeg", []))
    with pytest.raises(replicate.ReplicateError, match="empty"):
        replicate.download_output("https://replicate.delivery/out.jpg", target, "image")


@pytest.mark.parametrize("body,message", [
    ({"id": "abc123", "status": "succeeded", "output": []}, "no media output"),
    ({"id": "abc123", "status": "succeeded", "output": {"url": "https://replicate.delivery/x"}}, "no media output"),
    ({"id": "abc123", "status": "succeeded"}, "no media output"),
    ({"id": "../escape", "status": "processing"}, "invalid prediction identifier"),
    ({"id": "abc123", "status": "canceled"}, "status canceled"),
])
def test_malformed_or_unfinished_predictions_raise_safe_errors(monkeypatch, body, message):
    monkeypatch.setattr(replicate.requests, "post", lambda url, **kwargs: JsonResponse(body))
    with pytest.raises(replicate.ReplicateError, match=message) as error:
        replicate.prediction_output("hidden-token", "org/model", {"prompt": "scene"}, 30)
    assert "hidden-token" not in str(error.value)


def test_non_object_json_is_rejected(monkeypatch):
    monkeypatch.setattr(replicate.requests, "post", lambda url, **kwargs: JsonResponse(["not", "an", "object"]))
    with pytest.raises(replicate.ReplicateError, match="invalid response"):
        replicate.prediction_output("hidden-token", "org/model", {}, 30)
