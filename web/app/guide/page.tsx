import Link from "next/link";
import {Intro} from "@/components/studio";
import "./guide.css";

/** An exact English control name from the studio, so creators can find it on screen. */
function UI({children}:{children:React.ReactNode}){
  return <strong className="ui-label" lang="en">{children}</strong>;
}

type Step={title:React.ReactNode;body:React.ReactNode};

const STEPS:Step[]=[
  {title:<>সাইডবার থেকে <UI>New video</UI> খুলুন</>,
   body:<>বাম দিকের sidebar-এ <UI>New video</UI>-তে click করুন। এখানেই পুরো video-র settings এক form-এ থাকে।</>},
  {title:<>শুধু একটা topic লিখুন</>,
   body:<><UI>What&apos;s your video about?</UI> box-এ আপনার topic লিখুন: কী বলবেন, কার জন্য, আর শেষটা কেমন হবে। Idea না এলে <UI>Try an example</UI> থেকে একটা chip বেছে নিন। Topic থেকেই studio নিজে story / voiceover script, narration আর stock B-roll footage বানায়।</>},
  {title:<>Video-র দৈর্ঘ্য বাছুন</>,
   body:<><UI>How long should it video length?</UI> থেকে কত second-এর video চান সেটা select করুন। লম্বা video-তে topic-এ বেশি character লেখা যায়।</>},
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
   body:<>শেষ হলে project page-এই video play হয়। <UI>Download MP4</UI> দিয়ে video, আর subtitles থাকলে <UI>Download SRT</UI> দিয়ে caption file নিন। <UI>Quality checks</UI> দেখায় render ঠিক আছে কিনা, আর <UI>Behind the footage</UI>-এ প্রতিটি scene-এর source ও licence থাকে। পরে খুঁজতে <UI>History</UI>-তে যান; সর্বশেষ video <UI>New video</UI> page-এর ডান দিকে <UI>YOUR LATEST VIDEO</UI>-তেও থাকে।</>},
];

export default function VideoGuide(){
  return <>
    <Intro eyebrow="VIDEO GUIDE" title="একটা topic থেকে পুরো video" description="Step by step guide: কোন control কোথায়, আর কী করে। Control-এর নাম English-এ রাখা হয়েছে, যাতে screen-এ সহজে খুঁজে পান।"/>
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
          <h2 id="guide-upload-title">কী upload করা যায় না</h2>
          <p>এখন নিজের লেখা script বা নিজের video clip upload করার কোনো option নেই। Script, narration আর footage সবই topic থেকে automatically তৈরি হয়। নিজের media বলতে শুধু YouTube Audio Library-র MP3 background music import করা যায়।</p>
        </section>
        <section className="panel guide-note" aria-labelledby="guide-tips-title">
          <h2 id="guide-tips-title">ছোট tips</h2>
          <ul>
            <li>Topic যত পরিষ্কার, story তত ভালো।</li>
            <li>প্রথমবার হলে আগে <UI>Setup</UI> checklist দেখে নিন।</li>
            <li>Video আর সব file আপনার computer-এই থাকে।</li>
          </ul>
        </section>
        <Link className="primary guide-cta" href="/new/video" lang="en">Start a new video</Link>
      </aside>
    </div>
  </>;
}
