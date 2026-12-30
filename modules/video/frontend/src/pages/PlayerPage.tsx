import { useEffect, useRef, useState } from "react";

import { getJson, readSession } from "../api";
import { ChapterList, SlideStrip } from "../player/LessonNavigation";
import { MODES, rememberedMode, rememberMode, type Mode } from "../player/modes";
import { fill, strings } from "../strings";
import type { PlayerData, PlayerTrack } from "../types";
import { time as clock } from "./Chapters";
import { useLoad } from "./useLoad";

const load = (id: string) => getJson<PlayerData>(`lessons/${id}/player`);

/** A link to the player, shown only when its route answers: with FEATURE_PLAYER off there is none. */
export function PlayerLink({ id }: { id: string }) {
  const [there, setThere] = useState(false);
  useEffect(() => {
    let live = true;
    load(id)
      .then((data) => live && setThere(Array.isArray(data.tracks)))
      .catch(() => live && setThere(false));
    return () => {
      live = false;
    };
  }, [id]);
  if (!there) return null;
  return (
    <p>
      <a href={`#/play/${id}`}>{strings.playerOpen}</a>
    </p>
  );
}

export function PlayerPage({ id }: { id: string }) {
  // The course is read before the player is drawn, so a layout chosen at once is still remembered.
  const [state] = useLoad(
    () =>
      Promise.all([
        load(id),
        readSession().then(
          (session) => session.course,
          () => "",
        ),
      ]),
    () => null,
  );
  return (
    <section aria-labelledby="player-title">
      <p>
        <a href={`#/lessons/${id}`}>{strings.playerBack}</a>
      </p>
      {state.status === "loading" && <p>{strings.loading}</p>}
      {state.status === "failed" && <p role="alert">{state.message}</p>}
      {state.status === "ready" && <Player data={state.data[0]} course={state.data[1]} />}
    </section>
  );
}

/** Both videos stay in the page in every layout, so changing it never stops playback. The first one is
 * the master: it has the sound and gives the time. Drift correction and speed come next (FR-X-04, 05). */
function Player({ data, course }: { data: PlayerData; course: string }) {
  const stage = useRef<HTMLDivElement>(null);
  const [picked, setPicked] = useState<Mode | null>(null);
  const [failed, setFailed] = useState<readonly string[]>([]);
  const [playing, setPlaying] = useState(false);
  const [now, setNow] = useState(0);

  const track = (role: string): PlayerTrack | undefined =>
    failed.includes(role) ? undefined : data.tracks.find((t) => t.role === role);
  const screenTrack = data.mode === "dual" ? track("screen") : undefined;
  const cameraTrack = screenTrack ? track("camera") : undefined;
  const main = track("main");
  const shown = screenTrack
    ? [screenTrack, ...(cameraTrack ? [cameraTrack] : [])]
    : main
      ? [main]
      : [];
  const dual = shown.length === 2;
  const mode: Mode | "single" = !screenTrack
    ? "single"
    : cameraTrack
      ? (picked ?? rememberedMode(course))
      : "slides";

  const videos = () => [...(stage.current?.querySelectorAll("video") ?? [])];
  const pauseAll = () => videos().forEach((v) => v.pause());
  const playAll = () =>
    videos().forEach((v) => {
      // A refused start (the browser's autoplay rules) leaves the button on "Play" to press again.
      void v.play().catch(() => setPlaying(false));
    });
  const seek = (seconds: number) => {
    videos().forEach((v) => (v.currentTime = seconds));
    setNow(seconds);
  };
  const choose = (next: Mode) => {
    setPicked(next);
    rememberMode(course, next);
  };
  const lost = (role: string) => {
    // Losing the sound track changes the source, so everything stops and is started again.
    if (role !== "camera") {
      pauseAll();
      setPlaying(false);
    }
    setFailed((roles) => [...roles, role]);
  };

  return (
    <>
      <h2 id="player-title">{data.title}</h2>
      {!data.approved && <p className="player-draft">{strings.playerDraft}</p>}
      {failed.includes("camera") && <p role="alert">{strings.playerNoCamera}</p>}
      {failed.includes("screen") && <p role="alert">{strings.playerNoSlides}</p>}
      {shown.length === 0 && <p role="alert">{strings.playerNoVideo}</p>}
      {dual && (
        <div role="group" aria-label={strings.playerLayout} className="player-modes">
          {MODES.map((m) => (
            <button key={m} type="button" aria-pressed={mode === m} onClick={() => choose(m)}>
              {strings.playerModes[m]}
            </button>
          ))}
        </div>
      )}
      <div ref={stage} className="player-stage" data-mode={mode}>
        {shown.map((t, i) => (
          <video
            key={t.role}
            data-role={t.role}
            src={t.url}
            aria-label={strings.playerTracks[t.role]}
            poster={i === 0 ? (data.poster ?? undefined) : undefined}
            muted={i > 0}
            playsInline
            preload="metadata"
            onError={() => lost(t.role)}
            onLoadedMetadata={(e) => (e.currentTarget.currentTime = now)}
            onPlay={i === 0 ? () => setPlaying(true) : undefined}
            onPause={i === 0 ? () => setPlaying(false) : undefined}
            onTimeUpdate={i === 0 ? (e) => setNow(e.currentTarget.currentTime) : undefined}
            onEnded={i === 0 ? pauseAll : undefined}
          />
        ))}
      </div>
      {shown.length > 0 && (
        <div className="player-controls">
          <button
            type="button"
            onClick={() => {
              if (playing) pauseAll();
              else playAll();
              setPlaying(!playing);
            }}
          >
            {playing ? strings.playerPause : strings.playerPlay}
          </button>
          <input
            type="range"
            list="player-chapter-marks"
            aria-label={strings.playerSeek}
            aria-valuetext={clock(now)}
            min={0}
            max={data.duration_s}
            step={1}
            value={now}
            onChange={(e) => seek(Number(e.target.value))}
          />
          <span>{fill(strings.playerTime, { now: clock(now), all: clock(data.duration_s) })}</span>
          <datalist id="player-chapter-marks">
            {(data.chapters ?? []).map((c) => (
              <option key={c.start} value={c.start} />
            ))}
          </datalist>
        </div>
      )}
      {shown.length > 0 && (
        <>
          <SlideStrip slides={data.slides ?? []} now={now} seek={seek} />
          <ChapterList chapters={data.chapters ?? []} now={now} seek={seek} />
        </>
      )}
    </>
  );
}
