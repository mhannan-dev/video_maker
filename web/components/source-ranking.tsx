import type {MediaRanking} from "@/lib/types";

const labels={semantic:"Semantic relevance",quality:"Metadata quality",keyword:"Keyword relevance",aspect:"Aspect ratio fit",continuity:"Metadata continuity"} as const;
export function SourceRanking({ranking}:{ranking:MediaRanking}){
  return <details className="source-ranking"><summary>Why this clip · {(ranking.total*100).toFixed(1)}%</summary>
    <p>{ranking.reason}</p><dl>{(Object.keys(labels) as (keyof typeof labels)[]).map(key=><div key={key}>
      <dt>{labels[key]} · {Math.round(ranking.weights[key]*100)}% weight</dt>
      <dd>{(ranking.components[key]*100).toFixed(1)}%</dd></div>)}</dl><p className="field-hint">{ranking.basis}</p>
  </details>;
}
