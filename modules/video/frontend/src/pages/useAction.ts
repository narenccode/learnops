import { useState } from "react";

import { ApiError } from "../api";
import { strings } from "../strings";

/** Runs one request at a time and keeps its result as words for a status area. */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  const [failed, setFailed] = useState(false);

  async function run(work: () => Promise<string>): Promise<boolean> {
    setBusy(true);
    setNote("");
    setFailed(false);
    try {
      setNote(await work());
      return true;
    } catch (error) {
      setFailed(true);
      setNote(error instanceof ApiError ? error.message : strings.somethingWentWrong);
      return false;
    } finally {
      setBusy(false);
    }
  }

  return { busy, note, failed, run };
}
