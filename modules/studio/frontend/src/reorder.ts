/** `items` with the one at `from` moved by `by` places (-1 up, +1 down). The same array when the move would
 * leave the list, so a key pressed at the top or bottom does nothing. Never changes `items` itself. */
export function move<T>(items: readonly T[], from: number, by: number): readonly T[] {
  const to = from + by;
  if (!Number.isInteger(from) || from < 0 || from >= items.length) return items;
  if (to < 0 || to >= items.length || by === 0) return items;
  const next = [...items];
  const [taken] = next.splice(from, 1);
  next.splice(to, 0, taken as T);
  return next;
}
