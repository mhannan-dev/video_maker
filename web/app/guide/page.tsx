import Link from "next/link";
import {Intro} from "@/components/studio";
import "./guide.css";

/** An exact English control name from the studio, so creators can find it on screen. */
function UI({children}:{children:React.ReactNode}){
  return <strong className="ui-label" lang="en">{children}</strong>;
}

type Step={title:React.ReactNode;body:React.ReactNode};

const STEPS:Step[]=[
  {title:<>সাইডবার থেকে <UI>Generate Video</UI> খুলুন</>,
   body:<>বাম দিকের sidebar-এ <UI>Generate Video</UI>-তে click করুন। এখানেই পুরো video-র settings এক form-এ থাকে।</>},
  {title:<>একটা topic লিখুন, বা নিজের script দিন</>,
   body:<><UI>What&apos;s your video about?</UI> box-এ আপনার topic লিখুন: কী বলবেন, কার জন্য, আর শেষটা কেমন হবে। Idea না এলে <UI>Try an example</UI> থেকে একটা chip বেছে নিন। Topic থেকেই studio নিজে story / voiceover script, narration আর stock B-roll footage বানায়। নিজের লেখা narration থাকলে নিচের <UI>Your own media</UI> খুলে <UI>Write your own script</UI> বেছে নিন; তখন topic box লুকিয়ে যায়।</>},
  {title:<>নিজের script, voice আর clip</>,
   body:<><UI>Your own media</UI> খুললে <UI>Write your own script</UI> দিয়ে নিজের narration paste করে <UI>Split into scenes</UI> চাপুন। প্রতিটি scene-এর <UI>Scene 1 visual keyword</UI> এভাবে বদলাতে পারবেন। কোনো scene-এ নিজের video থাকলে <UI>Add your clip</UI> দিয়ে upload করুন, আর তার শব্দ রাখতে চাইলে <UI>Keep clip sound</UI> tick দিন। পুরো script-এর এক recording দিতে <UI>Use my voice recording</UI> ব্যবহার করুন; তখন narration TTS নয়, আপনার recording থেকেই হয় আর video-র দৈর্ঘ্যও ওটাই ঠিক করে।</>},
  {title:<>Video-র দৈর্ঘ্য বাছুন</>,
   body:<><UI>How long should your video be?</UI> থেকে কত second-এর video চান সেটা select করুন। লম্বা video-তে topic-এ বেশি character লেখা যায়।</>},
  {title:<>Canvas, resolution আর frame rate</>,
   body:<><UI>Choose your canvas</UI> থেকে format বাছুন (যেমন YouTube-এর জন্য landscape, Shorts/Reels-এর জন্য vertical)। তারপর <UI>Video resolution</UI> আর <UI>Frame rate</UI> ঠিক করুন। ডান দিকের poster preview-তে canvas-এর আকার দেখা যায়।</>},
  {title:<>Footage কোথা থেকে আসবে</>,
   body:<><UI>Stock video search</UI>-এ <UI>Standard search</UI> সবচেয়ে সহজ; intelligent search-এর জন্য আগে <UI>Setup</UI>-এ key লাগবে। কোনো scene-এর stock video না পেলে <UI>Unmatched scene visuals</UI> ঠিক করে দেয় কী দেখাবে: stock photo, text card, অথবা setup থাকলে <UI>Generate an AI image when stock is unavailable</UI> / <UI>Generate an AI video when stock is unavailable</UI>। AI option default-এ off থাকে।</>},
  {title:<><UI>Video effects</UI></>,
   body:<><UI>Off</UI> রাখলে original framing আর simple scene cut থাকে। <UI>Subtle</UI> দিলে হালকা zoom ও pan, fade, animated key text আর মিল থাকলে related cutaway যোগ হয়; render-এ একটু বেশি সময় লাগে।</>},
  {title:<><UI>Voiceover</UI> আর voice</>,
   body:<><UI>Voiceover</UI> on থাকলে <UI>Voice provider</UI> আর <UI>Narration voice</UI> বেছে নিন। Voiceover off করলে video-তে narration থাকবে না, শুধু visuals আর music।</>},
  {title:<><UI>Subtitles</UI> সাজান</>,
   body:<><UI>Subtitles</UI> on করলে <UI>Caption style</UI>, <UI>Caption position</UI>, <UI>Caption size</UI>, <UI>Text colour</UI>, <UI>Highlight colour</UI> আর <UI>Words per caption</UI> বদলাতে পারবেন। <UI>Burn into video</UI> দিলে caption video-র ভিতরেই বসে যায়; না দিলেও আলাদা SRT file পাবেন। <UI>CAPTION PREVIEW</UI>-তে live দেখা যায়।</>},
  {title:<><UI>Background music</UI> যোগ করুন</>,
   body:<>List থেকে একটা track বাছুন (বা <UI>Surprise me · Random track</UI>), অথবা নিজের track আনতে <UI>Use YouTube Audio Library music</UI> খুলুন। YouTube Studio-র Audio Library থেকে MP3 download করে <UI>Audio Library MP3 (up to 20 MB)</UI>-এ select করুন, তারপর <UI>Track title</UI> আর <UI>Artist</UI> লিখুন। Track-এর licence attribution চাইলে <UI>This track requires attribution</UI> tick দিন আর <UI>Attribution text from YouTube</UI>-এ YouTube-এর দেওয়া credit হুবহু paste করুন। শেষে <UI>Import and select track</UI> চাপুন। Video publish করার সময় ওই credit description-এ দিতে ভুলবেন না।</>},
  {title:<><UI>Create video</UI> চাপুন আর progress দেখুন</>,
   body:<><UI>Create video</UI> চাপলে project page খোলে। Script, footage, voiceover, subtitles আর render ধাপগুলো একে একে শেষ হয়; চাইলে <UI>Cancel</UI> করতে পারেন, আর আটকে গেলে <UI>Resume</UI> দিয়ে যেখানে থেমেছিল সেখান থেকে আবার চালান।</>},
  {title:<>Finished video দেখুন ও download করুন</>,
   body:<>শেষ হলে project page-এই video play হয়। <UI>Download MP4</UI> দিয়ে video, আর subtitles থাকলে <UI>Download SRT</UI> দিয়ে caption file নিন। <UI>Quality checks</UI> দেখায় render ঠিক আছে কিনা, আর <UI>Behind the footage</UI>-এ প্রতিটি scene-এর source ও licence থাকে। পরে খুঁজতে <UI>History</UI>-তে যান; সর্বশেষ video <UI>Generate Video</UI> page-এর ডান দিকে <UI>YOUR LATEST VIDEO</UI>-তেও থাকে।</>},
];

