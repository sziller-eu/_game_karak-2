// A small repeating task with the same guarantees as the poller: one run at a time,
// stop() cancels what is pending, a run that finishes after stop() schedules nothing.

export function createLoop({
  task,
  intervalMs,
  retryMs = intervalMs,
  timers = { setTimeout: (fn, ms) => globalThis.setTimeout(fn, ms), clearTimeout: (id) => globalThis.clearTimeout(id) },
}) {
  let generation = 0;
  let running = false;
  let timer = null;

  function clear() {
    if (timer !== null) {
      timers.clearTimeout(timer);
      timer = null;
    }
  }

  async function run(mine) {
    timer = null;
    let ok = true;
    try {
      ok = (await task()) !== false;
    } catch (_) {
      ok = false;
    }
    if (mine === generation && running) {
      timer = timers.setTimeout(() => run(mine), ok ? intervalMs : retryMs);
    }
  }

  return {
    start() {
      if (running) {
        return;
      }
      generation += 1;
      running = true;
      const mine = generation;
      clear();
      timer = timers.setTimeout(() => run(mine), 0);
    },
    stop() {
      running = false;
      generation += 1;
      clear();
    },
    get running() {
      return running;
    },
  };
}
