import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { forgetToken } from "../api";
import { parse } from "../router";
import { strings } from "../strings";
import type { PlayerData, PlayerTrack } from "../types";
import { PlayerLink, PlayerPage } from "./PlayerPage";

const ID = "0b9f6f0e-3b0a-4c1e-9d7e-2f4b6a1c8d55";
const BASE = "https://media.example.test/courses/intro/01-a/01-b";
const track = (role: PlayerTrack["role"]) => ({ role, url: `${BASE}/${role}.mp4`, height: null });

function data(roles: PlayerTrack["role"][], extra: Partial<PlayerData> = {}): PlayerData {
  return {
    title: "Intro",
    duration_s: 120,
    mode: roles.includes("camera") && roles.includes("screen") ? "dual" : "single",
    approved: true,
    poster: null,
    tracks: roles.map(track),
    ...extra,
  };
}

let answer: { body: unknown; status: number };
let course: string;

beforeEach(() => {
  forgetToken();
  localStorage.clear();
  course = "42";
  answer = { body: data(["main", "camera", "screen"]), status: 200 };
  vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue();
  vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => {});
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string) => {
      const json = (b: unknown, status: number) =>
        Promise.resolve(new Response(JSON.stringify(b), { status }));
      if (String(url).includes("lti/session"))
        return json(
          { csrf_token: "tok", launch: { role: "mentor", context: { id: course } } },
          200,
        );
      return json(answer.body, answer.status);
    }),
  );
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const videos = () => [...document.querySelectorAll("video")];
function element<T extends Element>(selector: string): T {
  const found = document.querySelector<T>(selector);
  if (found === null) throw new Error(`nothing matches ${selector}`);
  return found;
}
const video = (role: string) => element<HTMLVideoElement>(`video[data-role="${role}"]`);
const stage = () => element<HTMLDivElement>(".player-stage");
const button = (name: string) => screen.getByRole("button", { name });

async function open() {
  const shown = render(<PlayerPage id={ID} />);
  await screen.findByRole("button", { name: strings.playerPlay });
  return shown;
}

test("#/play/{id} is the player, and a bad id is not", () => {
  expect(parse(`#/play/${ID}`)).toEqual({ page: "play", id: ID });
  expect(parse("#/play/nope")).toEqual({ page: "missing" });
});

test("two tracks offer six layouts, start in dual, and only the screen has sound", async () => {
  await open();
  for (const name of Object.values(strings.playerModes)) expect(button(name)).toBeTruthy();
  expect(stage().getAttribute("data-mode")).toBe("dual");
  expect(videos().map((v) => v.getAttribute("data-role"))).toEqual(["screen", "camera"]);
  expect([video("screen").muted, video("camera").muted]).toEqual([false, true]);
});

test("one track plays main alone with no layout buttons", async () => {
  answer.body = data(["main", "camera"]);
  await open();
  expect(videos().map((v) => v.getAttribute("src"))).toEqual([`${BASE}/main.mp4`]);
  expect(screen.queryByRole("button", { name: strings.playerModes.dual })).toBeNull();
});

test("the chosen layout is kept for this course only", async () => {
  const first = await open();
  fireEvent.click(button(strings.playerModes.pip));
  expect(button(strings.playerModes.pip).getAttribute("aria-pressed")).toBe("true");
  first.unmount();
  const second = await open();
  await waitFor(() => expect(stage().getAttribute("data-mode")).toBe("pip"));
  second.unmount();
  forgetToken();
  course = "43";
  await open();
  expect(stage().getAttribute("data-mode")).toBe("dual");
});

test("play, pause and seek reach both videos", async () => {
  await open();
  const play = vi.mocked(HTMLMediaElement.prototype.play);
  fireEvent.click(button(strings.playerPlay));
  expect(play.mock.contexts).toEqual([video("screen"), video("camera")]);
  fireEvent.play(video("screen"));
  fireEvent.click(button(strings.playerPause));
  expect(vi.mocked(HTMLMediaElement.prototype.pause).mock.contexts).toEqual(videos());
  fireEvent.change(screen.getByRole("slider", { name: strings.playerSeek }), {
    target: { value: "30" },
  });
  expect(videos().map((v) => v.currentTime)).toEqual([30, 30]);
});

test("a failed camera leaves the slides playing and says so", async () => {
  await open();
  fireEvent.error(video("camera"));
  expect(screen.getByRole("alert").textContent).toBe(strings.playerNoCamera);
  expect(stage().getAttribute("data-mode")).toBe("slides");
});

test("a failed screen track falls back to the main video", async () => {
  await open();
  fireEvent.error(video("screen"));
  expect(screen.getByRole("alert").textContent).toBe(strings.playerNoSlides);
  expect(videos().map((v) => v.getAttribute("data-role"))).toEqual(["main"]);
});

test("an unapproved lesson is labelled a draft", async () => {
  answer.body = data(["main"], { approved: false });
  await open();
  expect(screen.getByText(strings.playerDraft)).toBeTruthy();
});

test("the server's message is shown when the lesson cannot be played", async () => {
  answer = { body: { error: "unplayable", message: "Tell your mentor." }, status: 409 };
  render(<PlayerPage id={ID} />);
  expect((await screen.findByRole("alert")).textContent).toBe("Tell your mentor.");
});

test("the lesson page links to the player only when the route answers", async () => {
  const shown = render(<PlayerLink id={ID} />);
  const link = await screen.findByRole("link", { name: strings.playerOpen });
  expect(link.getAttribute("href")).toBe(`#/play/${ID}`);
  shown.unmount();
  answer = { body: { detail: "Not Found" }, status: 404 };
  render(<PlayerLink id={ID} />);
  await waitFor(() => expect(vi.mocked(fetch)).toHaveBeenCalledTimes(2));
  expect(screen.queryByRole("link")).toBeNull();
});
