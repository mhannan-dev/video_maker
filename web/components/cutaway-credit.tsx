import type {Source} from "@/lib/types";

export function CutawayCredit({source}:{source:NonNullable<Source["cutaway"]>}) {
  return <div className="field-hint"><strong>Cutaway · {source.provider}</strong>
    <p>{source.keyword}{source.author ? ` · ${source.author}` : ""}</p>
    {/^https:\/\//.test(source.page_url) && <a className="text-link" href={source.page_url} target="_blank" rel="noopener">View cutaway ↗</a>}
    {/^https:\/\//.test(source.license_url) && <a className="licence-link" href={source.license_url} target="_blank" rel="noopener">Cutaway licence</a>}
  </div>;
}
