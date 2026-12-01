"use client";
import {useParams} from "next/navigation";
import useSWR from "swr";
import {api,activeRefresh} from "@/lib/api";
import type {Job,Source} from "@/lib/types";
import {JobView} from "@/components/studio";
export default function JobPage(){
  const {id}=useParams<{id:string}>();
  const path=`/jobs/${encodeURIComponent(id)}`;
  const {data:job,error,mutate}=useSWR<Job>(path,api,{refreshInterval:activeRefresh,dedupingInterval:500,refreshWhenHidden:true});
  const {data:sources}=useSWR<Source[]>(job?`${path}/sources?step=${job.steps.broll}`:null,api,{refreshInterval:()=>activeRefresh(job)});
  if(!job)return <div className="panel loading">{error?error.message:"Opening your video project…"}</div>;
  return <JobView job={job} sources={sources||[]} onAction={async action=>{const updated=await api<Job>(`${path}/${action}`,{method:"POST"});await mutate(updated,false);}}/>;
}
