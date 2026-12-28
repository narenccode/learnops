import { mediaUrl } from "../media";
import { fill, strings } from "../strings";
import type { LessonDetail } from "../types";
import { time } from "./Chapters";

export function Slides({ lesson }: { lesson: LessonDetail }) {
  if (lesson.slides.length === 0) return null;
  const first = mediaUrl(lesson, lesson.slides[0]?.thumb ?? "");
  return (
    <section aria-labelledby="slides-title">
      <h3 id="slides-title">{strings.slidesTitle}</h3>
      {first === null ? (
        <p>{strings.mediaNotSet}</p>
      ) : (
        <ul className="slides">
          {lesson.slides.map((slide) => (
            <li key={slide.thumb}>
              <img
                src={mediaUrl(lesson, slide.thumb) ?? ""}
                alt={fill(strings.slideAt, { time: time(slide.t) })}
                loading="lazy"
              />
              <small>{time(slide.t)}</small>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
