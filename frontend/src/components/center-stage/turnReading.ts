// All measurements are relative to the scrolling page, never the window.
export function turnStart(top: number, maxScroll: number) {
  return Math.max(0, Math.min(top - 12, maxScroll));
}

export function jumpDirection(top: number, height: number, viewport: number) {
  if (top + height <= 0) return "up";
  if (top >= viewport) return "down";
  return null;
}
