import { useEffect, useLayoutEffect, useRef, useState } from "react";

import { getJson, readSession } from "../api";
import { languageName, needsCors, showCaptions } from "../player/captions";
import { CuePane } from "../player/CuePane";
import { Divider } from "../player/Divider";
import { FullScreen, leaveFullScreen } from "../player/FullScreen";
import { ChapterList, SlideStrip } from "../player/LessonNavigation";
import { useLowData } from "../player/lowData";
import { MODES, rememberedMode, rememberMode, type Mode } from "../player/modes";
import { forgetPlace, keepPlace, keptPlace } from "../player/place";
import { useRenewal } from "../player/renew";
import { CHECK_MS, correction, SPEEDS } from "../player/sync";
import { Transcript } from "../player/Transcript";
import { useCues } from "../player/useCues";
import { useProgress } from "../player/useProgress";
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
          (session) => ({ course: session.course, person: session.person }),
          () => ({ course: "", person: "" }),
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
      {state.status === "ready" && (
        <Player
          id={id}
          data={state.data[0]}
          course={state.data[1].course}
          person={state.data[1].person}
        />
      )}
    </section>
  );
}

/** Both videos stay in the page in every layout, so changing it never stops playback. The first one is
 * the master: it has the sound and gives the time; the other one is kept with it (FR-X-04). */
