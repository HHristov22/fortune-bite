import { lastDay } from "../../shared/time";
import { Back } from "../../shared/components/ui";
import type { Celebration } from "../../shared/api/events";

export const labels = {
  draft: "Събираме късмети",
  collecting: "Събираме късмети",
  preparing: "Озвучаваме късметите",
  ready: "Баницата е на трапезата!",
  scheduled: "Насрочена",
  open: "Баницата е на трапезата!",
  closed: "Празникът приключи",
};
export function Schedule({ event: e }: { event: Celebration }) {
  if (e.read_only || !e.ends_at) return null;
  const day = new Date(lastDay(e.ends_at)).toLocaleDateString("bg-BG", {
    dateStyle: "long",
    timeZone: "UTC",
  });
  return <p>До {day} включително</p>;
}
export function Heading({ event: e }: { event: Celebration }) {
  return (
    <>
      <Back to={"/groups/" + e.group_id}>Към трапезата</Back>
      <h1>{e.title}</h1>
    </>
  );
}
