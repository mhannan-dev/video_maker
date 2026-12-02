import {redirect} from "next/navigation";

// The New video page lives at /new/video; keep "/" working for old links and bookmarks.
export default function Home() {
  redirect("/new/video");
}
