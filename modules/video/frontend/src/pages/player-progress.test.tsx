import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { forgetToken } from "../api";
import { strings } from "../strings";
import { PlayerPage } from "./PlayerPage";

const ID = "0b9f6f0e-3b0a-4c1e-9d7e-2f4b6a1c8d55";
let stored: { status: number; position_s: number };
let sent: { segments: number[][]; position_s: number; mode: string | null }[];
// The order each save carried, apart from the rest so the other tests need not name it.
let orders: number[];
let storedOrder: number | undefined;
let writers: string[];
let answeredOrder: number | undefined;
let answeredPosition: number | undefined;
let answeredMode: string | undefined;
let roles: string[];
// A test can keep the first read back too.
let readHold: ((answer: () => void) => void) | null;
let readWaiting: (() => void)[];
let refuse: boolean;
let ended: boolean;
let who: { iss: string; sub: string };
let hold: ((answer: () => void) => void) | null;
let waiting: (() => void)[];

beforeEach(() => {
  forgetToken();
  localStorage.clear();
  stored = { status: 200, position_s: 0 };
  sent = [];
  refuse = false;
  ended = false;
  who = { iss: "https://moodle.example.test", sub: "7" };
  hold = null;
  waiting = [];
  orders = [];
  storedOrder = undefined;
  writers = [];
  answeredOrder = undefined;
  answeredPosition = undefined;
  answeredMode = undefined;
  roles = ["main"];
  readHold = null;
  readWaiting = [];
  vi.useFakeTimers({ shouldAdvanceTime: true });
  vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue();
  vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => {});
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string, init?: RequestInit) => {
      const path = String(url);
      const reply = (body: unknown, status = 200) =>
        Promise.resolve(new Response(JSON.stringify(body), { status }));
      if (path.includes("lti/session"))
        return reply({
          csrf_token: "tok",
          launch: { role: "mentor", context: { id: "42" }, ...who },
        });
      if (path.endsWith("/progress")) {
        if (init?.method !== "PUT") {
          const answer = () =>
            reply(
              { segments: [], position_s: stored.position_s, mode: null, order: storedOrder },
              stored.status,
            );
          return readHold
            ? new Promise((resolve) => readHold?.(() => resolve(answer())))
            : answer();
        }
        if (refuse) return reply({}, 503);
        if (ended) return reply({ error: "session_ended", message: "Session ended." }, 401);
        const { order, writer, ...rest } = JSON.parse(
          String(init.body),
        ) as (typeof sent)[number] & {
          order: number;
          writer: string;
        };
        orders.push(order);
        writers.push(writer);
        sent.push(rest);
        // A test can keep the answer back, to see what the page does in the meantime.
        if (hold) return new Promise((resolve) => hold?.(() => resolve(new Response("{}"))));
        return reply({ order: answeredOrder, position_s: answeredPosition, mode: answeredMode });
      }
      return reply({
        title: "Intro",
        duration_s: 600,
        mode: roles.length > 1 ? "dual" : "single",
        approved: true,
        poster: null,
        tracks: roles.map((role) => ({
          role,
          url: `https://media.example.test/${role}.mp4`,
          height: null,
        })),
      });
    }),
  );
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

function video(): HTMLVideoElement {
  const found = document.querySelector("video");
  if (found === null) throw new Error("no video");
  return found;
}
const wait = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));
function at(seconds: number) {
  video().currentTime = seconds;
  fireEvent.timeUpdate(video());
}
async function open() {
  render(<PlayerPage id={ID} />);
  await screen.findByRole("button", { name: strings.playerPlay });
  await wait(0);
}
function play() {
  fireEvent.click(screen.getByRole("button", { name: strings.playerPlay }));
  fireEvent.play(video());
}
const pause = () => fireEvent.click(screen.getByRole("button", { name: strings.playerPause }));

test("watched ranges are saved every 15 seconds and on pause", async () => {
  await open();
  play();
  at(0.5);
  at(1);
  at(2);
  await wait(15_000);
  expect(sent).toEqual([{ segments: [[0, 2]], position_s: 2, mode: null }]);
  at(2.5);
  pause();
  await wait(0);
  expect(sent[1]).toEqual({ segments: [[2, 2.5]], position_s: 2.5, mode: null });
  await wait(30_000);
  expect(sent).toHaveLength(2);
});

test("what was jumped over is not counted as watched", async () => {
  await open();
  play();
  at(1);
  at(2);
  fireEvent.change(screen.getByRole("slider", { name: strings.playerSeek }), {
    target: { value: "100" },
  });
  at(100.5);
  at(400); // a jump the page did not make itself
  at(401);
  pause();
  await wait(0);
  expect(sent[0]?.segments).toEqual([
    [0, 2],
    [100, 100.5],
    [400, 401],
  ]);
});

