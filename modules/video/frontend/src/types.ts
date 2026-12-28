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
