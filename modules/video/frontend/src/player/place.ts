// Where playback was when the session ended (design 10), kept in this browser until the lecture is
// opened again. Only a number of seconds, kept for one person (issuer and subject) and one lesson, so
// two people on one browser never resume at each other's place. Without a person nothing is kept.
const key = (person: string, lesson: string) => `learnops-video.place.${person}.${lesson}`;

export function keepPlace(person: string, lesson: string, seconds: number): void {
  try {
    if (person && seconds > 0) window.localStorage.setItem(key(person, lesson), String(seconds));
  } catch {
    // storage can be full or switched off; only the place is lost
  }
}

export function keptPlace(person: string, lesson: string): number | null {
  try {
    if (!person) return null;
    const seconds = Number(window.localStorage.getItem(key(person, lesson)));
    return seconds > 0 ? seconds : null;
  } catch {
    return null;
  }
}

export function forgetPlace(person: string, lesson: string): void {
  try {
    window.localStorage.removeItem(key(person, lesson));
  } catch {
    // nothing was kept then
  }
}
