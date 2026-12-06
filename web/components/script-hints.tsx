import type { ScriptHint, ScriptHintField } from "@/lib/types";

export function HintSummary({ hints }: { hints: ScriptHint[] }) {
  const tips = hints.filter(hint => hint.code !== "local_match").length;
  const matches = hints.filter(hint => hint.code === "local_match").length;
  if (tips) return <p className="script-hint-summary" role="status">{tips} {tips === 1 ? "tip" : "tips"} to improve this script</p>;
  if (matches) return <p className="script-hint-summary positive" role="status">Local footage matches {matches} {matches === 1 ? "scene" : "scenes"}.</p>;
  return <p className="script-hint-summary" role="status">No script tips right now.</p>;
}

export function SceneHints({ hints, scene, field }: { hints: ScriptHint[]; scene: number; field: ScriptHintField }) {
  const selected = hints.filter(hint => hint.scene === scene && hint.field === field);
  if (!selected.length) return null;
  return <ul className="scene-hints" aria-label={`Scene ${scene} ${field.replace("_", " ")} hints`}>
    {selected.map((hint, index) => <li className={hint.code === "local_match" ? "positive" : "warning"} key={`${hint.code}-${index}`}>
      <span aria-hidden="true">{hint.code === "local_match" ? "✓" : "•"}</span>{hint.message}
    </li>)}
  </ul>;
}

export function needsCreatorClip(hints: ScriptHint[], scene: number) {
  return hints.some(hint => hint.scene === scene && hint.field === "visual_keyword" &&
    (hint.code === "abstract" || hint.code === "not_english"));
}
