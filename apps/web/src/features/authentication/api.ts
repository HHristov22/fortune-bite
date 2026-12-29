import type { components } from "../../api/generated/types";
import { read, write } from "../../shared/api/endpoints";

export const account = read("/me", { anonymous: true });
export const logout = () => write("post", "/auth/logout", {});
export const logoutAll = () => write("post", "/auth/logout-all", {});
export const recordActivity = () => write("post", "/auth/activity", {});

export function login(
  body: components["schemas"]["Login"],
  signal: AbortSignal,
) {
  return write("post", "/auth/login", { body, signal, anonymous: true });
}

export function startSignup(
  body: components["schemas"]["Signup"],
  signal: AbortSignal,
) {
  return write("post", "/auth/register/start", { body, signal });
}

export function completeSignup(
  body: components["schemas"]["Register"],
  signal: AbortSignal,
) {
  return write("post", "/auth/register", { body, signal });
}

export function startReset(email: string, signal: AbortSignal) {
  return write("post", "/auth/reset/start", { body: { email }, signal });
}

export function verifyReset(
  body: components["schemas"]["Verify"],
  signal: AbortSignal,
) {
  return write("post", "/auth/reset/verify", { body, signal });
}

export function recoverByKey(
  body: components["schemas"]["Recover"],
  signal: AbortSignal,
) {
  return write("post", "/auth/recover", { body, signal, anonymous: true });
}

export function startRelease(email: string) {
  return write("post", "/auth/email-release/start", { body: { email } });
}

export function verifyRelease(body: components["schemas"]["ReleaseAddress"]) {
  return write("post", "/auth/email-release/verify", { body });
}
