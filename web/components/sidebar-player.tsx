import Link from "next/link";
import {videoUrl} from "@/lib/api";
import {FALLBACK_CANVAS_FORMATS, canvasRatio} from "@/lib/canvas";
import type {Job} from "@/lib/types";
import {Icon} from "./shell";

/** The newest finished video, shown in the creation sidebar in place of the inspiration poster. */
export function SidebarPlayer({job}: {job: Job}) {
  const format = FALLBACK_CANVAS_FORMATS.some(item => item.value === job.options.format) ? job.options.format : "landscape";
  const title = job.title || job.topic;
  return <section className="sidebar-player" aria-labelledby="latest-video-title">
    <div className={`sidebar-player-frame ${format}`}>
      <video aria-label="Latest video" controls playsInline preload="metadata" src={videoUrl(job.id)} />
    </div>
    <div className="sidebar-player-body">
      <span className="sidebar-player-pill"><Icon name="check" size={11} />Ready · {canvasRatio(format)}</span>
      <h3 id="latest-video-title">{title}</h3>
      <p className="sidebar-player-meta">{job.options.resolution || "1080p"} · {job.options.duration}s target</p>
      <div className="sidebar-player-actions">
        <Link className="text-link" href={`/jobs/${job.id}`}>Open project<Icon name="chevron" size={13} /></Link>
        <a className="text-link" href={videoUrl(job.id, true)} download><Icon name="download" size={13} />Download MP4</a>
      </div>
    </div>
  </section>;
}
