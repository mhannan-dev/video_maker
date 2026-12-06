from dataclasses import replace
import json
import sqlite3
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from pipeline import stock_search as search, broll, cli, dedupe
from pipeline.config import Settings
from pipeline.stock_embeddings import VectorIndex, normalized, LocalEmbedder
from pipeline.workspace import Workspace, read_json, write_json
from pipeline.render import render_fingerprint


class FakeEmbedder:
    identity = "offline-test-v1"
    def __init__(self):
        self.calls = []
    def encode(self, texts, query=False):
        self.calls.append((texts,query))
        return [[1.,0.] if query or "ocean" in text else [0.,1.] for text in texts]


def clip(id, provider="pexels", description="ocean waves", width=1920, height=1080):
    return broll.Clip(provider,str(id),"https://example.com/video/ocean-waves", "Creator", "ocean",
                      "https://media.example/video?token=PRIVATE",width,height,description,30,10)


def test_vector_cache_dimensions_model_revision_and_workspace_isolation(tmp_path):
    embedder = FakeEmbedder()
    index = VectorIndex(tmp_path/"a/index.sqlite3", embedder)
    assert index.search("ocean",{"a":"ocean waves","b":"mountain"}) == {"a":1.,"b":0.}
    assert len(embedder.calls) == 2
    index.search("ocean",{"a":"ocean waves","b":"mountain"})
    assert len(embedder.calls) == 3  # Only query inference; cached documents reused.
    embedder.identity = "offline-test-v2"
    index.search("ocean",{"a":"ocean waves"})
    assert len(embedder.calls) == 5
    VectorIndex(tmp_path/"b/index.sqlite3",embedder).search("ocean",{"a":"ocean waves"})
    assert len(embedder.calls) == 7
    with sqlite3.connect(index.path) as db:
        assert db.execute("SELECT count(*) FROM embeddings").fetchone()[0] == 3
    assert b"PRIVATE" not in index.path.read_bytes()
    bad = SimpleNamespace(identity="bad",encode=Mock(side_effect=[[[1,0]],[[1,0,0]]]))
    with pytest.raises(ValueError,match="dimensions"):
        VectorIndex(tmp_path/"bad.sqlite3",bad).search("q",{"x":"document"})


@pytest.mark.parametrize("vector", [[],[0,0],[float("nan"),1],[float("inf"),1]])
def test_reject_invalid_embeddings(vector):
    with pytest.raises(ValueError):
        normalized(vector)


def test_planner_validates_deduplicates_bounds_and_caches(tmp_path):
    ws = Workspace.create(tmp_path,"scene")
    scene = {"narration":"ঢেউ কেন হয়", "visual_keyword":"ocean waves"}
    client = Mock()
    client.chat.completions.create.return_value.choices = [SimpleNamespace(message=SimpleNamespace(
        content=json.dumps({"context":"Ocean waves approach a beach", "queries":["Ocean Waves","beach surf","extra"]})))]
    settings = Settings(stock_max_queries=2)
    plan = search.plan_scene(scene,settings,ws,1,client)
    assert plan["queries"] == ["ocean waves","beach surf"]
    assert search.plan_scene(scene,settings,ws,1,client) == plan
    assert client.chat.completions.create.call_count == 1
    search.plan_scene({**scene,"narration":"New context"},settings,ws,1,client)
    assert client.chat.completions.create.call_count == 2


def test_planner_failure_is_safe_and_not_cached(tmp_path, caplog):
    ws = Workspace.create(tmp_path,"scene")
    client = Mock()
    client.chat.completions.create.side_effect = RuntimeError("PRIVATE provider exception")
    scene = {"visual_keyword":"ocean waves","narration":"Ocean narration"}
    assert search.plan_scene(scene,Settings(),ws,1,client)["queries"] == ["ocean waves"]
    assert "PRIVATE" not in caplog.text
    assert not ws.path("search/scene_01_plan.json").exists()
    for invalid in ({"context":"x","queries":"bad"},{"context":"","queries":[]},[]):
        with pytest.raises(ValueError):
            search.validate_plan(invalid,scene,3)


