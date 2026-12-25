// Central base-path handling.
//
// This module lives at <base>/assets/js/basepath.js, so the application base is two
// levels up from its own URL. Nothing is injected by the server and nothing is
// hard-coded: the same files work at "/" and behind a reverse proxy that mounts the
// application at a prefix. Every URL the application requests goes through resolve().

export function baseUrlFrom(moduleUrl) {
  return new URL("../../", moduleUrl).href;
}

export const baseUrl = baseUrlFrom(import.meta.url);

export function resolve(path, base = baseUrl) {
  return new URL(String(path).replace(/^\/+/, ""), base).href;
}
