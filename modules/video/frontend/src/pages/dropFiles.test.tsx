import { cleanup, createEvent, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { UploadPage } from "./UploadPage";
import { pickDropped } from "./dropFiles";
import { strings } from "../strings";

afterEach(cleanup);

const video = (name: string) => new File(["x"], name, { type: "video/mp4" });

test("one video with an allowed ending is taken, whatever the capitals", () => {
  expect(pickDropped([video("Lecture.MP4")])).toEqual({
    file: expect.objectContaining({ name: "Lecture.MP4" }),
  });
  for (const name of ["a.mov", "a.mkv", "a.webm"])
    expect(pickDropped([video(name)]).file).toBeDefined();
});

test("nothing, several files, or another kind of file is refused with words", () => {
  expect(pickDropped([])).toEqual({ error: strings.dropNone });
  expect(pickDropped([video("a.mp4"), video("b.mp4")])).toEqual({ error: strings.dropOne });
  for (const name of ["notes.pdf", "movie.avi", "noending", "a.mp4.exe"])
    expect(pickDropped([video(name)])).toEqual({ error: strings.dropKind });
});

function zone(index: number): HTMLElement {
  const found = screen.getAllByTestId("drop-zone")[index];
  if (found === undefined) throw new Error("no such box");
  return found;
}

function drop(target: HTMLElement, files: File[]) {
  const event = createEvent.drop(target);
  Object.defineProperty(event, "dataTransfer", { value: { files } });
  fireEvent(target, event);
  return event;
}

test("a video dropped on the lecture box is shown by name and the browser does not open it", () => {
  render(<UploadPage />);
  const event = drop(zone(0), [video("week1.mp4")]);
  expect(event.defaultPrevented).toBe(true);
  expect(screen.getByText(/week1\.mp4/)).toBeTruthy();
});

test("each box takes its own file, and a refused drop says why without losing the last good file", () => {
  render(<UploadPage />);
  drop(zone(0), [video("lecture.mp4")]);
  drop(zone(1), [video("cam.webm")]);
  drop(zone(0), [video("slides.pdf")]);
  expect(screen.getByText(strings.dropKind)).toBeTruthy();
  expect(screen.getByText(/lecture\.mp4/)).toBeTruthy();
  expect(screen.getByText(/cam\.webm/)).toBeTruthy();
});

test("dragging over a box marks it, leaving or dropping clears the mark", () => {
  render(<UploadPage />);
  const box = zone(0);
  fireEvent.dragEnter(box);
  expect(box.className).toContain("dragging");
  fireEvent.dragLeave(box);
  expect(box.className).not.toContain("dragging");
  fireEvent.dragEnter(box);
  drop(box, [video("a.mp4")]);
  expect(box.className).not.toContain("dragging");
});

test("the file chooser still works as before, for keyboard users", () => {
  render(<UploadPage />);
  const [input] = screen.getAllByLabelText(/video/i, { selector: "input[type=file]" });
  if (input === undefined) throw new Error("no file chooser");
  fireEvent.change(input, { target: { files: [video("picked.mkv")] } });
  expect(screen.getByText(/picked\.mkv/)).toBeTruthy();
});
