// Guards the decision buttons against answering two decisions by accident. When the shown
// turn, controller or decision changes, the buttons are held for a moment, so that a second
// click or tap meant for the previous one, arriving after the new state, does nothing. This is input handling only:
// it is not a game timer and decides nothing about turns.

export const END_TURN_HOLD_MS = 1000;

export function createTurnGuard({ onRelease, setTimer = (fn, ms) => setTimeout(fn, ms), clearTimer = (id) => clearTimeout(id) }) {
  let shown = null;
  let timer = null;

  function stop() {
    if (timer !== null) {
      clearTimer(timer);
      timer = null;
    }
  }

  return {
    /** Note which decision is shown; true while the buttons must stay held. */
    observe(key) {
      if (key !== shown) {
        const changed = shown !== null; // the first state after loading is not a change
        shown = key;
        if (changed) {
          stop();
          timer = setTimer(() => {
            timer = null;
            onRelease();
          }, END_TURN_HOLD_MS);
        }
      }
      return timer !== null;
    },
    destroy: stop,
  };
}

/** False for the second and later clicks of a double click and for an auto-repeating key. */
export function isDeliberate(event) {
  return !(event.detail > 1) && event.repeat !== true;
}