const ZINC_SCRIPT = `জিংক আমাদের শরীরের প্রয়োজনীয় একটি খনিজ।

মাংস, মাছ, ডিম ও দুধে জিংক পাওয়া যায়। ডাল ও বাদামেও কিছু জিংক আছে।

আজ খাবারের এই পরিচিত উৎসগুলো এক নজরে দেখে নিই।`;

function ScriptExample(){
  return <section className="panel guide-example" id="zinc-example" lang="bn" aria-labelledby="zinc-example-title">
    <h2 id="zinc-example-title">উদাহরণ: জিংক script থেকে voiceover ও video</h2>
    <p>নিজের লেখা narration থাকলে এই example follow করুন। নিচের ছোট sample-এর জায়গায় আপনার পুরো জিংক script-ও দিতে পারবেন। Guide থেকে text select করে copy করুন; এখানে কিছু লিখলে বা পড়লে video তৈরি হয় না।</p>
    <h3>১. কোন section-এ কী দেবেন</h3>
    <table className="guide-example-table">
      <caption>Generate Video: কোথায় কী দেবেন</caption>
      <thead><tr><th scope="col">কোথায়</th><th scope="col">Field / control</th><th scope="col">এই example-এ দিন</th></tr></thead>
      <tbody>
        <tr><td>Idea</td><td><UI>Video language</UI></td><td>Bangla</td></tr>
        <tr><td>Look and sound</td><td><UI>Choose your canvas</UI></td><td>Vertical · 9:16, Shorts / Reels-এর জন্য</td></tr>
        <tr><td>Look and sound</td><td><UI>Voiceover</UI></td><td>On</td></tr>
        <tr><td>Look and sound</td><td><UI>Choose voice provider</UI> → <UI>Voice provider</UI></td><td>On → ElevenLabs</td></tr>
        <tr><td>Look and sound</td><td><UI>Narration voice</UI></td><td>আপনার পছন্দের Bangla-supported voice</td></tr>
        <tr><td>Look and sound</td><td><UI>Background music</UI></td><td>No music · Voiceover only, প্রথম preview-এর জন্য</td></tr>
        <tr><td>Look and sound</td><td><UI>Subtitles</UI></td><td>On; video-তে লেখা চাইলে <UI>Burn into video</UI> On</td></tr>
        <tr><td>Look and sound</td><td><UI>Video effects</UI></td><td>Subtle</td></tr>
        <tr><td>Extras</td><td><UI>Your own media</UI> → <UI>Write your own script</UI></td><td>খুলুন → On; নিচের sample দিন <UI>Your script</UI>-এ</td></tr>
      </tbody>
    </table>
    <p>Topic দিয়ে নতুন script বানাতে হলে <UI>What&apos;s your video about?</UI>-এ যেমন লিখবেন: “জিংক আছে এমন পরিচিত খাবার নিয়ে বাংলা ভিডিও”। নিজের exact narration ব্যবহার করতে পুরো লেখাটি <UI>Your script</UI>-এ দিন। Scene তৈরি হলে topic box লুকিয়ে যায়।</p>
    <h3>২. Your script-এ paste করার sample</h3>
    <pre className="guide-script-sample" aria-label="জিংক narration sample">{ZINC_SCRIPT}</pre>
    <p>শুধু যে কথাগুলো voice-এ পড়বে সেগুলো paste করুন। তারপর <UI>Split into scenes</UI> চাপুন। সর্বোচ্চ ৮,০০০ character দেওয়া যায়; split করার পর প্রতিটি scene-এর narration দেখে নিন। নমুনার খাবারের তথ্যের সূত্র: <a href="https://ods.od.nih.gov/factsheets/Zinc-consumer/">NIH — Zinc fact sheet</a>।</p>
    <h3>৩. প্রতিটি scene-এর visual keyword ঠিক করুন</h3>
    <p><UI>Scene 1 visual keyword</UI>, <UI>Scene 2 visual keyword</UI> এভাবে প্রতিটি narration-এর সঙ্গে মিলিয়ে English search phrase দিন। Split-এর ফলাফলে scene সংখ্যা আলাদা হতে পারে; নিচেরগুলো মিলিয়ে ব্যবহার করুন।</p>
    <table className="guide-example-table">
      <caption>Narration-এর সঙ্গে clip মিলানোর example</caption>
      <thead><tr><th scope="col">কী বলছেন</th><th scope="col">Visual keyword</th><th scope="col">কী দেখাবেন</th></tr></thead>
      <tbody>
        <tr><td>শুরুর পরিচয়</td><td><code lang="en">healthy food ingredients</code></td><td>টেবিলে বিভিন্ন খাবার</td></tr>
        <tr><td>মাংস ও মাছ</td><td><code lang="en">fish meat market</code></td><td>মাছ বা মাংসের close-up</td></tr>
        <tr><td>ডিম ও দুধ</td><td><code lang="en">eggs milk breakfast</code></td><td>সকালের খাবার</td></tr>
        <tr><td>ডাল ও বাদাম</td><td><code lang="en">lentils nuts bowls</code></td><td>বাটিতে ডাল ও বাদাম</td></tr>
      </tbody>
    </table>
    <p>কোনো scene-এর exact clip আপনার কাছে থাকলে সেই scene-এর <UI>Add your clip for scene 1</UI> ধরনের field-এ MP4 / MOV / WebM দিন। শুধু narration রাখতে <UI>Keep clip sound for scene 1</UI> Off রাখুন। Clip খালি থাকলে studio ওই scene-এর visual খুঁজবে।</p>
    <h3>৪. ElevenLabs voice-এর দুই পথ</h3>
    <dl className="guide-voice-paths">
      <dt>Studio থেকেই voice তৈরি</dt>
      <dd>উপরের ElevenLabs settings রাখুন; <UI>Use my voice recording</UI> খালি রাখুন। <UI>Setup</UI>-এ ElevenLabs configured এবং server-এ Bangla-supported model থাকতে হবে। <UI>Create video</UI> দিলে script-এর narration থেকে voice তৈরি হবে।</dd>
      <dt>ElevenLabs website-এ বানানো MP3 ব্যবহার</dt>
      <dd>একই পুরো script দিয়ে ElevenLabs-এ voice generate করে যেমন <code lang="en">zinc-bangla.mp3</code> download করুন। Studio-তে scene split করার পরে <UI>Your own media</UI> → <UI>Use my voice recording</UI>-এ ওই file upload করুন। এতে আপনার MP3-ই narration হবে; studio আবার ElevenLabs voice তৈরি করবে না। Recording-এর সঙ্গে script-এর কথাগুলো মিলতে হবে।</dd>
    </dl>
    <h3>৫. Clips ও narration একসঙ্গে তৈরি করুন</h3>
    <p><UI>Extras</UI> → <UI>Advanced settings</UI> → <UI>Stock video search</UI>-এ <UI>Standard search</UI> দিয়ে শুরু করুন। <UI>Unmatched scene visuals</UI>-এ stock footage, photos ও text cards রাখা যায়; configured Replicate provider থাকলে <UI>Generate an AI video when stock is unavailable</UI> বেছে নিতে পারেন। AI generation stock না পাওয়া scene-এ সীমিত সংখ্যায় fallback হিসেবে চলে এবং provider charge লাগতে পারে।</p>
    <p>সব ঠিক হলে <UI>Create video</UI> চাপুন। Studio clips, narration, optional subtitles ও effects মিলিয়ে MP4 বানাবে। নিজের script বা recording থাকলে <UI>Video length</UI> দেখাবে “Set by your script” বা “Set by your recording”; দীর্ঘ script-কে ২০ second-এ ধরানোর প্রয়োজন নেই। শেষ হলে project page-এ preview দেখে <UI>Download MP4</UI> নিন।</p>
  </section>;
}

