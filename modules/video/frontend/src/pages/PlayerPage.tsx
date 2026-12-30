import { useEffect, useLayoutEffect, useRef, useState } from "react";

import { getJson, readSession } from "../api";
import { ChapterList, SlideStrip } from "../player/LessonNavigation";
import { useLowData } from "../player/lowData";
import { MODES, rememberedMode, rememberMode, type Mode } from "../player/modes";
import { CHECK_MS, correction, SPEEDS } from "../player/sync";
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
 * the master: it has the sound and gives the time; the other one is kept with it (FR-X-04). */
function Player({ data, course }: { data: PlayerData; course: string }) {
  const stage = useRef<HTMLDivElement>(null);
  const [picked, setPicked] = useState<Mode | null>(null);
  const [failed, setFailed] = useState<readonly string[]>([]);
  const [playing, setPlaying] = useState(false);
  const [now, setNow] = useState(0);
  const [speed, setSpeed] = useState(1);
  // True while both are paused because one is waiting for data; `playing` stays the viewer's wish.
  const holding = useRef(false);
  const [buffering, setBuffering] = useState(false);
  const { low, offer, choose: setLowData, stalled } = useLowData();

  const track = (role: string): PlayerTrack | undefined =>
    failed.includes(role) ? undefined : data.tracks.find((t) => t.role === role);
  // In low-data mode the 360p copy (made from the screen, with its sound) plays alone.
  const small = low ? track("main-low") : undefined;
  const screenTrack = data.mode === "dual" && !small ? track("screen") : undefined;
  const cameraTrack = screenTrack && !low ? track("camera") : undefined;
  const main = small ?? track("main");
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

  useEffect(() => {
    if (!dual || !playing) return;
    const align = () => {
      const [master, follower] = stage.current?.querySelectorAll("video") ?? [];
      if (!master || !follower || holding.current || follower.seeking || follower.ended) return;
      const { rate, time } = correction(master.currentTime, follower.currentTime, speed);
      follower.playbackRate = rate;
      if (time !== undefined) follower.currentTime = time;
    };
    const timer = window.setInterval(align, CHECK_MS);
    // A hidden tab may run timers slowly, so the two are aligned again when it is shown.
    document.addEventListener("visibilitychange", align);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", align);
    };
  }, [dual, playing, speed]);

  const videos = () => [...(stage.current?.querySelectorAll("video") ?? [])];
  const pauseAll = () => videos().forEach((v) => v.pause());
  const playAll = () =>
    videos().forEach((v) => {
      // A refused start (the browser's autoplay rules) leaves the button on "Play" to press again.
      void v.play().catch(() => setPlaying(false));
    });
  const hold = (waiting: boolean) => {
    holding.current = waiting;
    setBuffering(waiting);
  };
  const waitForData = (video: HTMLVideoElement) => {
    // A wait that playback did not cause (starting, seeking) is not a stall.
    if (playing && !holding.current && !video.seeking && now > 0) stalled();
    if (!dual || !playing || holding.current) return;
    hold(true);
    pauseAll();
  };
  const goOn = () => {
    // 3 is HAVE_FUTURE_DATA: enough to play on.
    if (!holding.current || !videos().every((v) => v.readyState >= 3)) return;
    hold(false);
    playAll();
  };
  const changeSpeed = (next: number) => {
    setSpeed(next);
    videos().forEach((v) => (v.playbackRate = next));
  };
  const seek = (seconds: number) => {
    videos().forEach((v) => (v.currentTime = seconds));
    setNow(seconds);
  };
  const choose = (next: Mode) => {
    setPicked(next);
    rememberMode(course, next);
  };
  // Changing the quality replaces videos: stop, then carry on once the new ones are in the page.
  const resume = useRef(false);
  const changeData = (on: boolean) => {
    resume.current = playing;
    hold(false);
    pauseAll();
    setLowData(on);
  };
  useLayoutEffect(() => {
    if (!resume.current) return;
    resume.current = false;
    videos().forEach((v) => (v.playbackRate = speed));
    playAll();
    // Only when the mode changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [low]);
  const lost = (role: string) => {
    // Losing the sound track changes the source, so everything stops and is started again.
    if (role !== "camera") {
      hold(false);
      pauseAll();
      setPlaying(false);
    } else if (holding.current) {
      // The wait was for the camera: the slides go on without it.
      hold(false);
      const master = videos()[0];
      void master?.play().catch(() => setPlaying(false));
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
      {offer && (
        <p role="status">
          {strings.playerLowOffer}{" "}
          <button type="button" onClick={() => changeData(true)}>
            {strings.playerLowSwitch}
          </button>
        </p>
      )}
      {low && !small && <p role="status">{strings.playerNoLowCopy}</p>}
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
            onLoadedMetadata={(e) => {
              e.currentTarget.currentTime = now;
              e.currentTarget.playbackRate = speed;
            }}
            onWaiting={(e) => waitForData(e.currentTarget)}
            onCanPlay={goOn}
            onPlay={i === 0 ? () => setPlaying(true) : undefined}
            onPause={
              i === 0
                ? // Not the viewer: a video being replaced, or one paused while the mode changes.
                  (e) =>
                    e.currentTarget.isConnected &&
                    !holding.current &&
                    !resume.current &&
                    setPlaying(false)
                : undefined
            }
            onTimeUpdate={i === 0 ? (e) => setNow(e.currentTarget.currentTime) : undefined}
            onEnded={i === 0 ? pauseAll : undefined}
          />
        ))}
      </div>
      {buffering && <p role="status">{strings.playerBuffering}</p>}
      {shown.length > 0 && (
        <div className="player-controls">
          <button
            type="button"
            onClick={() => {
              hold(false);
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
          <button type="button" aria-pressed={low} onClick={() => changeData(!low)}>
            {strings.playerLowData}
          </button>
          <label>
            {strings.playerSpeed}{" "}
            <select value={speed} onChange={(e) => changeSpeed(Number(e.target.value))}>
              {SPEEDS.map((s) => (
                <option key={s} value={s}>
                  {fill(strings.playerRate, { speed: String(s) })}
                </option>
              ))}
            </select>
          </label>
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
