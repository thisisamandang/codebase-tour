// Pure functions that turn data into HTML strings. No DOM access, so they can be unit
// tested in Node. Everything user-supplied goes through escapeHtml.

export function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

export function pluralizeVotes(count) {
  return `${count} ${count === 1 ? "vote" : "votes"}`;
}

// Whole-number percentage of the total; 0 when nobody has voted yet (avoids NaN).
export function percentOf(votes, total) {
  return total > 0 ? Math.round((votes / total) * 100) : 0;
}

export function optionCountText(option, total) {
  return `${option.votes} (${percentOf(option.votes, total)}%)`;
}

export function totalText(poll) {
  return `${pluralizeVotes(poll.total_votes)} in total. Click an option to vote.`;
}

// True when `next` can be shown by updating the numbers of what `previous` drew, i.e. it is
// the same poll with the same question and options. Only the vote counts may differ.
export function sameShape(previous, next) {
  return Boolean(
    previous &&
      next &&
      previous.id === next.id &&
      previous.question === next.question &&
      previous.options.length === next.options.length &&
      previous.options.every((option, i) => option.id === next.options[i].id && option.label === next.options[i].label),
  );
}

export function renderPollList(polls, activePollId) {
  if (polls.length === 0) {
    return '<li class="empty">No polls yet. Create the first one.</li>';
  }
  return polls
    .map((poll) => {
      const active = poll.id === activePollId ? " active" : "";
      return `<li><button type="button" class="poll-link${active}" data-poll-id="${poll.id}">
  <span>${escapeHtml(poll.question)}</span>
  <span class="meta">${pluralizeVotes(poll.total_votes)}</span>
</button></li>`;
    })
    .join("\n");
}

// Each option is a button: clicking it casts a vote, and its bar shows the share of votes.
export function renderResults(poll) {
  if (!poll) {
    return '<p class="hint">Select a poll to vote and see the results.</p>';
  }
  const rows = poll.options
    .map((option) => {
      const percent = percentOf(option.votes, poll.total_votes);
      return `<li><button type="button" class="option" data-poll-id="${poll.id}" data-option-id="${option.id}">
  <span class="bar" style="width: ${percent}%"></span>
  <span class="option-label">${escapeHtml(option.label)}</span>
  <span class="option-count">${optionCountText(option, poll.total_votes)}</span>
</button></li>`;
    })
    .join("\n");
  return `<h2>${escapeHtml(poll.question)}</h2>
<ul class="options">
${rows}
</ul>
<p class="total">${totalText(poll)}</p>`;
}
