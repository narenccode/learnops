# G-7 and C4.7: where the 90-minute test recording comes from

**Status: OPTIONS for the guide. Nothing is decided.** PRD C4.7 and G-7 need a 90-minute recording processed to captions, transcript,
chapters, slide index and manifest within 30 minutes of it becoming available. Numbers come from logs, not estimates (PRD E3).

## What we have

- The B8.5 set is five lectures, **2380 s (about 40 minutes)**. The guide's earlier answer (decision 0002, question 8) allows
  "a team recording with a consent line, or concatenated B8.5 audio", owned by Student 4, nothing downloaded.
- Speaking rate in the five reference transcripts: 4,685 words in 2,380 s, **about 118 words a minute**. Ninety minutes of
  speech is therefore about 10,600 words, an estimate to be replaced by the real count of the recording.
- Speech and the model are not the only steps: transcode, the slide index and the manifest are in the 30 minutes too.

## Options

| | A. A new team recording of 90 minutes | B. B8.5 lectures joined and repeated to 90 minutes | C. A generated video (tone or slides, no speech) | D. Measure the 40 minutes and scale |
|---|---|---|---|---|
| Meets "a 90-minute recording" | Yes | Yes, by length (2.3 passes over the set) | Only for transcode and slide steps | No: an estimate (E3) |
| Realistic for speech time | Yes | Yes for speech; the repeats make chapters and the summary unrealistic | No: silence is not speech | Partly |
| Consent | A new consent line in decision 0004's style for each speaker | Already covered | None needed (made-up) | Already covered |
| Effort | High: 90 minutes of speaking, plus review | Low: a join script, no new recording | Low | None |
| Tests the model on a lecture-sized transcript | Yes (about 10,600 words) | Yes, but repeated text | No | No |
| WER | Needs a reference transcript for the new recording | Reuses the checked references (repeated) | None | Reuses the checked references |

## Recommendation (the owner's; the guide decides)

**B for the Release 3 timing test, and A only if the guide wants a realistic long lecture.** B costs no new consent and measures
what G-7 asks (time from available to ready). State in the report that the recording is joined B8.5 lectures, so chapters
and summary quality are not judged on it. Use **C** only to check upload and transcode of a 90-minute file. **D** does not meet
PRD E3 and is not offered as evidence.

## Conditions whichever option is chosen

- A real recording goes to the speech service only after the peer has confirmed the gates of decision 0031, and to the model
  service only after the three gates of decision 0032 are VERIFIED. Today those of 0032 are NOT VERIFIED.
- The audio stays out of the repository; copies are deleted when the last B8.5 measurement is recorded (decision 0011).
- The report names the data set, the date, who measured and the start and end times taken from the job log (PRD E3).
- The 30 minutes start when the file is complete in the media store (upload) or when BigBlueButton reports the recording
  available (intake); say which one was measured.

## Questions for the guide

1. A, B or another way for the 90-minute test?
2. If B: is a joined recording accepted for C4.7 and G-7, with the limits above written in the release notes?
3. Must the same recording also be used for the caption WER (G-6)? Recommendation: no, G-6 uses the five checked lectures.
