import { expect, test } from "vitest";
import { MAX_NAME_LENGTH } from "../../api/generated/limits";
import { fields, signupDetails } from "./schema";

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

test.each(fields)(
  "registration applies the API's name limit to %s",
  (field) => {
    for (const length of [80, 81, 100, 101]) {
      const result = signupDetails.safeParse({
        ...details,
        [field]: "Я".repeat(length),
      });
      expect(result.success).toBe(length <= 100);
      if (!result.success)
        expect(result.error.issues[0].message).toBe(
          `До ${MAX_NAME_LENGTH} знака.`,
        );
    }
    // One non-BMP code point takes up two UTF-16 code units in a browser.
    const value = "А".repeat(MAX_NAME_LENGTH - 1) + "𐞀";
    expect(
      signupDetails.safeParse({ ...details, [field]: value }).success,
    ).toBe(true);
    expect(
      signupDetails.safeParse({ ...details, [field]: value + "А" }).success,
    ).toBe(false);
  },
);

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