function Player({
  id,
  data: first,
  course,
  person,
}: {
  id: string;
  data: PlayerData;
  course: string;
  person: string;
}) {
  const renewal = useRenewal(id, first);
  const { data, next, ready, take, drop } = renewal;
  // Where playback was when new addresses were taken, to carry on from there.
  const resume = useRef<{ time: number; playing: boolean } | null>(null);
  const stage = useRef<HTMLDivElement>(null);
  const [picked, setPicked] = useState<Mode | null>(null);
  const [failed, setFailed] = useState<readonly string[]>([]);
  const [playing, setPlaying] = useState(false);
  const [now, setNow] = useState(0);
  const cue = useCues(id, data.cues ?? []);
  const [speed, setSpeed] = useState(1);
  // True while both are paused because one is waiting for data; `playing` stays the viewer's wish.
  const holding = useRef(false);
  const [buffering, setBuffering] = useState(false);
  const { low, offer, choose: setLowData, stalled } = useLowData();
  const [captions, setCaptions] = useState(""); // the language shown; "" is off
  const tracks = data.captions ?? [];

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

  // Set below, once `seek` exists.
  const goBack = useRef<(seconds: number) => void>(() => undefined);
  const progress = useProgress(
    id,
    playing,
    data.duration_s,
    mode === "single" ? null : mode,
    (at) => goBack.current(at),
  );

  useEffect(() => {
    if (!dual || !playing) return;
    const align = () => {
      const [master, follower] =
        stage.current?.querySelectorAll<HTMLVideoElement>("video:not([data-next])") ?? [];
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

  // The hidden ones, loading new addresses, take no part in playback.
  const videos = () => [
    ...(stage.current?.querySelectorAll<HTMLVideoElement>("video:not([data-next])") ?? []),
  ];
  // The shown videos and, while new addresses load, their replacements. Keyed by address, so a
  // replacement stays the same element when it takes over.
  const loading = shown.flatMap((t) => next?.tracks.find((n) => n.role === t.role) ?? []);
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
  const tick = (seconds: number) => {
    setNow(seconds);
    if (playing) progress.watched(seconds);
    const at = playing ? cue.reached(seconds) : null;
    if (at !== null) {
      leaveFullScreen();
      hold(false);
      pauseAll();
      setPlaying(false);
      // A late update is already past the cue: go back, so nothing of the lesson is skipped.
      videos().forEach((v) => (v.currentTime = at));
      setNow(at);
      progress.jumped(at);
    }
  };
  const goPast = () => {
    if (cue.next()) return;
    playAll();
    setPlaying(true);
  };
  const seek = (wanted: number) => {
    const { at: seconds, stopped } = cue.seek(wanted);
    // A required cue on the way, or at this very moment.
    if (stopped) {
      leaveFullScreen();
      hold(false);
      pauseAll();
      setPlaying(false);
    }
    videos().forEach((v) => (v.currentTime = seconds));
    setNow(seconds);
    progress.jumped(seconds);
  };
  // Back to where this person stopped, unless they have already begun. It goes through `seek`, so a
  // required cue before that point is still asked.
  useEffect(() => {
    goBack.current = (at) => {
      if (!playing && now === 0) seek(at);
    };
  });
  const ended = renewal.ended || progress.ended;
  useEffect(() => {
    if (ended) keepPlace(person, id, now);
  }, [ended, person, id, now]);
  // Back to the place kept when an earlier session ended, through `seek` like any other move.
  useEffect(() => {
    const kept = keptPlace(person, id);
    if (kept === null) return;
    const timer = window.setTimeout(() => {
      forgetPlace(person, id);
      goBack.current(kept);
    }, 0);
    return () => window.clearTimeout(timer);
  }, [id, person]);
  const choose = (next: Mode) => {
    setPicked(next);
    rememberMode(course, next);
  };
  const loaded = (role: string) => {
    ready.current.add(role);
    if (!shown.every((t) => ready.current.has(t.role))) return;
    resume.current = { time: videos()[0]?.currentTime ?? now, playing };
    hold(false);
    take();
  };
  useLayoutEffect(() => {
    const at = resume.current;
    if (at === null) return;
    resume.current = null;
    videos().forEach((v) => {
      v.currentTime = at.time;
      v.playbackRate = speed;
    });
    // The new elements have their own tracks, which start switched off.
    showCaptions(videos()[0], captions);
    if (at.playing) playAll();
    // Only when the addresses change.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data]);
  // Changing the quality replaces videos: stop, then carry on once the new ones are in the page.
  const switching = useRef(false);
  const changeData = (on: boolean) => {
    switching.current = playing;
    hold(false);
    pauseAll();
    setLowData(on);
  };
  useLayoutEffect(() => {
    if (!switching.current) return;
    switching.current = false;
    videos().forEach((v) => (v.playbackRate = speed));
    playAll();
    // Only when the mode changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [low]);
  const lost = (role: string) => {
    // An expired address fails to load. Keep the video and its place; the page says what to do.
    if (renewal.isExpired()) return;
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
      {(renewal.lost || ended) && <p role="alert">{strings.playerExpired}</p>}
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
      {low && !small && (
        // Only a lesson with a camera has something to turn off.
        <p role="status">
          {screenTrack && track("camera") ? strings.playerNoLowCopy : strings.playerNoLowQuality}
        </p>
      )}
      {dual && (
        <div role="group" aria-label={strings.playerLayout} className="player-modes">
          {MODES.map((m) => (
            <button key={m} type="button" aria-pressed={mode === m} onClick={() => choose(m)}>
              {strings.playerModes[m]}
            </button>
          ))}
        </div>
      )}
      <div className="player-layout">
        <div className="player-main">
          <div className="player-screen" data-cue={cue.open ? "open" : undefined}>
            <div ref={stage} className="player-stage" data-mode={mode}>
              {/* One list: React reuses an element by its key only within one list. */}
              {[...shown, ...loading].map((t, i) =>
                i < shown.length ? (
                  <video
                    key={t.url}
                    data-role={t.role}
                    // Before src, so that the first request is already made this way.
                    crossOrigin={i === 0 && needsCors(tracks) ? "anonymous" : undefined}
                    src={t.url}
                    aria-label={strings.playerTracks[t.role]}
                    poster={i === 0 ? (data.poster ?? undefined) : undefined}
                    muted={i > 0}
                    playsInline
                    preload="metadata"
                    onError={() => lost(t.role)}
                    onLoadedMetadata={(e) => {
                      e.currentTarget.currentTime = now;
                      showCaptions(e.currentTarget, i === 0 ? captions : "");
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
                            !switching.current &&
                            setPlaying(false)
                        : undefined
                    }
                    onTimeUpdate={i === 0 ? (e) => tick(e.currentTarget.currentTime) : undefined}
                    onEnded={i === 0 ? pauseAll : undefined}
                  >
                    {i === 0 &&
                      tracks.map((c) => (
                        <track
                          key={c.lang}
                          kind="captions"
                          src={c.url}
                          srcLang={c.lang}
                          label={languageName(c.lang)}
                        />
                      ))}
                  </video>
                ) : (
                  <video
                    key={t.url}
                    data-next
                    data-role={t.role}
                    // As the shown one asks, since this element takes its place.
                    crossOrigin={
                      t.role === shown[0]?.role && needsCors(tracks) ? "anonymous" : undefined
                    }
                    src={t.url}
                    muted
                    playsInline
                    preload="auto"
                    onLoadedMetadata={(e) => (e.currentTarget.currentTime = now)}
                    onCanPlay={() => loaded(t.role)}
                    onError={drop}
                  />
                ),
              )}
            </div>
            <Divider stage={stage} mode={mode} />
            {cue.open && (
              <CuePane key={cue.key} id={id} cue={cue.open} required={cue.required} done={goPast} />
            )}
          </div>
          {buffering && <p role="status">{strings.playerBuffering}</p>}
          {shown.length > 0 && (
            <div className="player-controls">
              <button
                type="button"
                disabled={cue.blocked}
                onClick={() => {
                  cue.clear();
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
              <span>
                {fill(strings.playerTime, { now: clock(now), all: clock(data.duration_s) })}
              </span>
              <datalist id="player-chapter-marks">
                {(data.chapters ?? []).map((c) => (
                  <option key={c.start} value={c.start} />
                ))}
              </datalist>
              <FullScreen
                // Only the panes this layout shows.
                roles={shown
                  .map((t) => t.role)
                  .filter((r) => !(mode === "slides" && r === "camera"))
                  .filter((r) => !(mode === "camera" && r === "screen"))}
                video={(role) => videos().find((v) => v.dataset.role === role)}
              />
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
              {tracks.length > 0 && (
                <label>
                  {strings.playerCaptions}{" "}
                  <select
                    value={captions}
                    onChange={(e) => {
                      setCaptions(e.target.value);
                      showCaptions(stage.current?.querySelector("video"), e.target.value);
                    }}
                  >
                    <option value="">{strings.playerCaptionsOff}</option>
                    {tracks.map((c) => (
                      <option key={c.lang} value={c.lang}>
                        {languageName(c.lang)}
                      </option>
                    ))}
                  </select>
                </label>
              )}
            </div>
          )}
          {shown.length > 0 && <SlideStrip slides={data.slides ?? []} now={now} seek={seek} />}
        </div>
        {shown.length > 0 && (
          <aside className="player-side" aria-label={strings.playerSide}>
            <ChapterList chapters={data.chapters ?? []} now={now} seek={seek} />
            <Transcript id={id} now={now} seek={seek} />
          </aside>
        )}
      </div>
    </>
  );
}