def test_weighted_ranking_ties_quality_and_missing_metadata():
    settings = Settings(stock_search_mode="intelligent")
    clips = [clip(1,description="mountain"),clip(2,"pixabay"),clip(3,width=80,height=50)]
    plan = {"queries":["ocean waves"]}
    result = search.rank_candidates(clips,plan,settings,{"pexels:1":.1,"pixabay:2":1})
    assert [c.video_id for c in result] == ["2","1"]
    ranking = result[0].ranking
    assert ranking["total"] == pytest.approx(.45+.2+.15+.1+.05)
    assert search.public_ranking(ranking) == ranking
    assert search.public_ranking({**ranking,"total":float("nan")}) is None
    assert search.public_ranking({**ranking,"total":.01}) is None
    tied = search.rank_candidates([clip("b"),clip("a")],plan,settings,{"pexels:a":1,"pexels:b":1})
    assert tied[0].video_id == "a"
    missing = search.rank_candidates([clip(1,description="")],plan,settings,{"pexels:1":1})[0]
    assert missing.ranking["components"]["semantic"] == 0
    assert missing.ranking["components"]["keyword"] == 0
    portrait = search.rank_candidates([clip(1,width=1080,height=1920)],plan,settings,{})[0]
    assert portrait.ranking["components"]["aspect"] < .4
    same = search.rank_candidates([clip(1)],plan,settings,{},previous=clip(0))[0]
    different = search.rank_candidates([clip(1)],plan,settings,{},previous=replace(clip(0),fps=10))[0]
    assert same.ranking["components"]["continuity"] > different.ranking["components"]["continuity"]


def test_both_providers_pool_once_deduplicate_and_exclude_used(tmp_path,monkeypatch):
    ws = Workspace.create(tmp_path,"scene")
    monkeypatch.setattr(search,"plan_scene",Mock(return_value={"context":"ocean","queries":["ocean","beach"]}))
    p = Mock(return_value=[clip(1,description="mountain"),clip(3)])
    q = Mock(return_value=[clip(2,"pixabay")])
    monkeypatch.setattr(broll,"search_pexels",p)
    monkeypatch.setattr(broll,"search_pixabay",q)
    result = search.intelligent_candidates({"narration":"ocean"},1,
        Settings(stock_search_mode="intelligent",pexels_api_key="p",pixabay_api_key="q"),
        ws,{("pexels","3")},embedder=FakeEmbedder())
    assert result[0].provider == "pixabay"
    assert len(result) == 2 and p.call_count == q.call_count == 2


def test_local_candidates_are_ranked_before_online_search(tmp_path, monkeypatch):
    ws = Workspace.create(tmp_path, "local-rank")
    monkeypatch.setattr(search, "plan_scene", Mock(return_value={"context": "cargo ships",
        "queries": ["cargo ship"]}))
    local = clip("local-1", "pexels", "cargo ship at port")
    local.library_file = "free-stock-video/cargo-ship.mp4"
    local_search = Mock(return_value=[local])
    monkeypatch.setattr("pipeline.local_library.search_local", local_search)
    online = clip("online-1", "pixabay", "cargo ship at sea")
    pexels = Mock(return_value=[])
    pixabay = Mock(return_value=[online])
    monkeypatch.setattr(broll, "search_pexels", pexels)
    monkeypatch.setattr(broll, "search_pixabay", pixabay)

    result = search.intelligent_candidates({"narration": "cargo ships"}, 1,
        Settings(stock_search_mode="intelligent", pixabay_api_key="q", stock_max_candidates=2),
        ws, set(), embedder=FakeEmbedder())

    assert local_search.call_count == 1
    assert [item.video_id for item in result] == ["local-1"]
    assert all(item.ranking and item.ranking["components"] for item in result)
    assert pexels.call_count == pixabay.call_count == 0


def test_intelligent_search_uses_online_when_library_has_no_match(tmp_path, monkeypatch):
    ws = Workspace.create(tmp_path, "online-after-local-miss")
    monkeypatch.setattr(search, "plan_scene", Mock(return_value={"context": "ocean",
        "queries": ["ocean"]}))
    local = Mock(return_value=[])
    monkeypatch.setattr("pipeline.local_library.search_local", local)
    online = clip("online-1", "pixabay", "ocean waves")
    pexels = Mock(return_value=[])
    pixabay = Mock(return_value=[online])
    monkeypatch.setattr(broll, "search_pexels", pexels)
    monkeypatch.setattr(broll, "search_pixabay", pixabay)

    result = search.intelligent_candidates({"narration": "ocean"}, 1,
        Settings(stock_search_mode="intelligent", pexels_api_key="p", pixabay_api_key="q"),
        ws, set(), embedder=FakeEmbedder())

    assert [item.video_id for item in result] == ["online-1"]
    assert local.call_count == pexels.call_count == pixabay.call_count == 1
    assert result[0].ranking is not None


