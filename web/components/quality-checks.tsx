import type {QaCheck, QaReport} from "@/lib/types";
import {Icon} from "./shell";

const titles: Record<QaCheck["id"], string> = {
  duration: "Video length",
  black_frames: "Black picture",
  frozen_frames: "Frozen picture",
  silence: "Silence during narration",
  loudness: "Loudness",
  true_peak: "Audio peaks",
  caption_timing: "Caption timing",
  held_scene: "Short footage",
};

export function clock(seconds: number) {
  const whole = Math.max(0, Math.round(seconds));
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

function where(check: QaCheck) {
  const details = check.details || {};
  const parts: string[] = [];
  if (typeof details.scene === "number") parts.push(`Scene ${details.scene}`);
  if (typeof details.start === "number" && typeof details.end === "number") parts.push(`${clock(details.start)}–${clock(details.end)}`);
  return parts.join(" · ");
}

/** Post-render technical checks; warnings never block playing or downloading the video. */
export function QualityChecks({report}: {report: QaReport | null}) {
  let body;
  if (!report) {
    body = <p className="field-hint">No quality report exists for this video. Videos rendered from now on are checked automatically.</p>;
  } else if (report.status === "unavailable") {
    body = <p className="field-hint">Quality checks were unavailable for this render. The video itself is fine to watch and download.</p>;
  } else {
    const warnings = report.checks.filter(check => !check.ok);
    body = warnings.length
      ? <ul className="quality-list">{warnings.map((check, index) => {
          const place = where(check);
          return <li key={index}><strong>{titles[check.id] || check.id}</strong>{place && <span className="muted small"> · {place}</span>}<p className="field-hint">{check.message}</p></li>;
        })}</ul>
      : <p className="quality-passed"><Icon name="check" size={15} /> All checks passed: length, picture, sound and captions look right.</p>;
  }
  const count = report && report.status !== "unavailable" ? report.checks.filter(check => !check.ok).length : 0;
  return <section className="panel section-spacer" aria-labelledby="quality-heading"><div className="panel-heading"><div><h2 id="quality-heading">Quality checks</h2><p>Automatic checks of the finished video. Warnings never block your download.</p></div>{count > 0 && <span className="count-label">{count} {count === 1 ? "warning" : "warnings"}</span>}</div><div style={{padding: "0 24px 20px"}}>{body}</div></section>;
}
