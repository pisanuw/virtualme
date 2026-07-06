/** Build headers with Authorization bearer token from localStorage. */
export function authHeaders(extra = {}) {
  const token = localStorage.getItem("auth_token");
  const headers = { ...extra };
  if (token) headers["Authorization"] = `Bearer ${token}`;
  return headers;
}

/** Fetch wrapper that adds the auth token automatically. */
export function authFetch(url, opts = {}) {
  return fetch(url, {
    ...opts,
    headers: authHeaders(opts.headers || {}),
  });
}
