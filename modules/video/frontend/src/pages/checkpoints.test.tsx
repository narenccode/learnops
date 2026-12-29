import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { strings } from "../strings";
import type { Checkpoint, CheckpointQuestion } from "../types";
import { CheckpointCards, type CheckpointActions } from "./CheckpointCards";

afterEach(cleanup);

function card(extra: Partial<Checkpoint> = {}): Checkpoint {
  return {
    chapter: 1,
    title: "Variables",
    start: 0,
    end: 120,
    state: "draft",
    questions: [
      {
        question: "What does a variable hold?",
        correct_answer: "A value",
        distractors: ["A loop", "A file"],
        explanation: "A variable names a value.",
      },
      {
        question: "Which name is allowed?",
        correct_answer: "total",
        distractors: ["1st", "a b"],
        explanation: "",
      },
    ],
    ...extra,
  };
}

function actions(extra: Partial<CheckpointActions> = {}): CheckpointActions {
  return {
    draft: vi.fn().mockResolvedValue(undefined),
    save: vi.fn().mockResolvedValue(undefined),
    approve: vi.fn().mockResolvedValue(undefined),
    downloadHref: "../lessons/x/checkpoints/download",
    ...extra,
  };
}

function show(cards: Checkpoint[], given = actions()) {
  render(<CheckpointCards checkpoints={cards} actions={given} />);
  return given;
}

test("with no cards it says how to draft them and offers the draft button", () => {
  const given = show([]);
  expect(screen.getByText(strings.checkpointsNone)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: strings.checkpointsDraftAll }));
  expect(given.draft).toHaveBeenCalledWith(null);
});

test("a draft card shows the chapter, its state and every question as editable text", () => {
  show([card()]);
  expect(screen.getByRole("heading", { name: /Variables/ })).toBeTruthy();
  expect(screen.getByText(strings.checkpointStates.draft)).toBeTruthy();
  expect(screen.getAllByRole("textbox", { name: /Question/ }).length).toBe(2);
  expect((screen.getAllByLabelText(/Correct answer/)[0] as HTMLInputElement).value).toBe("A value");
});

test("model text is shown as text, never as markup", () => {
  const risky = card({
    questions: [
      {
        question: "<img src=x onerror=alert(1)>",
        correct_answer: "<b>yes</b>",
        distractors: ["no", "maybe"],
        explanation: "<script>alert(1)</script>",
      },
    ],
  });
  const { container } = render(<CheckpointCards checkpoints={[risky]} actions={actions()} />);
  expect(container.querySelector("img, script, b")).toBeNull();
  expect(
    (screen.getAllByRole("textbox", { name: /Question/ })[0] as HTMLTextAreaElement).value,
  ).toBe("<img src=x onerror=alert(1)>");
});

test("saving sends the edited questions of that chapter only", () => {
  const given = show([card(), card({ chapter: 2, title: "Loops" })]);
  const first = screen.getAllByRole("textbox", { name: /Question/ })[0] as HTMLTextAreaElement;
  fireEvent.change(first, { target: { value: "What does a variable store?" } });
  fireEvent.click(
    screen.getAllByRole("button", { name: strings.checkpointsSave }).at(0) as HTMLElement,
  );
  expect(given.save).toHaveBeenCalledTimes(1);
  const [chapter, questions] = (given.save as ReturnType<typeof vi.fn>).mock.calls[0] as [
    number,
    CheckpointQuestion[],
  ];
  expect(chapter).toBe(1);
  expect(questions[0]?.question).toBe("What does a variable store?");
  expect(questions[0]?.distractors).toEqual(["A loop", "A file"]);
});

test("a question can be dropped, and the rest is saved", () => {
  const given = show([card()]);
  fireEvent.click(
    screen.getAllByRole("button", { name: strings.checkpointsDropQuestion }).at(0) as HTMLElement,
  );
  fireEvent.click(screen.getByRole("button", { name: strings.checkpointsSave }));
  const [, questions] = (given.save as ReturnType<typeof vi.fn>).mock.calls[0] as [
    number,
    CheckpointQuestion[],
  ];
  expect(questions.length).toBe(1);
  expect(questions[0]?.question).toBe("Which name is allowed?");
});

