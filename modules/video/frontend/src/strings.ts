// Every user-facing string of the pages lives here (PRD UI-07; root CLAUDE.md section 6). Each says what
// happened and what to do next (UI-05).
export const strings = {
  appName: "LearnOps Video",
  skipToContent: "Skip to the content",
  navLessons: "Lessons",
  navUpload: "Upload a video",
  sessionEnded: "Your session has ended. Open Video again from your Moodle course.",
  somethingWentWrong:
    "Something went wrong. Reload the page, and tell your administrator if it happens again.",
  loading: "Loading…",
  back: "Back to the lessons",

  lessonsTitle: "Lessons",
  lessonsEmpty: "This course has no lessons yet. Upload a video to make the first one.",
  lessonsAutoRefresh: "This list updates by itself while a lesson is being processed.",
  bbbPollLast: "Last check for new BigBlueButton recordings: ",
  bbbPollNever:
    "BigBlueButton has not been checked yet. New recordings appear after the first check.",
  columnLesson: "Lesson",
  columnState: "State",
  columnStep: "Step",
  columnActions: "Actions",
  open: "Open",
  retry: "Retry",
  retrying: "Retrying…",
  retryQueued: "The lesson is queued again. This page updates when it moves on.",
  states: {
    uploading: "Uploading",
    queued: "Waiting to start",
    processing: "Processing",
    ready: "Ready",
    failed: "Failed",
  },
  steps: {
    validate: "Checking the camera and screen videos",
    transcode: "Making the video",
    slides: "Finding slides",
    captions: "Writing captions",
    chapters: "Drafting chapters",
    summary: "Drafting a summary",
    manifest: "Writing the lesson file",
  },
  failedAt: "Failed at: {step}",

  detailSteps: "Steps",
  columnAttempts: "Tries",
  columnProblem: "Problem",
  noSteps: "Processing has not started yet.",
  failedExplain: "This lesson failed. Read the problem, then retry the step.",

  uploadTitle: "Upload a video",
  uploadIntro:
    "Choose the module and lesson, then the video. Large files upload in parts, so you can reload this page and choose the same file again to carry on where it stopped.",
  fieldModuleNumber: "Module number (1 to 99)",
  fieldModuleTitle: "Module title",
  fieldLessonNumber: "Lesson number (1 to 99)",
  fieldLessonTitle: "Lesson title",
  fieldMain: "Lecture video (mp4, mov, mkv or webm, up to 4 GB)",
  fieldCamera: "Camera video (optional, mp4)",
  fieldScreen: "Screen video (optional, mp4)",
  chooseVideo: "Choose the lecture video first.",
  dropHint: "Drop a video here, or use the file chooser below.",
  dropNone: "No file was dropped. Drop one video, or use the file chooser.",
  dropOne: "Drop one video at a time on each box.",
  dropKind: "Only mp4, mov, mkv or webm videos can be uploaded. Choose another file.",
  dropKindMp4:
    "Camera and screen videos must be mp4 files. Export the video as mp4 and choose it again.",
  chosenFile: "Chosen: {name}",
  fixNumbers: "Module and lesson numbers must be whole numbers from 1 to 99.",
  fixTitles: "Give the module and the lesson a title.",
  startUpload: "Start the upload",
  uploading: "Uploading {name}: {percent}%",
  uploadDone: "Uploaded. The lesson is queued and will show as Ready when processing ends.",
  uploadSettingsBad:
    "The service did not say how large each upload part should be, so nothing was sent. Reload the page and try again; tell your administrator if it happens again.",
  uploadOffsetBad:
    "The server sent an upload position that does not make sense, so nothing more was sent. Try again in a moment; the upload carries on from where it stopped. Tell your administrator if it happens again.",
  uploadFailed:
    "The upload did not finish. Check your connection, then choose the same file again to resume.",
  uploadStopped: "The upload was stopped. Choose the same file again to resume it.",
  openLesson: "Open the lesson",
  roleMain: "Lecture",
  roleCamera: "Camera",
  roleScreen: "Screen",
  reviewDraft:
    "AI draft, not reviewed. Check the captions, chapters and summary, then approve the lesson.",
  reviewApproved:
    "Approved. Where you paste its snippet, learners get the video and captions, not the chapters or summary.",
  approve: "Approve",
  approving: "Approving…",
  approved: "Approved.",
  pendingTitle: "A newer version is waiting for approval",
  pendingExplain:
    "This lesson was processed again. Learners still see the approved version until you approve the new one.",
  approveNew: "Approve the new version",
  discardNew: "Discard the new version",
  discarded: "The new version was discarded.",
  reprocess: "Process again",
  reprocessing: "Queueing…",
  reprocessQueued:
    "The lesson is queued to be processed again. The new version waits for your approval.",
  reprocessConfirm:
    "Process this lesson again? The current version stays until you approve the new one.",
  chaptersTitle: "Chapters",
  chaptersNone: "There are no chapters yet. They appear after processing.",
  chaptersHelp:
    "You can change a chapter's title. The times come from the transcript and cannot be changed.",
  chapterTitle: "Title of the chapter that starts at {time}",
  saveTitles: "Save the titles",
  savingTitles: "Saving…",
  titlesSaved: "Saved. {count} title(s) changed.",
  titlesUnchanged: "No title was changed.",
  slidesTitle: "Slides",
  slideAt: "Slide at {time}",
  captionsTitle: "Captions preview",
  captionsNone: "There are no captions yet.",
  summaryTitle: "Summary (AI draft)",
  summaryNone: "No summary draft is available yet.",
  snippetTitle: "Embed in a Moodle Page",
  snippetCopy: "Copy the embed snippet",
  snippetCopied: "Copied. Paste it into the HTML of a Moodle Page.",
  snippetShow: "The snippet is below. Select it and copy it yourself.",
  snippetNeedsApproval:
    "Approve the lesson first: the embed snippet is only given for an approved lesson.",
  mediaNotSet: "Ask your administrator to set MEDIA_BASE_URL, so that media can be shown here.",
  checkpointsTitle: "Checkpoint questions (AI draft)",
  checkpointsNone:
    "No questions have been drafted for this lesson. Press the button to draft questions for each chapter.",
  checkpointsHelp:
    "Read every question and its answers. A question can be wrong if the captions were wrong. Nothing is used until you approve a chapter.",
  checkpointsQueued:
    "Drafting has started. It can take a few minutes: the questions appear here when it is done. Press Refresh to look again.",
  checkpointsRefresh: "Refresh the questions",
  checkpointsDraftAll: "Draft questions for all chapters",
  checkpointsDraftAgain: "Draft this chapter again",
  checkpointsApproveAll: "Approve all drafts",
  checkpointsApprove: "Approve this chapter",
  checkpointsSave: "Save changes",
  checkpointsUnsaved: "You have changes that are not saved. Save them, then approve.",
  checkpointsDropQuestion: "Drop this question",
  checkpointsStale:
    "These questions were made for an earlier version of the video. Draft this chapter again.",
  checkpointsDownload: "Download the questions (zip)",
  checkpointsDownloadWait: "Approve at least one chapter to download its questions.",
  checkpointsGradeNone:
    "After you add each file to your Moodle course, set the activity's grade type to None. Practice is never graded.",
  checkpointStates: {
    draft: "Draft, not approved",
    approved: "Approved",
    dropped: "Dropped",
    stale: "Made for an earlier version",
  },
  checkpointQuestion: "Question {n}",
  checkpointCorrect: "Correct answer {n}",
  checkpointWrong: "Wrong answer {a} of question {n}",
  checkpointExplanation: "Explanation {n}",
  checkpointChapter: "Chapter {number}: {title} ({from} to {to})",
  reviewTitle: "Review",
  noScript: "This page needs JavaScript. Turn it on in your browser, then reload the page.",
  notFound: "That page does not exist. Go back to the lessons.",
} as const;

export function fill(text: string, values: Record<string, string | number>): string {
  return text.replace(/\{(\w+)\}/g, (_, name: string) => String(values[name] ?? ""));
}
