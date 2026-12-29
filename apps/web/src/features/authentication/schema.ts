import type { components } from "../../api/generated/types";
import { MAX_NAME_LENGTH } from "../../api/generated/limits";
import { z } from "zod";

export const fields = [
  ["first_name", "Собствено име", "given-name"],
  ["middle_name", "Бащино име", "additional-name"],
  ["last_name", "Фамилия", "family-name"],
] as const;
// Match the API's Unicode code point count. HTML maxlength counts UTF-16 units.
const name = z
  .string()
  .trim()
  .min(1, "Въведи име.")
  .refine(
    (value) => Array.from(value).length <= MAX_NAME_LENGTH,
    `До ${MAX_NAME_LENGTH} знака.`,
  );
export const schema = z.object({
  first_name: name.optional(),
  middle_name: name.optional(),
  last_name: name.optional(),
  email: z.string().trim().email("Въведи валиден имейл.").max(254).optional(),
  gender: z.enum(["male", "female"]).optional(),
  identifier: z
    .string()
    .trim()
    .min(1, "Въведи потребителско име или имейл.")
    .optional(),
  password: z
    .string()
    .refine(
      (value) => Array.from(value).length >= 8,
      "Използвай поне 8 знака.",
    ),
});
export type Credentials = z.infer<typeof schema>;

export const emailInput = (value?: string) => {
  const trimmed = value?.trim() ?? "";
  return trimmed.indexOf("@") > 0 ? trimmed : "";
};
export type Challenge = components["schemas"]["Challenge"];
export type SignupChallenge = components["schemas"]["SignupChallenge"];

// Neither the password nor a login identifier may be sent during pre-registration.
export const signupDetails = schema
  .omit({ identifier: true, password: true })
  .required()
  .extend({ avatar_id: z.number().int().min(1).max(20) });
export type PendingSignup = {
  challenge: SignupChallenge;
  details: z.infer<typeof signupDetails>;
};
