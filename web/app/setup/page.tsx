"use client";
import useSWR from "swr";
import {api} from "@/lib/api";
import type {StatusItem} from "@/lib/types";
import {Intro,SetupList} from "@/components/studio";
export default function Setup(){
  const {data:items,error}=useSWR<StatusItem[]>("/status",api,{refreshInterval:5000});
  return <><Intro eyebrow="A GOOD PLACE TO START" title="Set the stage for your stories." description="Connect your services and check that everything is ready to create."/>{items?<SetupList items={items}/>:<div className="panel loading">{error?"Connect the backend to check your setup.":"Checking your local setup…"}</div>}</>;
}