test("a save that fails is sent again with the next one", async () => {
  await open();
  play();
  at(1);
  at(2);
  refuse = true;
  await wait(15_000);
  refuse = false;
  at(3);
  await wait(15_000);
  expect(sent).toEqual([{ segments: [[0, 3]], position_s: 3, mode: null }]);
});

test("the lecture starts where this person stopped", async () => {
  stored.position_s = 250;
  await open();
  expect(video().currentTime).toBe(250);
  expect(screen.getByRole<HTMLInputElement>("slider").value).toBe("250");
});

test("when progress is switched off, nothing is sent", async () => {
  stored.status = 404;
  await open();
  play();
  at(1);
  at(2);
  await wait(15_000);
  pause();
  await wait(0);
  expect(sent).toEqual([]);
});

test("leaving the tab saves what is not yet saved, in a request that outlives the page", async () => {
  await open();
  play();
  at(1);
  at(2);
  fireEvent(window, new Event("pagehide"));
  await wait(0);
  expect(sent).toEqual([{ segments: [[0, 2]], position_s: 2, mode: null }]);
  const put = vi.mocked(fetch).mock.calls.find(([, init]) => init?.method === "PUT");
  expect(put?.[1]?.keepalive).toBe(true);
});

test("when the session ends the page says what to do and keeps the place", async () => {
  await open();
  play();
  at(41);
  at(42);
  ended = true;
  await wait(15_000);
  expect(screen.getByRole("alert").textContent).toBe(strings.playerExpired);
  cleanup();
  ended = false;
  stored.status = 404; // the place is kept in the browser, with or without stored progress
  await open();
  await wait(10);
  expect(video().currentTime).toBe(42);
});

test("the first moments are counted: the first update records from where playback began", async () => {
  await open();
  play();
  at(0.5);
  pause();
  await wait(0);
  expect(sent[0]?.segments).toEqual([[0, 0.5]]);
});

test("a seek followed by a pause saves the new position, with no new ranges", async () => {
  await open();
  play();
  at(1);
  at(2);
  pause();
  await wait(0);
  expect(sent).toHaveLength(1);
  play();
  fireEvent.change(screen.getByRole("slider", { name: strings.playerSeek }), {
    target: { value: "300" },
  });
  pause();
  await wait(0);
  expect(sent[1]).toEqual({ segments: [], position_s: 300, mode: null });
});

test("one save is on its way at a time, so an older one cannot arrive after a newer one", async () => {
  hold = (answer) => waiting.push(answer);
  await open();
  play();
  at(1);
  at(2);
  await wait(15_000);
  expect(sent).toHaveLength(1);
  at(3);
  at(4);
  pause();
  fireEvent.change(screen.getByRole("slider", { name: strings.playerSeek }), {
    target: { value: "300" },
  });
  await wait(15_000);
  expect(sent).toHaveLength(1); // the first one has not been answered
  waiting.shift()?.();
  await wait(0);
  expect(sent).toHaveLength(2);
  expect(sent[1]).toEqual({ segments: [[2, 4]], position_s: 300, mode: null });
});

test("the kept place belongs to the person, not to the browser", async () => {
  await open();
  play();
  at(41);
  at(42);
  ended = true;
  await wait(15_000);
  cleanup();
  ended = false;
  stored.status = 404;
  forgetToken();
  who = { iss: "https://moodle.example.test", sub: "8" }; // someone else, same browser
  await open();
  await wait(10);
  expect(video().currentTime).toBe(0);
  cleanup();
  forgetToken();
  who = { iss: "https://moodle.example.test", sub: "7" };
  await open();
  await wait(10);
  expect(video().currentTime).toBe(42);
});

test("leaving the tab after a seek made while paused still saves the position", async () => {
  await open();
  fireEvent.change(screen.getByRole("slider", { name: strings.playerSeek }), {
    target: { value: "100" },
  });
  fireEvent(window, new Event("pagehide"));
  await wait(0);
  expect(sent).toEqual([{ segments: [], position_s: 100, mode: null }]);
});

test("every save carries a higher order than the one before, also the one sent as the tab is left", async () => {
  hold = (answer) => waiting.push(answer);
  await open();
  play();
  at(1);
  at(2);
  await wait(15_000); // on its way, not answered
  at(3);
  fireEvent(window, new Event("pagehide")); // sent at once, while the first is still pending
  await wait(0);
  expect(sent).toHaveLength(2);
  const [first, second] = orders;
  expect(first).toBeGreaterThan(0);
  expect(second).toBeGreaterThan(first as number);
  // The server holds the position of the higher order, so the late first one cannot undo it.
  waiting.splice(0).forEach((answer) => answer());
  await wait(0);
  expect(sent).toHaveLength(2);
});

