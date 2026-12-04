"use client";
import {useParams} from "next/navigation";
import useSWR from "swr";
import {api,activeRefresh,qaReport} from "@/lib/api";
import type {Job,QaReport,Source} from "@/lib/types";
import {JobView} from "@/components/studio";
export default function JobPage(){
  const {id}=useParams<{id:string}>();
  const path=`/jobs/${encodeURIComponent(id)}`;
  const {data:job,error,mutate}=useSWR<Job>(path,api,{refreshInterval:activeRefresh,dedupingInterval:500,refreshWhenHidden:true});
  const {data:sources}=useSWR<Source[]>(job?`${path}/sources?step=${job.steps.broll}`:null,api,{refreshInterval:()=>activeRefresh(job)});
  // Only finished videos have a report; the key changes when a resumed job finishes again.
  const {data:qa}=useSWR<QaReport|null>(job?.status==="succeeded"?`${path}/qa?at=${job.updated_at}`:null,qaReport);
  if(!job)return <div className="panel loading">{error?error.message:"Opening your video project…"}</div>;
  return <JobView job={job} sources={sources||[]} qa={qa} onAction={async action=>{const updated=await api<Job>(`${path}/${action}`,{method:"POST"});await mutate(updated,false);}}/>;
}
