"use client";
import type { CreatorScript, ScriptScene } from "@/lib/types";
import type { LanguageCode, ScriptHint } from "@/lib/types";
import { useScriptHints } from "@/lib/use-script-hints";
import { HintSummary, SceneHints } from "./script-hints";

export const MAX_NARRATION = 2000;
export const MAX_KEYWORD = 60;

/** First problem in a reviewed script, or null when it can be submitted. */
export function draftProblem(draft: CreatorScript): string | null {
  if (!draft.title.trim()) return "Give the video a title.";
  if (!draft.scenes.length) return "Keep at least one scene.";
  for (const [index, scene] of draft.scenes.entries()) {
    if (!scene.narration.trim()) return `Scene ${index + 1} needs narration.`;
    if (!scene.visual_keyword.trim()) return `Give scene ${index + 1} a visual keyword.`;
  }
  return null;
}

/** Trimmed copy for the job request. */
export function cleanDraft(draft: CreatorScript): CreatorScript {
  return { title: draft.title.trim(), scenes: draft.scenes.map(scene => ({ narration: scene.narration.trim(), visual_keyword: scene.visual_keyword.trim() })) };
}

/** Editable review of a drafted script: the narration shown here is what the video will say. */
export function ScriptReview({ draft, onChange, onDiscard, duration, language, initialHints }: {
  draft: CreatorScript; onChange: (draft: CreatorScript) => void; onDiscard: () => void;
  duration: number; language: LanguageCode; initialHints: ScriptHint[];
}) {
  const hints = useScriptHints(draft, duration, language, initialHints);
  function changeScene(index: number, patch: Partial<ScriptScene>) {
    onChange({ ...draft, scenes: draft.scenes.map((scene, position) => position === index ? { ...scene, ...patch } : scene) });
  }
  function removeScene(index: number) {
    onChange({ ...draft, scenes: draft.scenes.filter((_, position) => position !== index) });
  }
  return <section className="field script-review" aria-label="Review your script">
    <div className="script-review-head">
      <strong>Review your script</strong>
      <button type="button" className="text-link" onClick={onDiscard}>Discard draft</button>
    </div>
    <p className="field-hint">Edit anything before the video is made. The narration below is spoken word for word.</p>
    <div className="field">
      <label htmlFor="draft-title">Video title</label>
      <input id="draft-title" value={draft.title} maxLength={200} onChange={event => onChange({ ...draft, title: event.target.value })} />
    </div>
    <HintSummary hints={hints} />
    <ol className="script-review-scenes">
      {draft.scenes.map((scene, index) => {
        const number = index + 1;
        return <li className="field script-review-scene" key={number}>
          <div className="script-review-head">
            <strong>Scene {number}</strong>
            {draft.scenes.length > 1 && <button type="button" className="text-link" onClick={() => removeScene(index)}>Remove scene {number}</button>}
          </div>
          <label htmlFor={`draft-narration-${number}`}>Scene {number} narration</label>
          <textarea id={`draft-narration-${number}`} rows={3} value={scene.narration} maxLength={MAX_NARRATION} aria-invalid={!scene.narration.trim()} onChange={event => changeScene(index, { narration: event.target.value })} />
          <SceneHints hints={hints} scene={number} field="narration" />
          <label htmlFor={`draft-keyword-${number}`}>Scene {number} visual keyword</label>
          <input id={`draft-keyword-${number}`} value={scene.visual_keyword} maxLength={MAX_KEYWORD} aria-invalid={!scene.visual_keyword.trim()} onChange={event => changeScene(index, { visual_keyword: event.target.value })} />
          <SceneHints hints={hints} scene={number} field="visual_keyword" />
        </li>;
      })}
    </ol>
  </section>;
}
