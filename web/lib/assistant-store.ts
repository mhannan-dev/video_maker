export type AssistantContext={page:string;topic:string|null;duration:number|null;format:string|null};
export type AssistantTransfer={kind:"topic"|"script";text:string};
let context:Omit<AssistantContext,"page">|null=null;
let pending:AssistantTransfer|null=null;
const listeners=new Set<()=>void>();
export function setAssistantContext(value:typeof context){context=value;}
export function getAssistantContext(page:string):AssistantContext{
  const current=page==="/generate/video"?context:null;
  return {page,topic:current?.topic?cutText(current.topic,5000).text:null,duration:current?.duration??null,format:current?.format??null};
}
export function transferAssistantText(value:AssistantTransfer){pending=value;listeners.forEach(listener=>listener());}
export function takeAssistantTransfer(){const value=pending;pending=null;return value;}
export function subscribeAssistantTransfer(listener:()=>void){listeners.add(listener);return ()=>{listeners.delete(listener);};}
export function clearAssistantBridge(){pending=null;context=null;}
export function cutText(value:string,limit:number){const characters=Array.from(value);return {text:characters.slice(0,limit).join(""),cut:characters.length>limit};}
