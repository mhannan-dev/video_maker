from dataclasses import replace
from unittest.mock import Mock

import pytest

from pipeline import broll, cli, dedupe
from pipeline.config import Settings
from pipeline.effects import (cutaway_path, key_phrase, motion_filter, public_cutaway,
                              scene_command, source_cutaways, write_key_text)
from pipeline.render import render_fingerprint
from pipeline.script_gen import generate_script, validate_script
from pipeline.stock_search import broll_inputs, broll_settings
from pipeline.workspace import Workspace, write_json


def credit(identifier="2"):
    return dict(provider="pexels", video_id=identifier, page_url=f"https://www.pexels.com/video/{identifier}/",
                author="Creator", keyword="ocean detail", license_url=broll.LICENSE_URLS["pexels"])


def test_effects_config_cli_and_validation():
    assert Settings().effects_mode == "off"
    assert Settings.load(None, environ={"EFFECTS_MODE":"subtle"}).effects_mode == "subtle"
    args = cli.parser().parse_args(["Ocean", "--effects", "subtle"])
    assert cli.settings_overrides(args)["effects_mode"] == "subtle"
    assert cli.settings_overrides(cli.parser().parse_args(["Ocean"]))["effects_mode"] is None
    with pytest.raises(ValueError, match="EFFECTS_MODE"):
        Settings(effects_mode="loud")
    with pytest.raises(SystemExit):
        cli.parser().parse_args(["Ocean", "--effects", "loud"])


def test_effects_preflight_requires_libass_without_captions(monkeypatch):
    monkeypatch.setattr(cli, "ffmpeg_available", lambda:True)
    monkeypatch.setattr(cli, "ffprobe_available", lambda:True)
    monkeypatch.setattr(cli, "has_subtitles_filter", lambda:False)
    settings=Settings(language="en",effects_mode="subtle",subtitles_enabled=False,
                      voiceover_enabled=False,deepseek_api_key="fake",pexels_api_key="fake")
    with pytest.raises(RuntimeError,match="libass"):
        cli.preflight(settings)
    # Text cards also need libass, so turn them off to isolate the effects rule.
    cli.preflight(replace(settings,effects_mode="off",fallback_cards=False))


def test_script_fields_are_optional_and_bounded():
    script={"title":"Ocean", "scenes":[{"narration":"Ocean waves", "visual_keyword":"ocean"}]}
    assert validate_script(script)==[]
    for field in ("key_text","cutaway_keyword"):
        for value in (None, "", "x"*61):
            bad={"title":"Ocean","scenes":[{**script["scenes"][0],field:value}]}
            assert any(field in error for error in validate_script(bad))
    assert key_phrase({"key_text":r"{\pos(1,2)}hello\Nworld"}) == "pos(1,2) hello Nworld"
    assert len(key_phrase({"narration":"x"*100})) == 60


@pytest.mark.parametrize("mode",["off","subtle"])
def test_script_prompt_requests_effect_fields_only_when_enabled(mode,tmp_path):
    import json
    from types import SimpleNamespace
    client=Mock()
    payload={"title":"Ocean","scenes":[{"narration":" ".join(["waves"]*12),"visual_keyword":"ocean"}]}
    client.chat.completions.create.return_value=SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(payload)))])
    generate_script("Ocean",Settings(language="en",target_duration=5,deepseek_api_key="fake",effects_mode=mode),
                    Workspace.create(tmp_path,"script"),client)
    prompt=client.chat.completions.create.call_args.kwargs["messages"][0]["content"]
    assert ('"key_text"' in prompt)==(mode=="subtle")
    assert ('"cutaway_keyword"' in prompt)==(mode=="subtle")


def test_cutaway_credit_drops_private_fields_and_rejects_signed_urls():
    assert public_cutaway({**credit(),"download_url":"PRIVATE","file":"PRIVATE"}) == credit()
    assert public_cutaway({**credit(),"page_url":"https://example.com/?token=private"}) is None
    assert public_cutaway({**credit(),"provider":"unsplash"}) is None
    assert public_cutaway({**credit(),"page_url":"https://[invalid"}) is None


