import { useChange } from "../changes";
import { retryRecording } from "./api";
import type { components } from "../../api/generated/types";
import { Feedback } from "../../shared/components/ui";
import { Listen } from "./Listen";

type Item = components["schemas"]["Item"];
export function Recording({ item, eventId }: { item: Item; eventId: string }) {
  const retry = useChange((_, refresh) =>
    retryRecording(eventId, item.fortune_id, refresh),
  );
  if (item.preview_url)
    return (
      <div className="mt-3">
        <Listen
          url={item.preview_url}
          key={item.preview_url}
          label="Чуй записа"
        />
      </div>
    );
  return item.status === "failed" ? (
    <div>
      <p>Не успяхме да подготвим записа.</p>
      <Feedback error={retry.error} />
      <button
        type="button"
        className="secondary"
        disabled={retry.isPending}
        onClick={() => retry.mutate(undefined)}
      >
        Опитай отново
      </button>
    </div>
  ) : null;
}
