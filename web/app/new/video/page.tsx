"use client";
import useSWR from "swr";
import {useRouter} from "next/navigation";
import {api,activeRefresh} from "@/lib/api";
import type {Job,StudioOptions,StatusItem} from "@/lib/types";
import {Intro,NewVideoForm,HistoryTable} from "@/components/studio";
import {latestSucceededJob} from "@/lib/latest-job";
export default function NewVideoPage(){
  const router=useRouter();
  const {data:options,error}=useSWR<StudioOptions>("/options",api);
  const {data:status}=useSWR<StatusItem[]>("/status",api);
  const {data:jobs}=useSWR<Job[]>("/jobs",api,{refreshInterval:activeRefresh});
  return <><Intro eyebrow="LET'S MAKE SOMETHING" title="Your next idea, ready to watch." description="Turn a little curiosity into a story. No camera or editing timeline needed."/>
    {options?<NewVideoForm options={options} status={status||[]} latestJob={latestSucceededJob(jobs)} onCreated={job=>router.push(`/jobs/${job.id}`)}/>:<div className="panel loading">{error?"Connect your studio to start creating.":"Getting your studio ready…"}</div>}
    <div className="section-spacer"><HistoryTable jobs={jobs||[]} compact/></div><p className="page-footer">A topic. A perspective. A story only you would tell.</p></>;
}
