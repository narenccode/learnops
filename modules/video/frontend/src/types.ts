export type LessonState = "uploading" | "queued" | "processing" | "ready" | "failed";

export interface Lesson {
  id: string;
  lesson: string;
  title: string;
  state: LessonState;
  current_step: string | null;
  failed_step: string | null;
  error: string | null;
}

export interface Step {
  name: string;
  state: string;
  attempts: number;
  error: string | null;
}

export interface Chapter {
  start: number;
  end: number;
  title: string;
}

export interface Slide {
  t: number;
  thumb: string;
}

export interface LessonDetail extends Lesson {
  steps: Step[];
  review_state: "draft" | "approved";
  has_pending: boolean;
  chapters: Chapter[];
  slides: Slide[];
  captions_preview: string[];
  summary: string; // the AI draft as plain text; empty when there is none
  // From the media-address change (#429); absent until it is merged, which the page treats as "not set".
  folder?: string;
  media_base_url?: string;
}

export interface NewLesson {
  id: string;
  lesson: string;
  folder?: string; // not known when the lesson is found again after a lost answer
}

export type CheckpointState = "draft" | "approved" | "dropped" | "stale";

/** One question as the model drafted it and the mentor edits it (design 15.3). All plain text. */
export interface CheckpointQuestion {
  question: string;
  correct_answer: string;
  distractors: string[];
  explanation: string;
}

/** The card of one chapter (design 15.5): its questions and where they stand. */
export interface Checkpoint {
  chapter: number;
  title: string;
  start: number;
  end: number;
  state: CheckpointState;
  questions: CheckpointQuestion[];
}

/** What `GET /lessons/{id}/player` answers, as far as this page uses it. */
export interface PlayerTrack {
  role: "main" | "main-low" | "camera" | "screen";
  url: string;
  height: number | null;
}

export interface PlayerData {
  title: string;
  duration_s: number;
  mode: "dual" | "single";
  approved: boolean;
  poster: string | null;
  tracks: PlayerTrack[];
  urls_expire_at?: string | null;
  cues?: PlayerCue[];
  chapters?: PlayerChapter[];
  slides?: PlayerSlide[];
  captions?: PlayerCaption[];
}

export interface PlayerChapter {
  start: number;
  end: number;
  title: string;
}

export interface PlayerSlide {
  t: number;
  url: string;
  text: string | null;
}

export interface PlayerCaption {
  lang: string;
  url: string;
}

export interface TranscriptSegment {
  start: number;
  end: number;
  text: string;
}

export interface PlayerCue {
  t: number;
  type: string;
  ref: string;
  label: string;
  required: boolean;
  url?: string | null;
}

export interface QuizQuestion {
  question: string;
  correct_answer: string;
  distractors: string[];
  explanation: string;
}

export type CueActivity =
  { kind: "quiz"; questions: QuizQuestion[] } | { kind: "moodle"; url: string };
