"use client";
import Link from "next/link";
import useSWR from "swr";
import {api,activeRefresh} from "@/lib/api";
import type {Job} from "@/lib/types";
import {HistoryTable,Intro} from "@/components/studio";
import {Icon} from "@/components/shell";
export default function History(){
  const {data:jobs,error,mutate}=useSWR<Job[]>("/jobs",api,{refreshInterval:activeRefresh});
  async function removeJob(jobId: string) {
    await api<null>(`/jobs/${encodeURIComponent(jobId)}`, { method: "DELETE" });
    await mutate(current => current?.filter(job => job.id !== jobId), { revalidate: false });
  }
  return <><Intro eyebrow="YOUR CREATIVE COLLECTION" title="Every idea has a place." description="Pick up where you left off, or revisit something worth watching."><Link className="primary" href="/generate/video"><Icon name="plus" size={16}/>Generate Video</Link></Intro>{jobs?<HistoryTable jobs={jobs} onRemove={removeJob}/>:<div className="panel loading">{error?"Your projects will appear when the backend is connected.":"Opening your project collection…"}</div>}</>;
}
