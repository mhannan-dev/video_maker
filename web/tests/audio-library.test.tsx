import {fireEvent,render,screen,waitFor} from "@testing-library/react";
import {afterEach,expect,test,vi} from "vitest";
import {AudioLibraryImport} from "@/components/audio-library";
import * as client from "@/lib/api";
afterEach(()=>vi.restoreAllMocks());
test("opens the official library and requires a downloaded MP3",()=>{
 render(<AudioLibraryImport onImported={vi.fn()}/>);
 fireEvent.click(screen.getByText("Use YouTube Audio Library music"));
 expect(screen.getByRole("link",{name:/Open YouTube/})).toHaveAttribute("href","https://www.youtube.com/audiolibrary");
 fireEvent.click(screen.getByRole("button",{name:"Import and select track"}));
 expect(screen.getByRole("alert")).toHaveTextContent("Choose an MP3");
});
test("imports an MP3 with its credits and selects the returned track",async()=>{
 const record={filename:"youtube-id.mp3",title:"Calm",artist:"Artist",attribution_required:true,attribution:"Credit Artist"};
 const request=vi.spyOn(client,"api").mockResolvedValue(record),selected=vi.fn();
 render(<AudioLibraryImport onImported={selected}/>);
 fireEvent.click(screen.getByText("Use YouTube Audio Library music"));
 fireEvent.change(screen.getByLabelText(/Audio Library MP3/),{target:{files:[new File(["ID3audio"],"Calm.mp3",{type:"audio/mpeg"})]}});
 fireEvent.change(screen.getByLabelText("Attribution text from YouTube"),{target:{value:"Credit Artist"}});
 fireEvent.click(screen.getByLabelText("This track requires attribution"));
 fireEvent.click(screen.getByRole("button",{name:"Import and select track"}));
 await waitFor(()=>expect(selected).toHaveBeenCalledWith(record));
 expect(JSON.parse(request.mock.calls[0][1]!.body as string).attribution_required).toBe(true);
});
