import { fill, strings } from "../strings";
import type { Lesson } from "../types";

export function stepName(name: string | null): string {
  if (name === null) return "";
  return (strings.steps as Record<string, string>)[name] ?? name;
}

/** The state as words, never colour alone (UI-03). */
export function StateLabel({ lesson }: { lesson: Lesson }) {
  return (
    <span className={`state state-${lesson.state}`}>
      {strings.states[lesson.state]}
      {lesson.state === "processing" && lesson.current_step !== null
        ? `: ${stepName(lesson.current_step)}`
        : ""}
      {lesson.state === "failed" && lesson.failed_step !== null
        ? ` (${fill(strings.failedAt, { step: stepName(lesson.failed_step) })})`
        : ""}
    </span>
  );
}
