import type {Job,ProductionProject,ProductionProjectUpdate,ProductionProjectsResult,ProductionSheet,QaReport,RegenerationDraft,UploadKind,UploadRecord,YouTubePrivacy,YouTubeUploadResult} from "./types";

export class ApiUnreachable extends Error {
  constructor(){super("Backend not running — start it with .\\run.ps1"); this.name="ApiUnreachable";}
}
export class FieldErrors extends Error {
  constructor(public fields:Record<string,string>){super("Please check the highlighted fields."); this.name="FieldErrors";}
}
export class ActionError extends Error {
  constructor(message:string,public status:number){super(message); this.name="ActionError";}
}
export async function api<T>(path:string, init:RequestInit={}):Promise<T>{
  let response:Response;
  const headers=new Headers(init.headers);
  if(init.body&&!headers.has("Content-Type"))headers.set("Content-Type","application/json");
  const method=(init.method||"GET").toUpperCase();
  if(method!=="GET"&&method!=="HEAD"&&typeof document!=="undefined"){
    const csrf=document.cookie.split("; ").find(cookie=>cookie.startsWith("vm_csrf="))?.slice("vm_csrf=".length);
    if(csrf)headers.set("X-CSRF-Token",decodeURIComponent(csrf));
  }
  try {response=await fetch(`/api${path}`,{...init,headers});}
  catch {throw new ApiUnreachable();}
  if(response.status>=500) throw new ApiUnreachable();
  if(response.status===401&&path!=="/auth/me"&&typeof window!=="undefined"){
    window.dispatchEvent(new Event("auth:unauthorized"));
  }
  const body=await response.json().catch(()=>null);
  if(response.status===422){
    const fields:Record<string,string>={};
    for(const error of body?.detail || []) fields[String(error.loc?.at(-1)||"form")]=error.msg;
    throw new FieldErrors(fields);
  }
  if(!response.ok) throw new ActionError(typeof body?.detail==="string"?body.detail:"The request could not be completed.",response.status);
  return body as T;
}
const csrfToken=()=>{
  if(typeof document==="undefined")return undefined;
  return document.cookie.split("; ").find(cookie=>cookie.startsWith("vm_csrf="))?.slice("vm_csrf=".length);
};

