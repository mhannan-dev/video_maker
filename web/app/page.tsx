import {redirect} from "next/navigation";

// The Generate Video page lives at /generate/video; keep "/" working for old links and bookmarks.
export default function Home() {
  redirect("/generate/video");
}
