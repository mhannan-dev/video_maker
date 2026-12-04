import type {Source} from "@/lib/types";

/** Credit for extra footage in a scene: a cutaway, or a fill clip that covers a short main clip. */
export function CutawayCredit({source, label = "Cutaway"}:{source:NonNullable<Source["cutaway"]>; label?:"Cutaway"|"Fill clip"}) {
  const noun = label === "Cutaway" ? "cutaway" : "fill clip";
  return <div className="field-hint"><strong>{label} · {source.provider}</strong>
    <p>{source.keyword}{source.author ? ` · ${source.author}` : ""}</p>
    {/^https:\/\//.test(source.page_url) && <a className="text-link" href={source.page_url} target="_blank" rel="noopener">View {noun} ↗</a>}
    {/^https:\/\//.test(source.license_url) && <a className="licence-link" href={source.license_url} target="_blank" rel="noopener">{label === "Cutaway" ? "Cutaway" : "Fill clip"} licence</a>}
  </div>;
}
