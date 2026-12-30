// Fetch client for the Pollbox JSON API. Every function resolves with plain data or
// rejects with an ApiError whose message is safe to show to the user.

const API_BASE = "/api";

export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.name = "ApiError";
    this.status = status; // 0 means the server could not be reached
  }
}

async function request(method, path, body) {
  const options = {
    method,
    credentials: "same-origin", // sends the `voter` cookie that makes votes one-per-person
    headers: { Accept: "application/json" },
  };
  if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }

  let response;
  try {
    response = await fetch(API_BASE + path, options);
  } catch {
    throw new ApiError(0, "Could not reach the server. Check your connection and try again.");
  }

  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    throw new ApiError(response.status, payload?.error ?? `Request failed (${response.status})`);
  }
  return payload;
}

export async function listPolls() {
  return (await request("GET", "/polls")).polls;
}

export async function getPoll(pollId) {
  return (await request("GET", `/polls/${pollId}`)).poll;
}

export async function createPoll(question, options) {
  return (await request("POST", "/polls", { question, options })).poll;
}

// Resolves with the poll including the updated totals.
export async function castVote(pollId, optionId) {
  return (await request("POST", `/polls/${pollId}/votes`, { option_id: optionId })).poll;
}
