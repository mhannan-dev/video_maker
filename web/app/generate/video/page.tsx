"use client";
import {Suspense} from "react";
import Link from "next/link";
import useSWR from "swr";
import {useRouter,useSearchParams} from "next/navigation";
import {api,activeRefresh} from "@/lib/api";
import type {Job,RegenerationDraft,StudioOptions,StatusItem} from "@/lib/types";
import {Intro,NewVideoForm,HistoryTable} from "@/components/studio";
import {latestSucceededJob} from "@/lib/latest-job";
function GenerateVideoContent(){
  const router=useRouter();
  const searchParams=useSearchParams();
  const sourceId=searchParams.get("from");
  const {data:options,error}=useSWR<StudioOptions>("/options",api);
  const {data:status}=useSWR<StatusItem[]>("/status",api);
  const {data:jobs}=useSWR<Job[]>("/jobs",api,{refreshInterval:activeRefresh});
  const {data:sourceDraft,error:sourceError}=useSWR<RegenerationDraft>(sourceId?`/jobs/${encodeURIComponent(sourceId)}/regeneration`:null,api);
  const sourceLoading=!!sourceId&& !sourceDraft && !sourceError;
  const canShowForm=!!options&&!sourceLoading&&!sourceError&&(!sourceId||!!sourceDraft);
  return <><Intro eyebrow={sourceId?"REVISE YOUR VIDEO":"LET'S MAKE SOMETHING"} title={sourceId?"Edit & Regenerate":"Your next idea, ready to watch."} description={sourceId?"Review the saved inputs, make your changes and create a separate new video. The original project stays safe.":"Turn a little curiosity into a story. No camera or editing timeline needed."}/>
    {canShowForm?<NewVideoForm key={sourceDraft?.source_job_id??"new"} options={options} status={status||[]} initialJob={sourceDraft||null} latestJob={latestSucceededJob(jobs)} onCreated={job=>router.push(`/jobs/${job.id}`)}/>:<div className={`panel ${sourceError?"":"loading"}`} role={sourceError?"alert":undefined}>{sourceError?<><p>{sourceError.message}</p><div className="actions"><Link className="secondary" href={sourceId?`/jobs/${encodeURIComponent(sourceId)}`:"/jobs"}>Back to project</Link><Link className="primary" href="/generate/video">Start a new video</Link></div></>:error?"Connect your studio to start creating.":"Getting your studio ready…"}</div>}
    <div className="section-spacer"><HistoryTable jobs={jobs||[]} compact/></div><p className="page-footer">A topic. A perspective. A story only you would tell.</p></>;
}

export default function NewVideoPage(){
  return <Suspense fallback={<><Intro eyebrow="LET'S MAKE SOMETHING" title="Your next idea, ready to watch." description="Turn a little curiosity into a story. No camera or editing timeline needed."/><div className="panel loading">Getting your studio ready…</div></>}><GenerateVideoContent/></Suspense>;
}
