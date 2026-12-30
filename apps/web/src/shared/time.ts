const sofia = new Intl.DateTimeFormat("sv-SE", {
  timeZone: "Europe/Sofia",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
});

export function calendarDay(now = new Date(), days = 0) {
  const day = new Date(sofia.format(now) + "T00:00:00Z");
  day.setUTCDate(day.getUTCDate() + days);
  return day.toISOString().slice(0, 10);
}

// The API stores an exclusive instant. The picker shows the last included date.
export function lastDay(end: string) {
  return calendarDay(new Date(Date.parse(end) - 1));
}

export const date = (s: string) =>
  new Date(s).toLocaleString("bg-BG", {
    dateStyle: "medium",
    timeStyle: "short",
  });
