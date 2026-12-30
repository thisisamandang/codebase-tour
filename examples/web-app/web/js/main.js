// Wires the page together: DOM events call the API, results go into the store, and the
// store's subscriber hands the new state to view.js, which renders the markup (built by
// render.js) the first time and afterwards patches the existing nodes in place.

import * as api from "./api.js";
import { applyPoll, createStaleGuard } from "./poll-state.js";
import { createStore } from "./store.js";
import { drawPollList, drawResults } from "./view.js";

const REFRESH_INTERVAL_MS = 5000;

const store = createStore({ polls: [], activePoll: null, error: null });
const refreshGuard = createStaleGuard();

const elements = {
  error: document.querySelector("#error"),
  pollList: document.querySelector("#poll-list"),
  pollDetail: document.querySelector("#poll-detail"),
  createForm: document.querySelector("#create-form"),
};

function draw(state) {
  elements.error.hidden = !state.error;
  elements.error.textContent = state.error ?? "";
  drawPollList(elements.pollList, state.polls, state.activePoll?.id);
  drawResults(elements.pollDetail, state.activePoll);
}

// Run an API call; show any failure in the error banner instead of throwing.
async function attempt(action) {
  try {
    await action();
  } catch (err) {
    store.setState({ error: err.message });
  }
}

// A user action succeeded: show the returned poll and clear any earlier error.
function showPoll(poll) {
  refreshGuard.bump(); // any background refresh still in flight is now out of date
  store.setState((state) => ({ ...applyPoll(state, poll), error: null }));
}

// The user clicked an option button: send the vote, then show the returned totals.
async function handleVoteClick(event) {
  const button = event.target.closest("button[data-option-id]");
  if (!button) return;
  const pollId = Number(button.dataset.pollId);
  const optionId = Number(button.dataset.optionId);
  await attempt(async () => showPoll(await api.castVote(pollId, optionId)));
}

async function handlePollSelect(event) {
  const button = event.target.closest("button[data-poll-id]");
  if (!button) return;
  await attempt(async () => showPoll(await api.getPoll(Number(button.dataset.pollId))));
}

async function handleCreateSubmit(event) {
  event.preventDefault();
  const form = new FormData(elements.createForm);
  const options = String(form.get("options"))
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
  await attempt(async () => {
    showPoll(await api.createPoll(String(form.get("question")), options));
    elements.createForm.reset();
  });
}

// Keep the open poll's bars fresh when other people vote. This updates the results only:
// it leaves `error` alone, and drops its answer if a newer one arrived while it was loading.
async function refreshActivePoll() {
  const { activePoll } = store.getState();
  if (!activePoll || document.hidden) return;
  const startedAt = refreshGuard.snapshot();
  try {
    const poll = await api.getPoll(activePoll.id);
    if (refreshGuard.isStale(startedAt)) return;
    store.setState((state) => applyPoll(state, poll));
  } catch {
    // A failed background refresh is not worth interrupting the user for.
  }
}

store.subscribe(draw);
draw(store.getState());

elements.pollDetail.addEventListener("click", handleVoteClick);
elements.pollList.addEventListener("click", handlePollSelect);
elements.createForm.addEventListener("submit", handleCreateSubmit);
setInterval(refreshActivePoll, REFRESH_INTERVAL_MS);

attempt(async () => store.setState({ polls: await api.listPolls() }));
