import { useEffect, useRef, useState } from "react";

import { getJson } from "../api";
import { move } from "../reorder";
import { fill, strings } from "../strings";
import type { ActivityOutline, Outline, SectionOutline } from "../types";
import { useLoad } from "./useLoad";

/** The first order of each week's activities, by idnumber; the page keeps a changed order next to it. */
type Orders = Record<number, readonly string[]>;

const firstOrder = (sections: SectionOutline[]): Orders =>
  Object.fromEntries(sections.map((s) => [s.number, s.activities.map((a) => a.idnumber)]));

export function OutlinePage({ id }: { id: string }) {
  const [state] = useLoad(
    () => getJson<Outline>(`api/packages/${id}/outline`),
    () => null,
  );
  return (
    <section aria-labelledby="outline-title">
      <p>
        <a href={`#/packages/${id}`}>{strings.backToPackage}</a>
      </p>
      <h2 id="outline-title">{strings.outlineTitle}</h2>
      {state.status === "loading" && <p role="status">{strings.loading}</p>}
      {state.status === "failed" && <p role="alert">{state.message}</p>}
      {state.status === "ready" &&
        (state.data.sections.length === 0 ? (
          <p>{strings.outlineEmpty}</p>
        ) : (
          <Weeks packageId={id} sections={state.data.sections} />
        ))}
    </section>
  );
}

function Weeks({ packageId, sections }: { packageId: string; sections: SectionOutline[] }) {
  const [first] = useState(() => firstOrder(sections));
  const [orders, setOrders] = useState<Orders>(first);
  const [said, setSaid] = useState("");
  const [focus, setFocus] = useState<{ id: string; down: boolean } | null>(null);
  const message = useRef<HTMLParagraphElement>(null);
  const changed = sections.some(
    (s) => orders[s.number]?.join("\n") !== first[s.number]?.join("\n"),
  );

  // After a move the button that was pressed is in a new place (or disabled at an end): keep keyboard focus
  // on it, or on the other button of the same item, so the person can press again.
  useEffect(() => {
    if (focus === null) return;
    const wanted = document.querySelector<HTMLButtonElement>(
      `[data-move="${CSS.escape(focus.id)}"][data-dir="${focus.down ? "down" : "up"}"]`,
    );
    const other = document.querySelector<HTMLButtonElement>(
      `[data-move="${CSS.escape(focus.id)}"][data-dir="${focus.down ? "up" : "down"}"]`,
    );
    (wanted !== null && !wanted.disabled ? wanted : other)?.focus();
  }, [focus, orders]);

  function press(section: SectionOutline, activity: ActivityOutline, by: number) {
    const current = orders[section.number] ?? [];
    const from = current.indexOf(activity.idnumber);
    const next = move(current, from, by);
    if (next === current) return;
    setOrders({ ...orders, [section.number]: next });
    setFocus({ id: activity.idnumber, down: by > 0 });
    setSaid(
      fill(strings.moved, {
        title: activity.title,
        place: next.indexOf(activity.idnumber) + 1,
        total: next.length,
      }),
    );
  }

  return (
    <>
      <p role="status" aria-live="polite" className="hint" ref={message} tabIndex={-1}>
        {said}
      </p>
      {changed && (
        <p className="actions">
          <span>{strings.orderNotSaved}</span>
          <button
            type="button"
            onClick={() => {
              setOrders(first);
              setSaid(strings.orderReset);
              setFocus(null);
              message.current?.focus(); // this button is about to go (UI-03)
            }}
          >
            {strings.resetOrder}
          </button>
        </p>
      )}
      {sections.map((section) => {
        const byId = new Map(section.activities.map((a) => [a.idnumber, a]));
        const ordered = (orders[section.number] ?? [])
          .map((key) => byId.get(key))
          .filter((a): a is ActivityOutline => a !== undefined);
        const heading = `week-${section.number}`;
        return (
          <section key={section.number} aria-labelledby={heading}>
            <h3 id={heading}>
              {fill(strings.weekHeading, { number: section.number, title: section.title })}
            </h3>
            <p>
              <a href={`#/packages/${packageId}/weeks/${section.number}`}>
                {fill(strings.previewWeek, { number: section.number })}
              </a>
            </p>
            {ordered.length === 0 ? (
              <p>{strings.weekEmpty}</p>
            ) : (
              <ol className="activities">
                {ordered.map((activity, index) => (
                  <li key={activity.idnumber}>
                    <span className="activity-text">
                      <strong>{activity.title}</strong>
                      <small>
                        {" "}
                        {fill(strings.activityKind, { type: activity.type, id: activity.idnumber })}
                        {activity.points === null
                          ? ""
                          : `, ${fill(strings.activityPoints, { points: activity.points })}`}
                      </small>
                    </span>
                    <span className="actions">
                      <a
                        href={`#/packages/${packageId}/activities/${encodeURIComponent(activity.idnumber)}`}
                        aria-label={fill(strings.editActivity, { title: activity.title })}
                      >
                        {strings.editButton}
                      </a>
                      <button
                        type="button"
                        data-move={activity.idnumber}
                        data-dir="up"
                        aria-label={fill(strings.moveUp, { title: activity.title })}
                        disabled={index === 0}
                        onClick={() => press(section, activity, -1)}
                      >
                        {strings.moveButtonUp}
                      </button>
                      <button
                        type="button"
                        data-move={activity.idnumber}
                        data-dir="down"
                        aria-label={fill(strings.moveDown, { title: activity.title })}
                        disabled={index === ordered.length - 1}
                        onClick={() => press(section, activity, 1)}
                      >
                        {strings.moveButtonDown}
                      </button>
                    </span>
                  </li>
                ))}
              </ol>
            )}
          </section>
        );
      })}
    </>
  );
}