test("a card cannot be approved while it has unsaved edits, and says so", () => {
  show([card()]);
  const approve = screen.getByRole("button", { name: strings.checkpointsApprove });
  expect((approve as HTMLButtonElement).disabled).toBe(false);
  fireEvent.change(screen.getAllByRole("textbox", { name: /Question/ }).at(0) as HTMLElement, {
    target: { value: "Changed?" },
  });
  expect((approve as HTMLButtonElement).disabled).toBe(true);
  expect(screen.getByText(strings.checkpointsUnsaved)).toBeTruthy();
});

test("approving one chapter and approving all drafts send what they say", () => {
  const given = show([card(), card({ chapter: 2, title: "Loops" })]);
  fireEvent.click(
    screen.getAllByRole("button", { name: strings.checkpointsApprove }).at(1) as HTMLElement,
  );
  expect(given.approve).toHaveBeenCalledWith(2);
  fireEvent.click(screen.getByRole("button", { name: strings.checkpointsApproveAll }));
  expect(given.approve).toHaveBeenCalledWith(null);
});

test("an approved card is read-only and can be drafted again", () => {
  const given = show([card({ state: "approved" })]);
  expect(screen.getByText(strings.checkpointStates.approved)).toBeTruthy();
  expect(screen.queryByRole("button", { name: strings.checkpointsSave })).toBeNull();
  expect(screen.queryByRole("button", { name: strings.checkpointsApprove })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: strings.checkpointsDraftAgain }));
  expect(given.draft).toHaveBeenCalledWith(1);
});

test("a stale card says it was made for an earlier version and offers no approval", () => {
  show([card({ state: "stale" })]);
  expect(screen.getByText(strings.checkpointsStale)).toBeTruthy();
  expect(screen.queryByRole("button", { name: strings.checkpointsApprove })).toBeNull();
});

test("a dropped card says so and can be drafted again", () => {
  show([card({ state: "dropped", questions: [] })]);
  expect(screen.getByText(strings.checkpointStates.dropped)).toBeTruthy();
  expect(screen.getByRole("button", { name: strings.checkpointsDraftAgain })).toBeTruthy();
});

test("the download is refused until a chapter is approved, and then tells the grade type", () => {
  const { rerender } = render(<CheckpointCards checkpoints={[card()]} actions={actions()} />);
  expect(screen.queryByRole("link", { name: strings.checkpointsDownload })).toBeNull();
  expect(screen.getByText(strings.checkpointsDownloadWait)).toBeTruthy();
  rerender(<CheckpointCards checkpoints={[card({ state: "approved" })]} actions={actions()} />);
  const link = screen.getByRole("link", { name: strings.checkpointsDownload });
  expect(link.getAttribute("href")).toBe("../lessons/x/checkpoints/download");
  expect(screen.getByText(strings.checkpointsGradeNone)).toBeTruthy();
});

test("an action that fails shows its message as an alert and keeps the edits", async () => {
  const given = actions({ save: vi.fn().mockRejectedValue(new Error("boom")) });
  show([card()], given);
  fireEvent.change(screen.getAllByRole("textbox", { name: /Question/ }).at(0) as HTMLElement, {
    target: { value: "Changed?" },
  });
  fireEvent.click(screen.getByRole("button", { name: strings.checkpointsSave }));
  const alert = await screen.findByRole("alert");
  expect(within(alert).getByText(strings.somethingWentWrong)).toBeTruthy();
  expect(
    (screen.getAllByRole("textbox", { name: /Question/ })[0] as HTMLTextAreaElement).value,
  ).toBe("Changed?");
});

test("each card is a labelled region and every field has a label", () => {
  show([card()]);
  expect(screen.getByRole("region", { name: /Variables/ })).toBeTruthy();
  for (const box of screen.getAllByRole("textbox")) {
    expect(box.getAttribute("aria-label") ?? box.id).toBeTruthy();
  }
});
