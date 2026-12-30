import assert from "node:assert/strict";
import { test } from "node:test";

import { applyPoll, createStaleGuard } from "../web/js/poll-state.js";
import { createStore } from "../web/js/store.js";

test("getState returns the initial state", () => {
  const store = createStore({ count: 0, error: null });
  assert.deepEqual(store.getState(), { count: 0, error: null });
});

test("setState merges a patch and notifies subscribers with the new state", () => {
  const store = createStore({ count: 0, error: null });
  const seen = [];
  store.subscribe((state) => seen.push(state));
  store.setState({ count: 1 });
  assert.deepEqual(store.getState(), { count: 1, error: null });
  assert.deepEqual(seen, [{ count: 1, error: null }]);
});

test("setState accepts a function of the current state", () => {
  const store = createStore({ count: 1 });
  store.setState((state) => ({ count: state.count + 1 }));
  assert.equal(store.getState().count, 2);
});

test("unsubscribe stops notifications", () => {
  const store = createStore({ count: 0 });
  let calls = 0;
  const unsubscribe = store.subscribe(() => calls++);
  store.setState({ count: 1 });
  unsubscribe();
  store.setState({ count: 2 });
  assert.equal(calls, 1);
});

test("the initial state object is not mutated", () => {
  const initial = { count: 0 };
  createStore(initial).setState({ count: 5 });
  assert.equal(initial.count, 0);
});

// --- folding server responses into state (poll-state.js) ---

const poll = (id, votes) => ({
  id,
  question: `Poll ${id}`,
  total_votes: votes,
  options: [{ id: id * 10, label: "A", votes }],
});

test("applyPoll replaces a known poll in the list and makes it active", () => {
  const state = { polls: [poll(2, 0), poll(1, 0)], activePoll: null };
  const patch = applyPoll(state, poll(1, 5));
  assert.deepEqual(patch.polls.map((p) => p.total_votes), [0, 5]);
  assert.equal(patch.activePoll.total_votes, 5);
});

test("applyPoll puts a new poll first", () => {
  const patch = applyPoll({ polls: [poll(1, 0)], activePoll: null }, poll(2, 0));
  assert.deepEqual(patch.polls.map((p) => p.id), [2, 1]);
});

test("applyPoll never touches the error, so a background refresh keeps a visible error", () => {
  const store = createStore({ polls: [poll(1, 0)], activePoll: poll(1, 0), error: "You have already voted in this poll" });
  store.setState((state) => applyPoll(state, poll(1, 3)));
  assert.equal(store.getState().error, "You have already voted in this poll");
  assert.equal(store.getState().activePoll.total_votes, 3);
});

test("a refresh that started before a newer response is stale", () => {
  const guard = createStaleGuard();
  const refreshStartedAt = guard.snapshot();
  guard.bump(); // a vote response was applied while the refresh was in flight
  assert.equal(guard.isStale(refreshStartedAt), true);
});

test("a refresh that started after the latest response is current", () => {
  const guard = createStaleGuard();
  guard.bump();
  assert.equal(guard.isStale(guard.snapshot()), false);
});
