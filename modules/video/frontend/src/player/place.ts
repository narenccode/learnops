// Where playback was when the session ended (design 10), kept in this browser until the lecture is
// opened again. Only a lesson id and a number of seconds.
const key = (lesson: string) => `learnops-video.place.${lesson}`;

export function keepPlace(lesson: string, seconds: number): void {
  try {
    if (seconds > 0) window.localStorage.setItem(key(lesson), String(seconds));
  } catch {
    // storage can be full or switched off; only the place is lost
  }
}

export function keptPlace(lesson: string): number | null {
  try {
    const seconds = Number(window.localStorage.getItem(key(lesson)));
    return seconds > 0 ? seconds : null;
  } catch {
    return null;
  }
}

export function forgetPlace(lesson: string): void {
  try {
    window.localStorage.removeItem(key(lesson));
  } catch {
    // nothing was kept then
  }
}
