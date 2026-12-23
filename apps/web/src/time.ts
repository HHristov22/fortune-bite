import { Temporal } from "@js-temporal/polyfill";
export function instant(input: string, zone: string) {
  if (!input) return null;
  try {
    return Temporal.PlainDateTime.from(input)
      .toZonedDateTime(zone, { disambiguation: "reject" })
      .toInstant()
      .toString();
  } catch {
    throw new Error(
      "Провери часовата зона и часа. Избери час извън смяната на часовото време.",
    );
  }
}
export function local(iso: string | null, zone: string) {
  return iso
    ? Temporal.Instant.from(iso)
        .toZonedDateTimeISO(zone)
        .toPlainDateTime()
        .toString({ smallestUnit: "minute" })
    : "";
}
