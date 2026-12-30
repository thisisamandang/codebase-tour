// Pure helpers for how a poll coming back from the server is folded into the app state.

// A state patch that makes `poll` the open poll and refreshes (or adds) its row in the
// list. It deliberately says nothing about `error`: user actions clear the banner
// themselves, while a background refresh must leave a visible error alone.
export function applyPoll(state, poll) {
  const known = state.polls.some((p) => p.id === poll.id);
  return {
    activePoll: poll,
    polls: known ? state.polls.map((p) => (p.id === poll.id ? poll : p)) : [poll, ...state.polls],
  };
}

// Detects background responses that were overtaken by a newer one. Take a snapshot before
// sending a request; call bump() whenever a user-driven response is applied; a response
// whose snapshot no longer matches is older than what is on screen and must be dropped.
export function createStaleGuard() {
  let version = 0;
  return {
    snapshot: () => version,
    bump: () => {
      version += 1;
    },
    isStale: (snapshot) => snapshot !== version,
  };
}
