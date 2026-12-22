/** A refusal or failure: what happened, then what to do next (PRD UI-05). */
export function Problem({ message, hint }: { message: string; hint: string }) {
  return (
    <div role="alert" className="problem-box">
      <p>{message}</p>
      {hint !== "" && <p className="hint">{hint}</p>}
    </div>
  );
}