def test_cutaways_are_bounded_distinct_and_optional(monkeypatch,tmp_path):
    workspace=Workspace.create(tmp_path,"effects")
    scenes=[{"narration":"Ocean", "visual_keyword":"ocean", "cutaway_keyword":"waves"}]*5
    records=[{} for _ in scenes]
    clip=broll.Clip("pexels","2",credit()["page_url"],"Creator","waves","https://private.test/2",1280,720)
    search=Mock(side_effect=lambda *args:[clip,replace(clip,video_id=str(search.call_count+2),page_url=f"https://www.pexels.com/video/{search.call_count+2}/")])
    monkeypatch.setattr(broll,"stock_providers",lambda settings:(("fake",search),("",search)))
    monkeypatch.setattr(broll,"download",lambda url,path:path.write_bytes(b"video"))
    monkeypatch.setattr("pipeline.effects.probe",lambda path:{"streams":[{"codec_type":"video","width":1280,"height":720}]})
    used={("pexels","2")}
    source_cutaways({"scenes":scenes},Settings(effects_mode="subtle",target_duration=20),workspace,records,used)
    assert search.call_count==3
    assert [i for i,item in enumerate(records,1) if "cutaway" in item]==[1,3,5]
    assert len({item["cutaway"]["video_id"] for item in records if "cutaway" in item})==3
    assert all("download_url" not in item.get("cutaway",{}) for item in records)
    search.side_effect=ConnectionError("provider offline")
    records=[{} for _ in scenes]
    source_cutaways({"scenes":scenes},Settings(effects_mode="subtle"),workspace,records,set())
    assert not any("cutaway" in item for item in records)


def test_failed_cutaway_download_keeps_main(monkeypatch,tmp_path):
    workspace=Workspace.create(tmp_path,"effects")
    workspace.clip(1).write_bytes(b"main")
    clip=broll.Clip("pexels","2",credit()["page_url"],"Creator","waves","https://private.test/2",1280,720)
    monkeypatch.setattr(broll,"stock_providers",lambda settings:(("fake",lambda *args:[clip]),))
    monkeypatch.setattr(broll,"download",Mock(side_effect=OSError("download failed")))
    records=[{}]
    source_cutaways({"scenes":[{"visual_keyword":"ocean"}]},Settings(effects_mode="subtle"),workspace,records,set())
    assert records==[{}] and workspace.clip(1).read_bytes()==b"main"
    assert not cutaway_path(workspace,1).exists()


def test_cutaway_uses_local_library_before_online_search(monkeypatch,tmp_path):
    from pipeline import local_library
    workspace=Workspace.create(tmp_path,"local-cutaway")
    main=broll.Clip("pexels","main",credit()["page_url"],"Creator","ocean","https://example.com/main",1280,720)
    candidate=broll.Clip("local","local-cut","","Creator","waves",
        "C:/library/cutaway.mp4",1280,720,license_name="Unknown licence",
        license_id="unknown",attribution="check")
    candidate.library_file="free-stock-video/waves.mp4"
    monkeypatch.setattr(local_library,"search_local",lambda *_:[candidate])
    online=Mock(side_effect=AssertionError("online cutaway search should not run"))
    monkeypatch.setattr(broll,"stock_providers",lambda _settings:(("key",online),("key",online)))
    monkeypatch.setattr(broll,"fetch_visual",lambda _clip,target:target.write_bytes(b"local cutaway"))
    monkeypatch.setattr("pipeline.effects.probe",lambda _path:{"streams":[{"codec_type":"video",
        "width":1280,"height":720}]})
    records=[{"kind":"video"}]

    source_cutaways({"scenes":[{"visual_keyword":"ocean","cutaway_keyword":"waves"}]},
        Settings(effects_mode="subtle",target_duration=10),workspace,records,{("pexels","main")})

    assert records[0]["cutaway"]["video_id"]=="local-cut"
    assert records[0]["cutaway"]["library_file"]=="free-stock-video/waves.mp4"
    assert cutaway_path(workspace,1).read_bytes()==b"local cutaway"
    online.assert_not_called()


