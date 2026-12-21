import { useEffect, useRef } from "react";

/** A browser drops keyboard focus from a button when it is disabled for a request. Put it back when the
    request is over, unless the person has moved on to something else (UI-03). */
export function useFocusBack(busy: boolean) {
  const button = useRef<HTMLButtonElement>(null);
  const was = useRef(busy);
  useEffect(() => {
    if (was.current && !busy && document.activeElement === document.body) button.current?.focus();
    was.current = busy;
  }, [busy]);
  return button;
}
