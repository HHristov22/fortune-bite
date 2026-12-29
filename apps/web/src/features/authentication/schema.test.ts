import { expect, test } from "vitest";
import { signupDetails } from "./schema";

const details = {
  first_name: "Лора",
  middle_name: "Петрова",
  last_name: "Иванова",
  gender: "female",
  email: "lora@example.test",
  avatar_id: 1,
};

test("the first registration step sends no credentials or group code", () => {
  const input = {
    ...details,
    password: "a test password",
    identifier: "other",
    code: "A222222222",
    email: " lora@example.test ",
  };
  expect(signupDetails.parse(input)).toEqual(details);
});

test.each([0, 21, 1.5, undefined])(
  "registration requires an existing avatar, got %s",
  (avatar_id) => {
    expect(signupDetails.safeParse({ ...details, avatar_id }).success).toBe(
      false,
    );
  },
);

test.each(["first_name", "middle_name", "last_name", "email", "gender"])(
  "registration requires %s",
  (field) => {
    expect(
      signupDetails.safeParse({ ...details, [field]: undefined }).success,
    ).toBe(false);
  },
);
