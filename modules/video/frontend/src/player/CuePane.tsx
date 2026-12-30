// What a cue shows (FR-X-12, design 3.6): approved checkpoint questions drawn here (no H5P code is
// shipped), a picture, an allowed page in a sandbox, or a link to Moodle. Nothing is graded or stored.
import { useEffect, useRef, useState } from "react";

import { ApiError, getJson, postJson } from "../api";
import { fill, strings } from "../strings";
import type { CueActivity, PlayerCue, QuizQuestion } from "../types";

interface Props {
  id: string;
  cue: PlayerCue;
  /** False also for a required cue that was finished before. */
  required: boolean;
  done: () => void;
}

export function CuePane({ id, cue, required, done }: Props) {
  const heading = useRef<HTMLHeadingElement>(null);
  const [activity, setActivity] = useState<CueActivity | null>(null);
  const [problem, setProblem] = useState("");
  // The option chosen for each question, by its position.
  const [chosen, setChosen] = useState<Record<number, string>>({});
  const answered = Object.keys(chosen).length;
  const [attempt, setAttempt] = useState(0);

  useEffect(() => heading.current?.focus(), []);
  useEffect(() => {
    if (cue.type !== "h5p") return;
    let live = true;
    getJson<CueActivity>(`lessons/${id}/activities/${encodeURIComponent(cue.ref)}`)
      .then((found) => live && setActivity(found))
      .catch((error: unknown) => {
        const message = error instanceof ApiError ? error.message : strings.somethingWentWrong;
        if (live) setProblem(message);
      });
    return () => {
      live = false;
    };
  }, [id, cue, attempt]);

  const questions = activity?.kind === "quiz" ? activity.questions : [];
  // A required quiz waits for every answer, also when it could not be loaded: a failed request is
  // not a way past it.
  const waiting =
    required && cue.type === "h5p" && (activity === null || answered < questions.length);
  const skipping = !required && answered < Math.max(questions.length, 1) && cue.type === "h5p";

  const goOn = () => {
    if (questions.length > 0 && answered === questions.length) {
      const answers = questions.map((_, i) => chosen[i]);
      // Kept when progress is switched on; the lecture never waits for it, and nothing is graded.
      postJson(`lessons/${id}/activities/${encodeURIComponent(cue.ref)}`, { answers }).catch(
        () => undefined,
      );
    }
    done();
  };

  return (
    <section className="player-cue" aria-label={cue.label}>
      <h3 ref={heading} tabIndex={-1}>
        {cue.label}
      </h3>
      {problem !== "" && (
        <>
          <p role="alert">{problem}</p>
          <button
            type="button"
            onClick={() => {
              setProblem("");
              setAttempt((n) => n + 1);
            }}
          >
            {strings.playerRetry}
          </button>
        </>
      )}
      {cue.type === "h5p" && activity === null && problem === "" && <p>{strings.loading}</p>}
      {questions.map((q, i) => (
        <Question
          key={i}
          number={i}
          question={q}
          onAnswer={(option) => setChosen((all) => ({ ...all, [i]: option }))}
        />
      ))}
      {activity?.kind === "moodle" && (
        <p>
          <a href={activity.url} target="_blank" rel="noreferrer">
            {strings.playerOpenMoodle}
          </a>
        </p>
      )}
      {cue.type === "image" && cue.url && <img src={cue.url} alt={cue.label} />}
      {cue.type === "url" &&
        (cue.url ? (
          <iframe
            title={cue.label}
            src={cue.url}
            sandbox="allow-scripts allow-same-origin allow-forms"
            referrerPolicy="no-referrer"
          />
        ) : (
          <p>{strings.playerNoActivity}</p>
        ))}
      <button type="button" disabled={waiting} onClick={goOn}>
        {skipping ? strings.playerSkip : strings.playerContinue}
      </button>
    </section>
  );
}

function Question(props: {
  number: number;
  question: QuizQuestion;
  onAnswer: (option: string) => void;
}) {
  const { number, question: q, onAnswer } = props;
  const [chosen, setChosen] = useState<string | null>(null);
  // Sorted, so the right answer is not always first and the order stays the same every time.
  const options = [q.correct_answer, ...q.distractors].sort();
  return (
    <fieldset>
      <legend>{q.question}</legend>
      {options.map((option) => (
        <label key={option}>
          <input
            type="radio"
            name={`cue-question-${number}`}
            checked={chosen === option}
            disabled={chosen !== null}
            onChange={() => {
              setChosen(option);
              onAnswer(option);
            }}
          />
          {option}
        </label>
      ))}
      {chosen !== null && (
        <>
          <p role="status">
            {chosen === q.correct_answer
              ? strings.playerRight
              : fill(strings.playerWrong, { answer: q.correct_answer })}
          </p>
          {q.explanation && <p>{q.explanation}</p>}
        </>
      )}
    </fieldset>
  );
}
