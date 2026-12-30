import assert from "node:assert/strict";
import { test } from "node:test";

import { escapeHtml, percentOf, pluralizeVotes, renderPollList, renderResults, sameShape } from "../web/js/render.js";
import { drawResults, patchResults } from "../web/js/view.js";

const poll = {
  id: 3,
  question: "Tea or coffee?",
  total_votes: 4,
  options: [
    { id: 7, label: "Tea", votes: 1 },
    { id: 8, label: "Coffee", votes: 3 },
  ],
};

test("escapeHtml neutralises markup and quotes", () => {
  assert.equal(escapeHtml(`<img src=x onerror="a('b')">&`), "&lt;img src=x onerror=&quot;a(&#39;b&#39;)&quot;&gt;&amp;");
});

test("percentOf rounds and never returns NaN", () => {
  assert.equal(percentOf(1, 3), 33);
  assert.equal(percentOf(2, 3), 67);
  assert.equal(percentOf(0, 0), 0);
});

test("pluralizeVotes handles one and many", () => {
  assert.equal(pluralizeVotes(1), "1 vote");
  assert.equal(pluralizeVotes(0), "0 votes");
  assert.equal(pluralizeVotes(5), "5 votes");
});

test("renderResults draws one button and one bar per option", () => {
  const html = renderResults(poll);
  assert.match(html, /<h2>Tea or coffee\?<\/h2>/);
  assert.equal(html.match(/<button/g).length, 2);
  assert.match(html, /data-poll-id="3" data-option-id="7"/);
  assert.match(html, /style="width: 25%"/);
  assert.match(html, /style="width: 75%"/);
  assert.match(html, /3 \(75%\)/);
  assert.match(html, /4 votes in total/);
});

test("renderResults shows empty bars before anyone has voted", () => {
  const empty = { ...poll, total_votes: 0, options: poll.options.map((o) => ({ ...o, votes: 0 })) };
  const html = renderResults(empty);
  assert.equal(html.match(/width: 0%/g).length, 2);
  assert.doesNotMatch(html, /NaN/);
});

test("renderResults escapes user text", () => {
  const nasty = { ...poll, question: "<script>x</script>", options: [{ id: 1, label: "<b>hi</b>", votes: 0 }] };
  const html = renderResults(nasty);
  assert.doesNotMatch(html, /<script>/);
  assert.doesNotMatch(html, /<b>hi/);
  assert.match(html, /&lt;b&gt;hi&lt;\/b&gt;/);
});

test("renderResults without a poll shows a hint", () => {
  assert.match(renderResults(null), /Select a poll/);
});

test("renderPollList marks the active poll and shows vote counts", () => {
  const html = renderPollList([poll, { ...poll, id: 4, question: "Cats?", total_votes: 1 }], 4);
  assert.equal(html.match(/class="poll-link active"/g).length, 1);
  assert.match(html, /class="poll-link" data-poll-id="3"/);
  assert.match(html, /1 vote</);
  assert.match(html, /4 votes</);
});

test("renderPollList shows an empty state", () => {
  assert.match(renderPollList([], null), /No polls yet/);
});

// --- keeping the DOM in place on redraw (view.js) ---

const pollWith = (votes) => ({
  id: 3,
  question: "Tea or coffee?",
  total_votes: votes[0] + votes[1],
  options: [
    { id: 7, label: "Tea", votes: votes[0] },
    { id: 8, label: "Coffee", votes: votes[1] },
  ],
});

// A stand-in for the rendered DOM: the nodes patchResults is allowed to touch.
function fakeContainer(initial) {
  const nodes = {};
  for (const option of initial.options) {
    nodes[`[data-option-id="${option.id}"] .bar`] = { style: { width: "" } };
    nodes[`[data-option-id="${option.id}"] .option-count`] = { textContent: "" };
  }
  nodes[".total"] = { textContent: "" };
  return {
    nodes,
    innerHTMLWrites: [],
    set innerHTML(html) { this.innerHTMLWrites.push(html); },
    querySelector(selector) { return this.nodes[selector] ?? null; },
  };
}

test("sameShape is true only for the same poll with the same options", () => {
  assert.equal(sameShape(pollWith([1, 2]), pollWith([5, 2])), true);
  assert.equal(sameShape(pollWith([1, 2]), { ...pollWith([1, 2]), id: 4 }), false);
  assert.equal(sameShape(pollWith([1, 2]), { ...pollWith([1, 2]), question: "Renamed?" }), false);
  const fewer = { ...pollWith([1, 2]), options: pollWith([1, 2]).options.slice(0, 1) };
  assert.equal(sameShape(pollWith([1, 2]), fewer), false);
  assert.equal(sameShape(null, pollWith([1, 2])), false);
});

test("patchResults updates the existing nodes in place", () => {
  const container = fakeContainer(pollWith([0, 0]));
  const bar = container.nodes['[data-option-id="8"] .bar'];
  patchResults(container, pollWith([1, 3]));
  assert.equal(container.nodes['[data-option-id="8"] .bar'], bar); // same node, so CSS can transition
  assert.equal(bar.style.width, "75%");
  assert.equal(container.nodes['[data-option-id="7"] .bar'].style.width, "25%");
  assert.equal(container.nodes['[data-option-id="8"] .option-count'].textContent, "3 (75%)");
  assert.equal(container.nodes[".total"].textContent, "4 votes in total. Click an option to vote.");
  assert.deepEqual(container.innerHTMLWrites, []);
});

test("drawResults builds markup once, then only patches while the poll keeps its shape", () => {
  const container = fakeContainer(pollWith([0, 0]));
  drawResults(container, pollWith([0, 0]));
  assert.deepEqual(container.innerHTMLWrites, [renderResults(pollWith([0, 0]))]);

  drawResults(container, pollWith([2, 0]));
  drawResults(container, pollWith([2, 0])); // e.g. redraw because only the error changed
  assert.equal(container.innerHTMLWrites.length, 1);
  assert.equal(container.nodes['[data-option-id="7"] .bar'].style.width, "100%");

  drawResults(container, { ...pollWith([2, 0]), id: 9 }); // different poll: rebuild
  assert.equal(container.innerHTMLWrites.length, 2);
  drawResults(container, null);
  assert.equal(container.innerHTMLWrites.length, 3);
});
