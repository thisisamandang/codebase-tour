// DOM updates. The pure renderers in render.js make the markup; these functions decide how
// to put it on the page without destroying what the user is interacting with.

import { optionCountText, percentOf, renderPollList, renderResults, sameShape, totalText } from "./render.js";

const lastResults = new WeakMap(); // container -> the poll its markup was built from
const lastListHtml = new WeakMap(); // container -> the list markup currently on the page

// Change the numbers in the existing result nodes. Because the bar elements survive, the
// CSS `transition: width` animates them, and the option button that has keyboard focus
// keeps it.
export function patchResults(container, poll) {
  for (const option of poll.options) {
    const row = `[data-option-id="${option.id}"]`;
    container.querySelector(`${row} .bar`).style.width = `${percentOf(option.votes, poll.total_votes)}%`;
    container.querySelector(`${row} .option-count`).textContent = optionCountText(option, poll.total_votes);
  }
  container.querySelector(".total").textContent = totalText(poll);
}

// Build the markup when a different poll (or nothing) is shown; otherwise patch in place.
export function drawResults(container, poll) {
  if (poll && sameShape(lastResults.get(container), poll)) {
    patchResults(container, poll);
  } else {
    container.innerHTML = renderResults(poll);
  }
  lastResults.set(container, poll);
}

// Rewrite the list only when its markup changed, and give focus back to the poll button
// that had it (the rewrite replaces every node).
export function drawPollList(container, polls, activePollId) {
  const html = renderPollList(polls, activePollId);
  if (lastListHtml.get(container) === html) return;
  const focused = container.contains(document.activeElement) ? document.activeElement : null;
  const focusedPollId = focused?.dataset.pollId;
  container.innerHTML = html;
  lastListHtml.set(container, html);
  if (focusedPollId) container.querySelector(`[data-poll-id="${focusedPollId}"]`)?.focus();
}
