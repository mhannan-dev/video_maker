"use client";
import {useEffect,useRef,useState,useSyncExternalStore} from "react";
import {createPortal} from "react-dom";
import {usePathname,useRouter} from "next/navigation";
import {api,AssistantError,streamAssistant,type AssistantMessage} from "@/lib/api";
import {clearAssistantBridge,cutText,getAssistantContext,transferAssistantText} from "@/lib/assistant-store";

function readStorage(storage:"localStorage"|"sessionStorage",key:string){try{return window[storage].getItem(key);}catch{return null;}}
function writeStorage(storage:"localStorage"|"sessionStorage",key:string,value:string){try{window[storage].setItem(key,value);}catch{/* Memory remains usable when storage is blocked. */}}
const subscribeHydration=()=>()=>{};
const mobileSnapshot=()=>typeof window.matchMedia==="function"&&window.matchMedia("(max-width: 767px)").matches;
const mobileSubscribe=(notify:()=>void)=>{if(typeof window.matchMedia!=="function")return ()=>{};const media=window.matchMedia("(max-width: 767px)");media.addEventListener("change",notify);return ()=>media.removeEventListener("change",notify);};
function restored(key:string):AssistantMessage[]{try{const value=JSON.parse(readStorage("sessionStorage",key)||"[]");return Array.isArray(value)?value.filter((m)=>m&&(m.role==="user"||m.role==="assistant")&&typeof m.content==="string").slice(-40).map(m=>({...m,content:cutText(m.content,16000).text})):[];}catch{return [];}}
export function replyBlocks(text:string){
  const parts:{text:string;code:boolean;script:boolean}[]=[];const fence=/```([^\n`]*)\n([\s\S]*?)(?:```|$)/g;let cursor=0;let match;
  while((match=fence.exec(text))){if(match.index>cursor)parts.push({text:text.slice(cursor,match.index),code:false,script:false});parts.push({text:match[2],code:true,script:match[1].trim().toLowerCase()==="script"});cursor=fence.lastIndex;}
  if(cursor<text.length)parts.push({text:text.slice(cursor),code:false,script:false});return parts;
}
function recentMessages(messages:AssistantMessage[]){let total=0;const selected:AssistantMessage[]=[];for(const message of messages.filter(item=>item.content.trim()).slice(-20).reverse()){const content=cutText(message.content,4000).text;if(total+Array.from(content).length>24000)break;selected.unshift({...message,content});total+=Array.from(content).length;}return selected;}

export function AssistantPanel({scope}:{scope:string}){
  const pathname=usePathname(),router=useRouter();
  const hydrated=useSyncExternalStore(subscribeHydration,()=>true,()=>false);
  const mobile=useSyncExternalStore(mobileSubscribe,mobileSnapshot,()=>false);
  const historyKey=`vm-assistant-history:${scope}`;
  const [open,setOpen]=useState(()=>readStorage("localStorage","vm-assistant-open")==="true");
  const [messages,setMessages]=useState<AssistantMessage[]>(()=>restored(historyKey));
  const [input,setInput]=useState("");const [language,setLanguage]=useState<"en"|"bn">("en");
  const [config,setConfig]=useState<{available:boolean;model:string}|null>(null);
  const [error,setError]=useState("");const [notice,setNotice]=useState("");const [busy,setBusy]=useState(false);
  const [retryAt,setRetryAt]=useState(0);const [configAttempt,setConfigAttempt]=useState(0);
  const controller=useRef<AbortController|null>(null);const panel=useRef<HTMLElement|null>(null);
  const toggle=useRef<HTMLButtonElement|null>(null);const list=useRef<HTMLDivElement|null>(null);
  const autoScroll=useRef(true);const lastRequest=useRef<AssistantMessage[]|null>(null);
  const generation=useRef(0);const active=useRef(true);
  useEffect(()=>{active.current=true;return ()=>{active.current=false;controller.current?.abort();clearAssistantBridge();};},[]);
  useEffect(()=>{writeStorage("localStorage","vm-assistant-open",String(open));},[open]);
  useEffect(()=>{writeStorage("sessionStorage",historyKey,JSON.stringify(messages));},[historyKey,messages]);
  useEffect(()=>{
    if(!open)return;let valid=true;
    api<{available:boolean;model:string}>("/assistant/config").then(value=>{if(valid){setConfig(value);setError("");}}).catch(reason=>{if(valid)setError(reason instanceof Error?reason.message:"Could not load assistant settings.");});
    return ()=>{valid=false;};
  },[open,configAttempt]);
  useEffect(()=>{if(autoScroll.current&&list.current)list.current.scrollTop=list.current.scrollHeight;},[messages,busy]);
  useEffect(()=>{
    if(!open)return;const previous=document.activeElement as HTMLElement|null;
    const mobile=mobileSnapshot();
    if(mobile){panel.current?.focus();}
    return ()=>{if(mobile&&previous?.isConnected)previous.focus();};
  },[open]);
  useEffect(()=>{
    const key=(event:KeyboardEvent)=>{
      if(event.ctrlKey&&(event.key==="/"||event.code==="Slash")){event.preventDefault();setOpen(value=>!value);return;}
      if(!open)return;
      if(event.key==="Escape"){event.preventDefault();setOpen(false);toggle.current?.focus();return;}
      if(event.key==="Tab"&&mobileSnapshot()){
        const items=Array.from(panel.current?.querySelectorAll<HTMLElement>('button:not(:disabled),textarea:not(:disabled),select:not(:disabled),a[href],[tabindex="0"]')||[]);
        const first=items[0],last=items.at(-1);if(!first){event.preventDefault();return;}
        if(event.shiftKey&&(document.activeElement===first||document.activeElement===panel.current)){event.preventDefault();last?.focus();}
        else if(!event.shiftKey&&(document.activeElement===last||!panel.current?.contains(document.activeElement))){event.preventDefault();first.focus();}
      }
    };window.addEventListener("keydown",key);return ()=>window.removeEventListener("keydown",key);
  },[open]);
  function stop(){generation.current+=1;controller.current?.abort();controller.current=null;setBusy(false);setNotice("Response stopped.");}
  async function send(history?:AssistantMessage[]){
    if(busy||!config?.available)return;
    const text=input.trim();if(!history&&!text)return;
    const source=history||[...messages,{role:"user" as const,content:cutText(text,4000).text}];
    const bounded=recentMessages(source);lastRequest.current=bounded;
    const run=++generation.current;const abort=new AbortController();controller.current=abort;
    setMessages([...source,{role:"assistant",content:""}]);setInput("");setBusy(true);setError("");setNotice("");setRetryAt(0);autoScroll.current=true;
    try{await streamAssistant({messages:bounded,language,context:getAssistantContext(pathname)},abort.signal,delta=>{
      if(run!==generation.current||!active.current)return;
      setMessages(current=>current.map((message,index)=>index===current.length-1?{...message,content:message.content+delta}:message));
    });}catch(reason){if(run===generation.current&&active.current&&!abort.signal.aborted){setError(reason instanceof Error?reason.message:"Network error. Check your connection and retry.");if(reason instanceof AssistantError&&reason.retryAfter)setRetryAt(Date.now()+reason.retryAfter*1000);}}
    finally{if(run===generation.current&&active.current){setBusy(false);controller.current=null;}}
  }
  async function copyReply(text:string){
    try{if(!navigator.clipboard?.writeText)throw new Error("Clipboard unavailable");await navigator.clipboard.writeText(text);setNotice("Copied reply.");}
    catch{setNotice("Could not copy. Select and copy the reply text.");}
  }
  function applyReply(kind:"topic"|"script",text:string){transferAssistantText({kind,text});router.push("/generate/video");setNotice(kind==="script"?"Sent to Your own media. Split the script into scenes to use it.":"Sent to the video topic.");if(mobileSnapshot())setOpen(false);}
  return <>
    <button ref={toggle} type="button" className="assistant-toggle secondary" aria-expanded={hydrated&&open} aria-controls="studio-assistant" onClick={()=>setOpen(value=>!value)}>Assistant</button>
    {hydrated&&open&&createPortal(<aside ref={panel} id="studio-assistant" className="assistant-panel" role={mobile?"dialog":"complementary"} aria-modal={mobile||undefined} aria-labelledby="assistant-title" tabIndex={-1}>
      <div className="assistant-heading"><div><h2 id="assistant-title">Assistant</h2><p>Ideas, hooks and scripts{config?.model?` · ${config.model}`:""}</p></div><button type="button" aria-label="Close assistant" onClick={()=>{setOpen(false);toggle.current?.focus();}}>×</button></div>
      <div className="assistant-toolbar"><label>Reply language<select aria-label="Assistant reply language" value={language} onChange={event=>setLanguage(event.target.value as "en"|"bn")}><option value="en">English</option><option value="bn">Bangla</option></select></label><button type="button" onClick={()=>{stop();setMessages([]);lastRequest.current=null;setError("");setNotice("");writeStorage("sessionStorage",historyKey,"[]");}}>New chat</button></div>
      <div ref={list} className="assistant-messages" role="log" aria-label="Assistant conversation" aria-live="off" onScroll={()=>{const node=list.current;if(node)autoScroll.current=node.scrollHeight-node.scrollTop-node.clientHeight<60;}}>
        {!messages.length&&<div className="assistant-starters"><p>What would you like to create?</p>{["Give me 5 hook ideas for…","Turn my topic into a 20 s script","Make this script more engaging"].map(starter=><button key={starter} type="button" onClick={()=>setInput(starter)}>{starter}</button>)}</div>}
        {messages.map((message,index)=><article key={index} className={`assistant-message ${message.role}`} aria-label={message.role==="user"?"Your message":"Assistant reply"}><strong>{message.role==="user"?"You":"Assistant"}</strong>{replyBlocks(message.content).map((part,partIndex)=><div key={partIndex}>{part.code?<pre>{part.text}</pre>:<p>{part.text}</p>}{message.role==="assistant"&&part.script&&part.text.trim()&&!busy&&<button type="button" onClick={()=>applyReply("script",part.text.trim())}>Use as my script</button>}</div>)}{message.role==="assistant"&&message.content&&!busy&&<div className="assistant-reply-actions"><button type="button" onClick={()=>{void copyReply(message.content);}}>Copy</button><button type="button" onClick={()=>applyReply("topic",message.content)}>Use as topic</button></div>}</article>)}
      </div>
      <div className="assistant-feedback"><p role="status">{busy?"Assistant is responding…":notice}</p>{config&&!config.available&&<p>Add DEEPSEEK_API_KEY in .env to use the assistant</p>}{error&&<div role="alert"><p>{error}</p>{retryAt>0&&<p>Retry after {new Date(retryAt).toLocaleTimeString()}.</p>}<button type="button" onClick={()=>{if(retryAt>Date.now()){setNotice("Please wait until the retry time shown above.");return;}if(!config||!config.available){setConfigAttempt(value=>value+1);}else if(lastRequest.current){void send(lastRequest.current);}}}>Retry</button></div>}</div>
      <form className="assistant-composer" onSubmit={event=>{event.preventDefault();void send();}}><label htmlFor="assistant-input">Message the assistant</label><textarea id="assistant-input" rows={3} value={input} maxLength={4000} disabled={!config?.available||busy} onChange={event=>setInput(event.target.value)} onKeyDown={event=>{if(event.key==="Enter"&&!event.shiftKey&&!event.nativeEvent.isComposing){event.preventDefault();void send();}}}/><div>{busy?<button type="button" onClick={stop}>Stop</button>:<button className="primary" type="submit" disabled={!config?.available||!input.trim()}>Send</button>}</div></form>
    </aside>,document.body)}
  </>;
}