def test_effects_resume_requires_matching_inputs_and_recorded_media(tmp_path):
    workspace=Workspace.create(tmp_path,"effects")
    script={"title":"Ocean","scenes":[{"narration":"Ocean waves","visual_keyword":"ocean"}]}
    write_json(workspace.script,script)
    workspace.clip(1).touch()
    write_json(workspace.sources,[{"scene_index":1}])
    plain=Settings(language="en")
    subtle=replace(plain,effects_mode="subtle")
    assert workspace.done("broll",render_options=render_fingerprint(plain),broll_options=broll_settings(plain))
    assert not workspace.done("broll",render_options=render_fingerprint(subtle),broll_options=broll_settings(subtle))
    write_json(workspace.path("broll_inputs.json"),broll_inputs(script,subtle))
    assert workspace.done("broll",render_options=render_fingerprint(subtle),broll_options=broll_settings(subtle))
    write_json(workspace.sources,[{"scene_index":1,"cutaway":credit()}])
    assert not workspace.done("broll",render_options=render_fingerprint(subtle),broll_options=broll_settings(subtle))
    cutaway_path(workspace,1).touch()
    assert workspace.done("broll",render_options=render_fingerprint(subtle),broll_options=broll_settings(subtle))
    assert not workspace.done("broll",render_options=render_fingerprint(plain),broll_options=broll_settings(plain))
    no_captions=replace(subtle,subtitles_enabled=False)
    assert render_fingerprint(no_captions)!=render_fingerprint(replace(no_captions,sub_font="Custom Font"))


@pytest.mark.parametrize("rate",[24,25,30,60])
def test_motion_fade_cutaway_commands_preserve_duration(rate):
    settings=Settings(effects_mode="subtle",frame_rate=rate)
    args=scene_command("main.mp4","cut.mp4","out.mp4",5,settings,3,"render/key_03.ass")
    graph=args[args.index("-filter_complex")+1]
    assert f"fps={rate}" in graph and "d=1" in graph
    assert "overlay=" in graph and "trim=duration=1.500000" in graph
    assert "fade=t=out:st=4.820000" in graph and "ass=render/key_03.ass" in graph
    assert args[args.index("-t")+1]=="5"
    assert len({motion_filter((1280,720),rate,5,index) for index in range(1,5)})==4
    short=scene_command("a","b","c",2,settings,1)
    assert "overlay=" not in short[short.index("-filter_complex")+1]


def test_bangla_key_text_is_literal_and_avoids_top_captions(tmp_path):
    workspace=Workspace.create(tmp_path,"effects")
    settings=Settings(effects_mode="subtle",language="bn",sub_position="top")
    name=write_key_text({"key_text":"সমুদ্রের ঢেউ {\\pos(0,0)}"},1,5,settings,workspace)
    text=workspace.path(name).read_text(encoding="utf-8")
    assert "সমুদ্রের" in text and "Noto Sans Bengali" in text
    assert r"\fad(150,200)" in text and r"\move(960,768,960,756,0,250)" in text
    assert r"{\pos(0,0)}" not in text


def test_scene_command_never_loops_and_applies_fill_before_effects():
    from pipeline.scene_fill import scene_fill_plan
    settings=Settings(effects_mode="subtle",video_format="vertical")
    plan=scene_fill_plan(8,3,fill_length=2)
    args=scene_command("main.mp4","cut.mp4","out.mp4",8,settings,1,"render/key_01.ass",
                       plan=plan,fill="fill.mp4",fits={"main":"blur","fill":"crop"})
    assert "-stream_loop" not in args
    assert args[:6]==["-i","main.mp4","-i","fill.mp4","-i","cut.mp4"]
    graph=args[args.index("-filter_complex")+1]
    assert graph.index("concat=n=2")<graph.index("tpad=")<graph.index("zoompan=")<graph.index("overlay=eof")
    assert graph.index("overlay=eof")<graph.index("ass=render/key_01.ass")<graph.index("fade=t=in")
    assert "[2:v]trim=duration=" in graph and "boxblur" in graph

