import {redirect} from "next/navigation";

// The Generate Video page moved to /generate/video; keep old links and bookmarks working.
export default function OldNewVideo() {
  redirect("/generate/video");
}