test("what is done before the first read is answered is kept and sent once it is", async () => {
  readHold = (answer) => readWaiting.push(answer);
  stored.position_s = 250; // an earlier visit; the person began from the start anyway
  await open();
  play();
  at(1);
  at(2);
  pause();
  await wait(0);
  expect(sent).toHaveLength(0);
  readWaiting.shift()?.();
  await wait(0);
  expect(sent).toEqual([{ segments: [[0, 2]], position_s: 2, mode: null }]);
  expect(video().currentTime).toBe(2); // no jump to the earlier place after starting
});

test("leaving before the first read is answered still sends what was watched", async () => {
  readHold = (answer) => readWaiting.push(answer);
  await open();
  play();
  at(1);
  at(2);
  fireEvent(window, new Event("pagehide"));
  await wait(0);
  expect(sent).toEqual([{ segments: [[0, 2]], position_s: 2, mode: null }]);
});

test("when progress turns out to be off, what was kept before the answer is dropped", async () => {
  readHold = (answer) => readWaiting.push(answer);
  stored.status = 404;
  await open();
  play();
  at(1);
  at(2);
  pause();
  await wait(0);
  readWaiting.shift()?.();
  await wait(15_000);
  expect(sent).toHaveLength(0);
});

test("a later save in another tab has a higher order, even in the same millisecond", async () => {
  vi.spyOn(Date, "now").mockReturnValue(1_700_000_000_000);
  const random = vi.spyOn(Math, "random");
  for (const value of [0.999, 0]) {
    random.mockReturnValue(value); // a later tab must not depend on luck
    forgetToken();
    await open();
    play();
    at(1);
    pause();
    await wait(0);
    cleanup(); // the next round is another tab of the same browser
  }
  expect(orders).toHaveLength(2);
  expect(orders[1]).toBeGreaterThan(orders[0] as number);
});

test("saves go on from the stored order, so a device with a slow clock is not ignored", async () => {
  storedOrder = 8_000_000_000_000_000;
  await open();
  play();
  at(1);
  pause();
  await wait(0);
  expect(orders[0]).toBeGreaterThan(8_000_000_000_000_000);
});

test("closing the tab while a save is unanswered sends what that save carried again", async () => {
  hold = (answer) => waiting.push(answer);
  await open();
  play();
  at(1);
  at(2);
  await wait(15_000);
  expect(sent).toHaveLength(1);
  fireEvent(window, new Event("pagehide"));
  await wait(0);
  expect(sent).toHaveLength(2);
  expect(sent[1]).toEqual({ segments: [[0, 2]], position_s: 2, mode: null });
  const puts = vi.mocked(fetch).mock.calls.filter(([, init]) => init?.method === "PUT");
  expect(puts[1]?.[1]?.keepalive).toBe(true);
});

test("two tabs that read the same count are still told apart by who wrote", async () => {
  vi.spyOn(Date, "now").mockReturnValue(1_700_000_000_000);
  for (let tab = 0; tab < 2; tab += 1) {
    localStorage.clear(); // both read the count before either has written it
    forgetToken();
    await open();
    play();
    at(1);
    pause();
    await wait(0);
    cleanup();
  }
  expect(orders[0]).toBe(orders[1]);
  expect(writers[0]).toMatch(/^[a-z0-9-]{1,36}$/);
  expect(writers[0]).not.toBe(writers[1]);
});

test("a save answered with a higher stored order is counted on from", async () => {
  answeredOrder = 8_000_000_000_000_000; // another device, with a faster clock, saved meanwhile
  await open();
  play();
  at(1);
  pause();
  await wait(0);
  play();
  at(2);
  pause();
  await wait(0);
  expect(orders[1]).toBeGreaterThan(8_000_000_000_000_000);
});

// The server answers with another position: this save lost to a tie or to a faster clock.
test("a paused page whose save lost sends its position again, once, with a higher order", async () => {
  answeredOrder = 8_000_000_000_000_000;
  answeredPosition = 500;
  await open();
  play();
  at(1);
  pause();
  await wait(0);
  await wait(30_000);
  expect(sent).toHaveLength(2); // once more, not for ever
  expect(sent[1]).toEqual({ segments: [], position_s: 1, mode: null });
  expect(orders[1]).toBeGreaterThan(8_000_000_000_000_000);
});

test("a layout changed while paused is saved as the tab is left", async () => {
  roles = ["main", "camera", "screen"];
  await open();
  fireEvent.click(screen.getByRole("button", { name: strings.playerModes.side }));
  fireEvent(window, new Event("pagehide"));
  await wait(0);
  expect(sent).toEqual([{ segments: [], position_s: 0, mode: "side" }]);
});

test("a paused page whose layout change lost sends it again, though the position matches", async () => {
  roles = ["main", "camera", "screen"];
  answeredPosition = 0;
  answeredMode = "pip"; // another tab's layout stayed
  await open();
  play();
  fireEvent.click(screen.getByRole("button", { name: strings.playerModes.side }));
  pause();
  await wait(0);
  await wait(30_000);
  expect(sent.map((s) => s.mode)).toEqual(["side", "side"]);
});
