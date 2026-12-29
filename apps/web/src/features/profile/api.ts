import type { components } from "../../api/generated/types";
import { write } from "../../shared/api/endpoints";

export type Profile = components["schemas"]["Profile"];

export function editProfile(body: components["schemas"]["EditProfile"]) {
  return write("patch", "/me/profile", { body });
}

export function changeAvatar(avatar_id: number) {
  return write("patch", "/me/avatar", { body: { avatar_id } });
}

export function requestChallenge(password: string) {
  return write("post", "/me/email/start", { body: { password } });
}

export function verifyAddress(challenge_id: string, code: string) {
  return write("post", "/me/email/verify", { body: { challenge_id, code } });
}

export function issueRecoveryKey(password: string) {
  return write("post", "/me/recovery-key", { body: { password } });
}

export function deleteAccount(password: string) {
  return write("delete", "/me", { body: { password } });
}
