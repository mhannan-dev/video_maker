import {render,screen} from "@testing-library/react";
import {expect,test,vi} from "vitest";
import useSWR,{SWRConfig} from "swr";
import {activeRefresh} from "@/lib/api";
import type {Job} from "@/lib/types";

test("a job first fetched while running updates without a manual reload",async()=>{
  const fetcher=vi.fn().mockResolvedValueOnce({status:"running"}).mockResolvedValue({status:"succeeded"});
  function Progress(){
    const {data}=useSWR<Job>("polling-regression",fetcher,{refreshInterval:activeRefresh,dedupingInterval:0,refreshWhenHidden:true});
    return <p>{data?.status||"loading"}</p>;
  }
  render(<SWRConfig value={{provider:()=>new Map()}}><Progress/></SWRConfig>);
  await screen.findByText("running");
  await screen.findByText("succeeded",{}, {timeout:3500});
  expect(fetcher).toHaveBeenCalledTimes(2);
});
