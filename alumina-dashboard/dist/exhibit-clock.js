// A hold stops the advance clock while the model continues its normal loop.
export function createStageClock(duration) {
  let animationTime = 0;
  let advanceTime = 0;
  let pressedAt = null;
  let held = false;

  return {
    reset() {
      animationTime = 0;
      advanceTime = 0;
      pressedAt = null;
      held = false;
    },
    press(now) { pressedAt = now; },
    release(now) {
      if (pressedAt !== null && now - pressedAt >= 350) held = true;
      pressedAt = null;
    },
    tick(seconds, now) {
      animationTime += seconds;
      if (pressedAt !== null && now - pressedAt >= 350) held = true;
      const paused = held || pressedAt !== null;
      if (!paused) advanceTime += seconds;
      return {
        animationTime,
        held,
        progress: Math.min(1, advanceTime / duration),
        advance: !paused && advanceTime >= duration,
      };
    },
  };
}