def test_intelligent_rank_version_changes_for_local_priority():
    assert search.search_options(Settings(stock_search_mode="standard"))["ranking_version"] == 1
    assert search.search_options(Settings(stock_search_mode="intelligent"))["ranking_version"] == 2


def test_intelligent_download_fallback_reuses_ranked_pool(tmp_path,monkeypatch):
    ws = Workspace.create(tmp_path,"scene")
    candidates = Mock(return_value=[clip(1),clip(2,"pixabay")])
    monkeypatch.setattr(search,"intelligent_candidates",candidates)
    monkeypatch.setattr("pipeline.stock_embeddings.LocalEmbedder",Mock())
    download = Mock(side_effect=lambda url,path:path.write_bytes(b"video"))
    monkeypatch.setattr(broll,"download",download)
    monkeypatch.setattr(broll,"probe",Mock(side_effect=[RuntimeError("bad video"),
        {"streams":[{"codec_type":"video","width":1280,"height":720}]}]))
    records = broll.source_broll({"scenes":[{"visual_keyword":"ocean"}]},
        Settings(stock_search_mode="intelligent",pexels_api_key="p"),ws)
    assert candidates.call_count == 1 and download.call_count == 2
    assert records[0]["provider"] == "pixabay"
    assert "PRIVATE" not in ws.sources.read_text()


def test_failed_local_ranked_clip_falls_through_to_online(monkeypatch, tmp_path):
    from pipeline import local_library
    ws = Workspace.create(tmp_path, "local-then-online")
    local = clip("local-bad", "pexels", "ocean waves")
    local.library_file = "free-stock-video/bad.mp4"
    online = clip("online-good", "pixabay", "ocean waves")
    monkeypatch.setattr("pipeline.stock_embeddings.LocalEmbedder", Mock())
    monkeypatch.setattr(search, "intelligent_candidates", Mock(return_value=[local]))
    monkeypatch.setattr(local_library, "search_local", Mock(return_value=[local]))
    monkeypatch.setattr(broll, "search_pexels", Mock(return_value=[]))
    monkeypatch.setattr(broll, "search_pixabay", Mock(return_value=[online]))
    monkeypatch.setattr(broll, "download_visual", lambda clip, index, settings, workspace:
        workspace.clip(index).write_bytes(b"bad" if clip.library_file else b"good"))
    monkeypatch.setattr(broll, "probe", lambda path: {"streams": [{"codec_type": "video",
        "width": 320 if path.read_bytes() == b"bad" else 1280,
        "height": 180 if path.read_bytes() == b"bad" else 720}], "format": {"duration": "10"}})

    records = broll.source_broll({"scenes": [{"visual_keyword": "ocean waves"}]},
        Settings(stock_search_mode="intelligent", pexels_api_key="p", pixabay_api_key="q",
                 fallback_cards=False, target_duration=5), ws)

    assert records[0]["provider"] == "pixabay"
    assert records[0]["video_id"] == "online-good"


def test_intelligent_uses_unsplash_only_when_no_video_candidates(tmp_path,monkeypatch):
    ws = Workspace.create(tmp_path,"scene")
    monkeypatch.setattr(search,"plan_scene",Mock(return_value={"context":"ocean","queries":["ocean"]}))
    monkeypatch.setattr(broll,"search_pexels",Mock(return_value=[]))
    monkeypatch.setattr(broll,"search_pixabay",Mock(return_value=[]))
    unsplash = Mock(return_value=[clip(9,"unsplash",description="ocean photo",width=4000,height=3000)])
    monkeypatch.setattr(broll,"search_unsplash",unsplash)
    settings = Settings(stock_search_mode="intelligent",pexels_api_key="p",
                        pixabay_api_key="q",unsplash_access_key="u")
    result = search.intelligent_candidates({"narration":"ocean"},1,settings,ws,set(),embedder=FakeEmbedder())
    assert [c.provider for c in result] == ["unsplash"] and unsplash.call_count == 1


