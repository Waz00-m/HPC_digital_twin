/** World-space entry offset; pure so geometry motion can be checked without a GPU. */
export function entranceOffset(elapsed, delay = 0, duration = 0.7, distance = 12) {
  const progress = Math.max(0, Math.min(1, (elapsed - delay) / duration));
  return distance * Math.pow(1 - progress, 3);
}
