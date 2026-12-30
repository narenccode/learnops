// Low-data mode (FR-X-09, design 3.4): the 360p copy of the screen with its sound, or without one only
// the camera off. It is offered after two stalls within a minute; the viewer chooses.
import { useRef, useState } from "react";

const WINDOW_MS = 60_000;

export function useLowData() {
  const [low, setLow] = useState(false);
  const [offer, setOffer] = useState(false);
  const last = useRef<number | null>(null);

  return {
    low,
    offer: offer && !low,
    choose: (on: boolean) => {
      setLow(on);
      setOffer(false);
    },
    stalled: () => {
      const now = Date.now();
      if (last.current !== null && now - last.current <= WINDOW_MS) setOffer(true);
      last.current = now;
    },
  };
}