def test_intelligent_available_video_never_queries_unsplash(tmp_path,monkeypatch):
    ws = Workspace.create(tmp_path,"scene")
    monkeypatch.setattr(search,"plan_scene",Mock(return_value={"context":"ocean","queries":["ocean"]}))
    monkeypatch.setattr(broll,"search_pexels",Mock(return_value=[clip(1)]))
    monkeypatch.setattr(broll,"search_pixabay",Mock(return_value=[]))
    unsplash = Mock()
    monkeypatch.setattr(broll,"search_unsplash",unsplash)
    result = search.intelligent_candidates({"narration":"ocean"},1,
        Settings(stock_search_mode="intelligent",pexels_api_key="p",unsplash_access_key="u"),
        ws,set(),embedder=FakeEmbedder())
    assert result[0].provider == "pexels"
    unsplash.assert_not_called()


def test_mode_change_invalidates_broll_and_settings_are_explicit(tmp_path):
    ws = Workspace.create(tmp_path,"scene")
    script = {"scenes":[{"narration":"ocean","visual_keyword":"ocean"}]}
    write_json(ws.script,script)
    write_json(ws.sources,[{"scene_index":1,"file":"clips/scene_01.mp4"}]); ws.clip(1).touch()
    before = Settings()
    write_json(ws.path("broll_inputs.json"),search.broll_inputs(script,before))
    assert ws.done("broll",tmp_path,render_fingerprint(before),search.broll_settings(before))
    after = replace(before,stock_search_mode="intelligent")
    assert not ws.done("broll",tmp_path,render_fingerprint(after),search.broll_settings(after))
    args = cli.parser().parse_args(["topic","--stock-search-mode","intelligent","--stock-max-candidates","12"])
    saved = Settings.load(None,cli.settings_overrides(args),{"STOCK_SEARCH_MODE":"standard"})
    assert saved.stock_search_mode == "intelligent" and saved.stock_max_candidates == 12
    with pytest.raises(ValueError):
        replace(before,stock_max_candidates=100)


def test_missing_local_model_is_actionable(tmp_path):
    with pytest.raises(RuntimeError,match="requirements-search"):
        LocalEmbedder(tmp_path)


def test_standard_mode_ignores_intelligent_only_settings():
    before, after = Settings(), Settings(stock_max_candidates=12, stock_search_model="other")
    assert search.search_options(before) == search.search_options(after)
    assert render_fingerprint(before) == render_fingerprint(after)

def test_coverr_joins_the_intelligent_video_pool(tmp_path, monkeypatch):
    ws = Workspace.create(tmp_path, "coverr-rank")
    monkeypatch.setattr(search, "plan_scene", Mock(return_value={"context": "city night",
        "queries": ["city night"]}))
    monkeypatch.setattr("pipeline.local_library.search_local", Mock(return_value=[]))
    monkeypatch.setattr(broll, "search_pexels", Mock(return_value=[]))
    monkeypatch.setattr(broll, "search_pixabay", Mock(return_value=[]))
    coverr = clip("coverr-1", "coverr", "city street at night")
    monkeypatch.setattr(broll, "search_coverr", Mock(return_value=[coverr]))
    monkeypatch.setattr(broll, "search_commons", Mock(return_value=[]))
    monkeypatch.setattr(broll, "search_archive", Mock(return_value=[]))

    result = search.intelligent_candidates({"narration": "city night"}, 1,
        Settings(stock_search_mode="intelligent", coverr_api_key="c"),
        ws, set(), embedder=FakeEmbedder())

    assert [item.provider for item in result] == ["coverr"]
    assert result[0].ranking is not None


def test_intelligent_prefilters_history_and_used_ids(tmp_path, monkeypatch):
    ws = Workspace.create(tmp_path, "history")
    monkeypatch.setattr(search, "plan_scene", Mock(return_value={"context": "ocean",
                                                                "queries": ["ocean"]}))
    monkeypatch.setattr(broll, "search_pexels", Mock(return_value=[clip(1), clip(2)]))
    monkeypatch.setattr(broll, "search_pixabay", Mock(return_value=[]))
    session = dedupe.DedupeSession(dedupe.History([
        {"provider": "pexels", "video_id": "1", "used_at": 10}]))

    with pytest.raises(RuntimeError, match="No unused footage candidates"):
        search.intelligent_candidates(
            {"narration": "ocean"}, 1,
            Settings(stock_search_mode="intelligent", pexels_api_key="p", pixabay_api_key="q"),
            ws, {("pexels", "2")}, embedder=FakeEmbedder(), dedupe=session)