export type AssistantMessage={role:"user"|"assistant";content:string};
export class AssistantError extends ActionError {
  constructor(message:string,status:number,public retryAfter=0){super(message,status);}
}
/** Stream SSE incrementally through the same-origin proxy. Never render upstream HTML. */
export async function streamAssistant(body:{messages:AssistantMessage[];language:"en"|"bn";context:import("./assistant-store").AssistantContext},signal:AbortSignal,onDelta:(text:string)=>void){
  const headers=new Headers({"Content-Type":"application/json","Accept":"text/event-stream"});
  const csrf=csrfToken();if(csrf)headers.set("X-CSRF-Token",decodeURIComponent(csrf));
  let response:Response;
  try{response=await fetch("/api/assistant/chat",{method:"POST",headers,body:JSON.stringify(body),signal});}
  catch(reason){if(signal.aborted)throw reason;throw new AssistantError("Network error. Check your connection and retry.",0);}
  if(!response.ok){
    const messages:Record<number,string>={401:"Sign in again to use the assistant.",403:"Your session security token expired. Refresh the page and try again.",429:"Too many requests. Please wait before retrying.",502:"Assistant is temporarily unavailable. Please try again.",503:"Add DEEPSEEK_API_KEY in .env to use the assistant"};
    throw new AssistantError(messages[response.status]||"Could not send this message. Please try again.",response.status,Number(response.headers.get("Retry-After"))||0);
  }
  if(!response.body)throw new AssistantError("The assistant stream was interrupted. Please retry.",502);
  const reader=response.body.getReader(),decoder=new TextDecoder();let buffer="",done=false;
  const parse=(block:string)=>{
    let event="message";const data:string[]=[];
    for(const line of block.split("\n")){if(line.startsWith("event:"))event=line.slice(6).trim();if(line.startsWith("data:"))data.push(line.slice(5).trimStart());}
    if(!data.length)return;
    const payload=JSON.parse(data.join("\n")) as {text?:string};
    if(event==="delta"&&typeof payload.text==="string")onDelta(payload.text);
    if(event==="done")done=true;
    if(event==="error")throw new AssistantError("Assistant is temporarily unavailable. Please try again.",502);
  };
  try{
    while(true){const chunk=await reader.read();if(chunk.done)break;buffer+=decoder.decode(chunk.value,{stream:true});buffer=buffer.replace(/\r\n/g,"\n");let end;while((end=buffer.indexOf("\n\n"))>=0){parse(buffer.slice(0,end));buffer=buffer.slice(end+2);}if(done)break;}
    if(!done)throw new AssistantError("The assistant stream was interrupted. Please retry.",502);
  }catch(reason){if(reason instanceof AssistantError||signal.aborted)throw reason;throw new AssistantError("The assistant stream was interrupted. Please retry.",502);}
  finally{await reader.cancel().catch(()=>undefined);reader.releaseLock();}
}
/** Upload one raw file to the staging area, reporting progress as a percentage. */
export function uploadFile(kind:UploadKind,file:File,onProgress?:(percent:number)=>void):Promise<UploadRecord>{
  return new Promise((resolve,reject)=>{
    const xhr=new XMLHttpRequest();
    xhr.open("POST",`/api/uploads?kind=${encodeURIComponent(kind)}&filename=${encodeURIComponent(file.name)}`);
    const csrf=csrfToken();
    if(csrf)xhr.setRequestHeader("X-CSRF-Token",decodeURIComponent(csrf));
    xhr.upload.onprogress=event=>{
      if(event.lengthComputable&&onProgress)onProgress(Math.round((event.loaded/event.total)*100));
    };
    xhr.onerror=()=>reject(new ApiUnreachable());
    xhr.onabort=()=>reject(new ApiUnreachable());
    xhr.onload=()=>{
      if(xhr.status>=500){reject(new ApiUnreachable());return;}
      if(xhr.status===401&&typeof window!=="undefined")window.dispatchEvent(new Event("auth:unauthorized"));
      let body:unknown=null;
      try{body=xhr.responseText?JSON.parse(xhr.responseText):null;}catch{body=null;}
      if(xhr.status===422){
        const fields:Record<string,string>={};
        for(const error of (body as {detail?:{loc?:string[];msg?:string}[]})?.detail||[])fields[String(error.loc?.at(-1)||"form")]=error.msg||"Invalid value";
        reject(new FieldErrors(fields));return;
      }
      if(xhr.status<200||xhr.status>=300){
        const detail=(body as {detail?:unknown})?.detail;
        reject(new ActionError(typeof detail==="string"?detail:"The request could not be completed.",xhr.status));return;
      }
      resolve(body as UploadRecord);
    };
    xhr.send(file);
  });
}
/** Delete an upload that no job has used yet. */
export async function deleteUpload(id:string):Promise<void>{
  await api<null>(`/uploads/${encodeURIComponent(id)}`,{method:"DELETE"});
}
export const productionProjects=()=>api<ProductionProjectsResult>("/projects");
export const createProductionProject=(sheet:ProductionSheet)=>api<ProductionProject>("/projects",{method:"POST",body:JSON.stringify(sheet)});
export const updateProductionProject=(id:string,update:ProductionProjectUpdate)=>api<ProductionProject>(`/projects/${encodeURIComponent(id)}`,{method:"PATCH",body:JSON.stringify(update)});
export const youtubeConnection=()=>api<import("./types").YouTubeConnection>("/youtube/connection");
export const youtubeStats=()=>api<import("./types").YouTubeStats>("/youtube/stats");
export const recentYouTubeVideos=()=>api<import("./types").YouTubeVideosResult>("/youtube/videos/recent");
export const disconnectYouTube=()=>api<null>("/youtube/connection",{method:"DELETE"});
export function beginYouTubeConnection(){if(typeof window!=="undefined")window.location.assign("/api/auth/youtube/login");}
/** Upload a rendered local video through the same-origin API proxy with CSRF and transfer progress. */
export function uploadYouTubeVideo(file:File,metadata:{title:string;description:string;tags:string[];privacy_status:YouTubePrivacy},onProgress?:(percent:number)=>void):Promise<YouTubeUploadResult>{
  return new Promise((resolve,reject)=>{
    const xhr=new XMLHttpRequest();
    const form=new FormData();
    form.append("file",file);
    form.append("title",metadata.title);
    form.append("description",metadata.description);
    form.append("tags",JSON.stringify(metadata.tags));
    form.append("privacy_status",metadata.privacy_status);
    xhr.open("POST","/api/youtube/upload");
    const csrf=csrfToken();
    if(csrf)xhr.setRequestHeader("X-CSRF-Token",decodeURIComponent(csrf));
    xhr.upload.onprogress=event=>{if(event.lengthComputable&&onProgress)onProgress(Math.round(event.loaded/event.total*100));};
    xhr.onerror=()=>reject(new ApiUnreachable());
    xhr.onabort=()=>reject(new ApiUnreachable());
    xhr.onload=()=>{
      if(xhr.status>=500){reject(new ApiUnreachable());return;}
      if(xhr.status===401&&typeof window!=="undefined")window.dispatchEvent(new Event("auth:unauthorized"));
      let body:unknown=null;
      try{body=xhr.responseText?JSON.parse(xhr.responseText):null;}catch{body=null;}
      if(xhr.status===422){
        const fields:Record<string,string>={};
        for(const error of (body as {detail?:{loc?:string[];msg?:string}[]})?.detail||[])fields[String(error.loc?.at(-1)||"form")]=error.msg||"Invalid value";
        reject(new FieldErrors(fields));return;
      }
      if(xhr.status<200||xhr.status>=300){
        const detail=(body as {detail?:unknown})?.detail;
        reject(new ActionError(typeof detail==="string"?detail:"The YouTube upload could not be completed.",xhr.status));return;
      }
      resolve(body as YouTubeUploadResult);
    };
    xhr.send(form);
  });
}
export const activeRefresh=(value?:Job|Job[])=>{
  // SWR creates its first polling timer before the initial fetch resolves.
  // Returning zero for that loading state prevents the timer from ever starting.
  if(value===undefined)return 2000;
  const jobs=value?(Array.isArray(value)?value:[value]):[];
  return jobs.some(job=>job.status==="queued"||job.status==="running")?2000:0;
};
export const regenerationDraft=(jobId:string)=>api<RegenerationDraft>(`/jobs/${encodeURIComponent(jobId)}/regeneration`);
export const videoUrl=(id:string,download=false)=>`/api/jobs/${encodeURIComponent(id)}/video${download?"?download=1":""}`;
export const subtitleUrl=(id:string)=>`/api/jobs/${encodeURIComponent(id)}/subtitles`;
/** The job's quality report, or null when it has none (404). */
export async function qaReport(path:string):Promise<QaReport|null>{
  try {return await api<QaReport>(path);}
  catch(error){if(error instanceof ActionError&&error.status===404)return null; throw error;}
}
/** Paste-ready credits text for a finished job, or null when it has none (404). */
export async function credits(jobId:string):Promise<string|null>{
  let response:Response;
  try {response=await fetch(`/api/jobs/${encodeURIComponent(jobId)}/credits`);}
  catch {throw new ApiUnreachable();}
  if(response.status===404)return null;
  if(response.status>=500)throw new ApiUnreachable();
  if(response.status===401&&typeof window!=="undefined")window.dispatchEvent(new Event("auth:unauthorized"));
  if(!response.ok)throw new ActionError("Credits could not be loaded.",response.status);
  return response.text();
}
