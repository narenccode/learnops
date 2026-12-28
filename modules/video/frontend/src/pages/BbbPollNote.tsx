import { useEffect, useState } from "react";

import { getJson } from "../api";
import { strings } from "../strings";

/** When the BigBlueButton poller last finished (FR-V-09). It stays silent when the route fails or answers
 *  without the field, so an older server or a failure never breaks the lesson list. */
export function BbbPollNote() {
  const [polled, setPolled] = useState<string | null | undefined>(undefined);

  useEffect(() => {
    let live = true;
    getJson<{ last_poll?: string | null }>("bbb-poll")
      .then((body) => {
        if (live) setPolled(body.last_poll);
      })
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, []);

  if (polled === undefined) return null;
  return (
    <p className="hint">
      {polled === null
        ? strings.bbbPollNever
        : strings.bbbPollLast + new Date(polled).toLocaleString()}
    </p>
  );
}
