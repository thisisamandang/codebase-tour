// A tiny state container: one state object, shallow-merged updates, change subscribers.

export function createStore(initialState) {
  let state = { ...initialState };
  const listeners = new Set();

  return {
    getState() {
      return state;
    },

    // `patch` is an object to merge, or a function (state) => object for updates that
    // depend on the current state.
    setState(patch) {
      const changes = typeof patch === "function" ? patch(state) : patch;
      state = { ...state, ...changes };
      for (const listener of [...listeners]) listener(state);
    },

    // Returns a function that removes the subscription.
    subscribe(listener) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
  };
}
