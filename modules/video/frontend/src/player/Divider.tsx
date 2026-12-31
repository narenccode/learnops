// The divider between the two panes (PRD C6.4): drag it, or use the arrow keys. The width is set as a
// CSS variable on the stage, so the videos are never drawn again and playback does not stop.
import { useEffect, useRef, useState, type RefObject } from "react";

import { strings } from "../strings";

const MIN = 25;
const MAX = 85;
const STEP = 5;
const START: Record<string, number> = { dual: 75, side: 50 };

interface Props {
  stage: RefObject<HTMLDivElement | null>;
  mode: string;
}

export function Divider({ stage, mode }: Props) {
  const [chosen, setChosen] = useState<number | null>(null);
  const dragging = useRef(false);
  const start = START[mode];
  const value = chosen ?? start;
  const move = (to: number) => setChosen(Math.round(Math.min(MAX, Math.max(MIN, to))));

  useEffect(() => {
    // On the parent, so that the stage and this divider both read it.
    if (chosen !== null)
      stage.current?.parentElement?.style.setProperty("--player-split", `${chosen}%`);
  }, [chosen, stage]);

  if (start === undefined || value === undefined) return null;
  return (
    <div
      className="player-divider"
      role="separator"
      aria-orientation="vertical"
      aria-label={strings.playerDivider}
      aria-valuemin={MIN}
      aria-valuemax={MAX}
      aria-valuenow={value}
      tabIndex={0}
      onKeyDown={(e) => {
        const to: Record<string, number> = {
          ArrowLeft: value - STEP,
          ArrowRight: value + STEP,
          Home: MIN,
          End: MAX,
        };
        const next = to[e.key];
        if (next === undefined) return;
        e.preventDefault();
        move(next);
      }}
      onPointerDown={(e) => {
        dragging.current = true;
        e.currentTarget.setPointerCapture(e.pointerId);
      }}
      onPointerMove={(e) => {
        const box = stage.current?.getBoundingClientRect();
        if (dragging.current && box?.width) move(((e.clientX - box.left) / box.width) * 100);
      }}
      onPointerUp={() => (dragging.current = false)}
      onPointerCancel={() => (dragging.current = false)}
    />
  );
}
