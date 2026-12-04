"""Exercise the production effect renderer using synthetic media only."""
from pathlib import Path
import subprocess

import pytest

from pipeline.config import Settings
from pipeline.effects import cutaway_path
from pipeline.media import ffmpeg_available, ffprobe_available, has_subtitles_filter, probe, run_ffmpeg
from pipeline.render import render_video
from pipeline.workspace import Workspace, write_json

pytestmark=pytest.mark.integration
ROOT=Path(__file__).resolve().parents[2]


def frame(path,time,width,height):
    return subprocess.run(["ffmpeg","-v","error","-ss",str(time),"-i",str(path),
        "-frames:v","1","-pix_fmt","rgb24","-f","rawvideo","pipe:1"],capture_output=True,check=True).stdout


@pytest.mark.parametrize("rate,canvas,narration,captions",[
    (24,"landscape",True,True), (30,"vertical",False,False), (60,"square",True,False),
])
def test_real_effects_motion_fades_text_cutaway_and_timing(tmp_path,rate,canvas,narration,captions):
    if not(ffmpeg_available() and ffprobe_available() and has_subtitles_filter()):
        pytest.skip("FFmpeg/ffprobe/libass required")
    workspace=Workspace.create(tmp_path/"temp","effects")
    script={"title":"Effects","scenes":[{"narration":"সমুদ্রের ঢেউ", "visual_keyword":"ocean", "key_text":"সমুদ্রের ঢেউ"},
                                         {"narration":"প্রকৃতির সৌন্দর্য", "visual_keyword":"nature"}]}
    write_json(workspace.script,script)
    write_json(workspace.durations,[4,4])
    for index in (1,2):
        run_ffmpeg(["-f","lavfi","-i","color=c=blue:s=320x180:r=25,drawgrid=w=32:h=32:t=2:c=white",
                    "-t","1","-c:v","libx264","-pix_fmt","yuv420p",str(workspace.clip(index))])
    run_ffmpeg(["-f","lavfi","-i","color=c=red:s=320x180:r=25","-t","2","-c:v","libx264",
                "-pix_fmt","yuv420p",str(cutaway_path(workspace,1))])
    write_json(workspace.sources,[{"scene_index":1,"cutaway":dict(provider="pexels",video_id="2",
        author="Test",keyword="ocean",page_url="https://www.pexels.com/video/2/",
        license_url="https://www.pexels.com/license/")},{"scene_index":2}])
    if narration:
        run_ffmpeg(["-f","lavfi","-i","sine=frequency=440:sample_rate=48000","-t","8",str(workspace.voiceover)])
    if captions:
        workspace.subtitles.write_text("1\n00:00:00,500 --> 00:00:03,500\nসুন্দর সমুদ্র\n",encoding="utf-8")
    settings=Settings(effects_mode="subtle",language="bn",frame_rate=rate,video_format=canvas,
                      output_resolution="720p",voiceover_enabled=narration,subtitles_enabled=captions,bgm_disabled=True)
    output=render_video(script,settings,workspace,tmp_path/"out",tmp_path/"bgm",ROOT/"assets/fonts")
    metadata=probe(output)
    video=next(stream for stream in metadata["streams"] if stream["codec_type"]=="video")
    assert (video["width"],video["height"])==settings.resolution
    assert video["r_frame_rate"]==video["avg_frame_rate"]==f"{rate}/1"
    assert abs(float(video["duration"])-8)<=1/rate+1e-6
    assert len([stream for stream in metadata["streams"] if stream["codec_type"]=="audio"])==int(narration)
    width,height=settings.resolution
    dark=frame(output,0,width,height)
    main=frame(output,0.8,width,height)
    moved=frame(output,1.8,width,height)
    cut=frame(output,2.3,width,height)
    restored=frame(output,3.6,width,height)
    assert sum(dark)<sum(main)*0.2
    assert main!=moved  # Static grid moves under the camera transform.
    offset=(height//2*width+width//2)*3
    assert cut[offset]>180 and cut[offset+2]<80  # Related red cutaway at midpoint.
    assert restored[offset+2]>restored[offset]  # Main blue footage returns.
    # White key text remains legible over the otherwise solid-red cutaway.
    assert any(all(channel>210 for channel in cut[(y*width+x)*3:(y*width+x)*3+3])
               for y in range(int(height*.09),int(height*.25),3) for x in range(width//4,3*width//4,3))
