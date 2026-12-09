let accessToken = null;
let installed = false;

const PUBLIC_API_PATHS = new Set([
  "/api/auth/login",
  "/api/auth/password-reset/complete",
  "/api/health",
]);

export function setAccessToken(token) {
  accessToken = typeof token === "string" && token ? token : null;
}

export function clearAccessToken() {
  accessToken = null;
}

export function installAuthorizedFetch() {
  if (installed || typeof window === "undefined") return;
  installed = true;
  const nativeFetch = window.fetch.bind(window);

  window.fetch = async (input, init = {}) => {
    const sourceUrl = typeof input === "string" || input instanceof URL ? String(input) : input.url;
    const requestUrl = new URL(sourceUrl, window.location.href);
    const isApiCall = requestUrl.origin === window.location.origin && requestUrl.pathname.startsWith("/api/");

    if (!isApiCall || PUBLIC_API_PATHS.has(requestUrl.pathname)) return nativeFetch(input, init);

    if (!accessToken) {
      return new Response(JSON.stringify({ detail: "Sign in to access FastFleet." }), {
        status: 401,
        headers: { "Content-Type": "application/json" },
      });
    }

    const headers = new Headers(input instanceof Request ? input.headers : undefined);
    new Headers(init.headers || {}).forEach((value, key) => headers.set(key, value));
    headers.set("Authorization", "Bearer " + accessToken);

    const response = await nativeFetch(input, { ...init, headers });
    if (response.status === 401) {
      accessToken = null;
      window.dispatchEvent(new Event("fastfleet:session-expired"));
    }
    return response;
  };
}