def test_cutaway_can_use_a_coverr_candidate(monkeypatch, tmp_path):
    from pipeline import broll, effects, local_library
    from pipeline.config import Settings
    from pipeline.workspace import Workspace
    candidate = broll.Clip("coverr", "coverr-cut", "", "Creator", "city night",
        "https://cdn.coverr.co/cut.mp4?token=signed", 1280, 720, duration=4,
        license_name="Coverr License", license_id="coverr-license",
        attribution="required", license_url="https://coverr.co/license")
    monkeypatch.setattr(local_library, "search_local", lambda *_: [])
    monkeypatch.setattr(broll, "search_pexels", lambda *_: [])
    monkeypatch.setattr(broll, "search_pixabay", lambda *_: [])
    monkeypatch.setattr(broll, "search_coverr", lambda *_: [candidate])
    monkeypatch.setattr(broll, "fetch_visual", lambda _clip, target: target.write_bytes(b"cutaway"))
    monkeypatch.setattr(effects, "probe", lambda _path: {"streams": [
        {"codec_type": "video", "width": 1280, "height": 720}]})
    workspace = Workspace.create(tmp_path, "coverr-cutaway")
    script = {"scenes": [{"visual_keyword": "city night"}, {"visual_keyword": "skyline"}]}
    records = [{"provider": "pexels"}, {"provider": "pexels"}]
    effects.source_cutaways(script, Settings(effects_mode="subtle", target_duration=20,
        voiceover_enabled=False, coverr_api_key="c"), workspace, records, set())
    assert records[0]["cutaway"]["provider"] == "coverr"
    assert records[0]["cutaway"]["license_id"] == "coverr-license"


def test_cutaway_rejects_duplicate_signature_and_uses_the_next(monkeypatch, tmp_path):
    workspace = Workspace.create(tmp_path, "effects-history")
    first = broll.Clip("pexels", "2", credit()["page_url"], "Creator", "waves",
                       "https://private.test/2", 1280, 720)
    second = broll.Clip("pexels", "3", credit("3")["page_url"], "Creator", "waves",
                        "https://private.test/3", 1280, 720)
    old_signature = {"v": 1, "hashes": ["a" * 16, "b" * 16, "c" * 16]}
    new_signature = {"v": 1, "hashes": ["d" * 16, "e" * 16, "f" * 16]}
    monkeypatch.setattr(broll, "stock_providers",
                        lambda settings: (("key", lambda *args: [first, second]),))
    monkeypatch.setattr(broll, "fetch_visual",
                        lambda clip, target: target.write_bytes(clip.video_id.encode()))
    monkeypatch.setattr("pipeline.effects.probe",
                        lambda path: {"streams": [{"codec_type": "video",
                                                   "width": 1280, "height": 720}]})
    monkeypatch.setattr(dedupe, "signature_for", lambda target, duration=None:
                        old_signature if target.read_bytes() == b"2" else new_signature)
    session = dedupe.DedupeSession(dedupe.History([
        {"provider": "old", "video_id": "old", "used_at": 10,
         "signature": old_signature}]))
    records = [{"kind": "video"}]

    source_cutaways({"scenes": [{"visual_keyword": "ocean", "cutaway_keyword": "waves"}]},
                    Settings(effects_mode="subtle", target_duration=10), workspace, records,
                    {("pexels", "main")}, dedupe=session)

    assert records[0]["cutaway"]["video_id"] == "3"
    assert records[0]["cutaway"]["signature"] == new_signature
    assert "repeated" not in records[0]["cutaway"]
