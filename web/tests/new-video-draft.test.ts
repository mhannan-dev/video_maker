import {afterEach,describe,expect,test,vi} from "vitest";
import {clearDraft,DRAFT_STORAGE_KEY,DRAFT_VERSION,readDraft,writeDraft,type StoredDraft} from "@/lib/new-video-draft";

const draft:StoredDraft={version:DRAFT_VERSION,topic:"Ocean waves",language:"bn",provider:"edge",chooseProvider:false,voiceoverEnabled:true,stockSearchMode:"standard",visualGenerationMode:"off",duration:15,format:"landscape",resolution:"1080p",effectsMode:"subtle",frameRate:30,frameFit:"auto",voice:"bn-BD-NabanitaNeural",bgm:"random",subtitlesEnabled:false,subtitleStyle:"outline",subtitlePosition:"bottom",subtitleSize:"medium",subtitleColor:"white",subtitleHighlightColor:"yellow",subtitleWords:2,burnSubtitles:false,presetId:null};

afterEach(()=>{vi.restoreAllMocks();});

describe("new video draft storage",()=>{
  test("a written draft reads back with the same values",()=>{
    writeDraft(draft);
    expect(readDraft(draft)).toEqual(draft);
  });

  test("no stored draft returns null",()=>{
    expect(readDraft(draft)).toBeNull();
  });

  test("invalid JSON and the wrong version return null",()=>{
    localStorage.setItem(DRAFT_STORAGE_KEY,"{not json");
    expect(readDraft(draft)).toBeNull();
    localStorage.setItem(DRAFT_STORAGE_KEY,JSON.stringify({...draft,version:DRAFT_VERSION+1}));
    expect(readDraft(draft)).toBeNull();
  });

  test("unknown enum values and out-of-range numbers fall back",()=>{
    const fallback:StoredDraft={...draft,topic:"Fallback topic",language:"en",format:"square",resolution:"720p",effectsMode:"off",frameRate:24,frameFit:"blur",duration:10,subtitleWords:5,presetId:"calm"};
    localStorage.setItem(DRAFT_STORAGE_KEY,JSON.stringify({...draft,language:"xx",format:"wide",resolution:"4k",effectsMode:"loud",frameRate:99,frameFit:"stretch",duration:9999,subtitleWords:0,topic:42,presetId:7}));
    expect(readDraft(fallback)).toEqual(fallback);
  });

  test("a throwing localStorage is ignored by write, read and clear",()=>{
    vi.spyOn(Storage.prototype,"setItem").mockImplementation(()=>{throw new Error("quota");});
    expect(()=>writeDraft(draft)).not.toThrow();
    vi.restoreAllMocks();

    vi.spyOn(Storage.prototype,"getItem").mockImplementation(()=>{throw new Error("blocked");});
    expect(readDraft(draft)).toBeNull();
    vi.restoreAllMocks();

    vi.spyOn(Storage.prototype,"removeItem").mockImplementation(()=>{throw new Error("blocked");});
    expect(()=>clearDraft()).not.toThrow();
  });
});
