import { useQueryClient } from "@tanstack/react-query";
import { prefetch } from "../../shared/api/client";
import { useChange } from "../changes";
import { MAX_FORTUNES } from "../../api/generated/limits";
import { useState } from "react";
import { BookOpen, Plus } from "lucide-react";
import { addFortune, editFortune, catalog } from "./api";
import type { components } from "../../api/generated/types";
import type { Celebration } from "../../shared/api/events";
import { FortuneCatalog } from "./FortuneCatalog";
import { Feedback, Modal } from "../../shared/components/ui";
import { useFortuneIntent } from "./useFortuneIntent";

type Fortune = components["schemas"]["Fortune"];

export function AddFortunes({ event: e }: { event: Celebration }) {
  const client = useQueryClient();
  const [mode, show] = useState<"editor" | "catalog">();
  const eventId = e.id;
  const review = e.writer_mode === "review" && !e.is_owner;
  if (!e.can_write || e.count >= MAX_FORTUNES || e.read_only) return null;
  return (
    <>
      <button
        onClick={() => {
          void prefetch(client, catalog(eventId, e.version));
          show("editor");
        }}
      >
        <Plus />
        {review ? "Предложи късмет" : "Добави късмети"}
      </button>
      {mode === "editor" && (
        <Editor
          eventId={eventId}
          withAudio={e.audio_mode === "required"}
          review={review}
          onBrowse={() => show("catalog")}
          onDone={() => show(undefined)}
        />
      )}
      {mode === "catalog" && (
        <FortuneCatalog
          eventId={eventId}
          version={e.version}
          review={review}
          capacity={MAX_FORTUNES - e.count}
          dismiss={() => show("editor")}
          done={() => show(undefined)}
        />
      )}
    </>
  );
}

export function Editor({
  eventId,
  item,
  onDone,
  withAudio,
  review = false,
  onBrowse,
}: {
  onBrowse?: () => void;
  review?: boolean;
  eventId: string;
  item?: Fortune;
  onDone: () => void;
  withAudio: boolean;
}) {
  const [display, set] = useState(item?.display_text ?? "");
  const { intent, changed, confirmChange } = useFortuneIntent(
    review,
    withAudio,
  );
  const save = useChange((_, refresh) => {
    const body = {
      display_text: display,
      expected_audio_mode: intent.withAudio ? "required" : "text_only",
    } as const;
    return item
      ? editFortune(
          eventId,
          item.id,
          {
            ...body,
            content_version: item.content_version,
          },
          refresh,
        )
      : addFortune(
          eventId,
          {
            ...body,
            expected_approval: intent.review,
          },
          refresh,
        );
  }, onDone);
  return (
    <Modal
      title={
        item
          ? "Редактирай късмета"
          : review
            ? "Предложи късмет"
            : "Добави късмети"
      }
      onClose={onDone}
      closeDisabled={save.isPending}
    >
      <form
        className="stack"
        onSubmit={(e) => {
          e.preventDefault();
          if (!changed && !save.isPending && display.trim())
            save.mutate(undefined);
        }}
      >
        <label>
          Текст на късмета
          <textarea
            required
            disabled={save.isPending}
            maxLength={400}
            value={display}
            onChange={(e) => {
              save.reset();
              set(e.target.value);
            }}
          />
        </label>
        {changed ? (
          confirmChange(save)
        ) : (
          <>
            {review && <p>Късметът ще влезе в баницата след одобрение.</p>}
            <Feedback error={save.error} />
          </>
        )}
        <button disabled={changed || save.isPending || !display.trim()}>
          {item
            ? "Запази промените"
            : review
              ? "Изпрати за одобрение"
              : "Добави късмет"}
        </button>
        {onBrowse && (
          <button
            className="secondary"
            type="button"
            disabled={changed || save.isPending || !!display.trim()}
            onClick={onBrowse}
          >
            <BookOpen />
            {review ? "Предложи от каталога" : "Добави от каталога"}
          </button>
        )}
      </form>
    </Modal>
  );
}