export default function VideoGuide(){
  return <>
    <Intro eyebrow="VIDEO GUIDE" title="একটা topic থেকে পুরো video" description="Step by step guide: কোন control কোথায়, আর কী করে। Control-এর নাম English-এ রাখা হয়েছে, যাতে screen-এ সহজে খুঁজে পান।"/>
    <ScriptExample/>
    <div className="guide-layout" lang="bn">
      <section className="panel guide-steps" aria-labelledby="guide-steps-title">
        <div className="panel-heading"><div><h2 id="guide-steps-title">Video বানানোর ধাপ</h2><p>প্রতিটি ধাপ একটাই কাজ; উপর থেকে নিচে follow করুন।</p></div></div>
        <ol className="guide-list">{STEPS.map((step,index)=><li key={index}>
          <span className="guide-number" aria-hidden="true">{String(index+1).padStart(2,"0")}</span>
          <div><h3>{step.title}</h3><p>{step.body}</p></div>
        </li>)}</ol>
      </section>
      <aside className="guide-aside">
        <section className="panel guide-note" aria-labelledby="guide-upload-title">
          <h2 id="guide-upload-title">নিজের media</h2>
          <p><UI>Your own media</UI> section-এ নিজের script, এক voice recording আর প্রতি scene-এর নিজের clip দেওয়া যায়। যেসব scene-এ নিজের clip দেবেন না, সেগুলো আগের মতোই stock, photo, text card বা AI visual পাবে। নিজের clip-এর credit job page-এ &quot;Your clip&quot; / &quot;Provided by you&quot; হিসেবে দেখাবে।</p>
        </section>
        <section className="panel guide-note" aria-labelledby="guide-script-title">
          <h2 id="guide-script-title">ভালো script লেখার নিয়ম</h2>
          <ul>
            <li>প্রতি scene-এ একটি idea রাখুন।</li>
            <li>প্রতি scene-এ ১০–১৫টি বাংলা শব্দ লিখুন।</li>
            <li>Footage search-এর জন্য ২–৪ শব্দের camera-ready English keyword দিন।</li>
            <li>পরপর scene-এ একই keyword ব্যবহার করবেন না।</li>
            <li>Bangla narration-এ সংখ্যা অঙ্কে না লিখে কথায় লিখুন।</li>
          </ul>
        </section>
        <section className="panel guide-note" aria-labelledby="guide-tips-title">
          <h2 id="guide-tips-title">ছোট tips</h2>
          <ul>
            <li>Topic যত পরিষ্কার, story তত ভালো।</li>
            <li>প্রথমবার হলে আগে <UI>Setup</UI> checklist দেখে নিন।</li>
            <li>Video আর সব file আপনার computer-এই থাকে।</li>
          </ul>
        </section>
        <Link className="primary guide-cta" href="/generate/video" lang="en">Start a Generate Video</Link>
      </aside>
    </div>
  </>;
}
