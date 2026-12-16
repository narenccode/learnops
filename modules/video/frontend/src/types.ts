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

export interface LessonDetail extends Lesson {
  steps: Step[];
}

export interface NewLesson {
  id: string;
  lesson: string;
  folder?: string; // not known when the lesson is found again after a lost answer
}
