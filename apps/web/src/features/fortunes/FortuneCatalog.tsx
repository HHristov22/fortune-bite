import { useChange } from "../changes";
import { catalog as eventCatalog, fillFromCatalog } from "./api";
import { useRef, useState } from "react";
import { Search } from "lucide-react";
import { useData } from "../../shared/api/client";
import { Feedback, Modal } from "../../shared/components/ui";
import { useFortuneIntent } from "./useFortuneIntent";

export function FortuneCatalog({
  eventId,
  version,
  capacity,
  review,
  dismiss,
  done,
}: {
  eventId: string;
  version: number;
  capacity: number;
  review: boolean;
  dismiss: () => void;
  done: () => void;
}) {
  const catalog = useData(eventCatalog(eventId, version));
  const [query, search] = useState("");
  const submit = useRef<HTMLButtonElement>(null);
  const [selection, choose] = useState(new Map<string, number>());
  const items = catalog.data ?? [];
  const selected = items.filter(
    (item) =>
      !item.added &&
      selection.has(item.id) &&
      selection.get(item.id) === item.content_version,
  );
  const needle = query.trim().toLocaleLowerCase("bg");
  const matches = items.filter((item) =>
    item.display_text.toLocaleLowerCase("bg").includes(needle),
  );
  const ids = selected.map((item) => item.id);
  const full = ids.length >= capacity;
  const { intent, changed, confirmChange } = useFortuneIntent(review);
  const save = useChange(
    (_, refresh) =>
      fillFromCatalog(
        eventId,
        {
          expected_version: version,
          expected_approval: intent.review,
          builtin_ids: ids,
          builtin_versions: Object.fromEntries(
            selected.map((item) => [item.id, item.content_version]),
          ),
        },
        refresh,
      ),
    done,
  );
  function toggle(id: string, revision: number, checked: boolean) {
    save.reset();
    choose((current) => {
      const next = new Map(current);
      if (checked) next.set(id, revision);
      else next.delete(id);
      return next;
    });
  }
  return (
    <Modal
      title="Избери от каталога"
      onClose={dismiss}
      closeDisabled={save.isPending}
    >
      <div className="catalog-picker">
        <label className="catalog-search">
          <Search aria-hidden="true" />
          <input
            type="search"
            aria-label="Търси късмет"
            placeholder="Търси късмет"
            value={query}
            onChange={(e) => search(e.target.value)}
          />
        </label>
        <div className="row spread catalog-summary" role="status">
          <span>Резултати · {matches.length}</span>
          <strong>Избрани · {ids.length}</strong>
        </div>
        <Feedback error={catalog.error} busy={catalog.isPending} />
        {catalog.error && (
          <button className="secondary" onClick={() => void catalog.refetch()}>
            Опитай отново
          </button>
        )}
        {catalog.data && (
          <div
            className="catalog-choices"
            role="group"
            aria-label="Късмети от каталога"
            onKeyDown={(event) => {
              if (event.key === "Enter" && !submit.current?.disabled) {
                event.preventDefault();
                submit.current?.focus();
              }
            }}
          >
            {!matches.length && (
              <p>
                {items.length
                  ? "Няма съвпадения. Опитай с друга дума."
                  : "В момента каталогът е празен."}
              </p>
            )}
            {matches.map(({ id, display_text, added, content_version }) => (
              <label key={id} className="catalog-option">
                <input
                  type="checkbox"
                  checked={!added && ids.includes(id)}
                  disabled={
                    added || save.isPending || (full && !ids.includes(id))
                  }
                  onChange={(ev) =>
                    toggle(id, content_version, ev.target.checked)
                  }
                />
                <span>
                  {display_text}
                  {added && (
                    <small>
                      {review ? "Вече е избран" : "Вече е в баницата"}
                    </small>
                  )}
                </span>
              </label>
            ))}
          </div>
        )}
        {full && (
          <p role="status">
            {ids.length === capacity
              ? "Запълни всички свободни места."
              : "Остават места за " + capacity + " късмета. Намали избора."}
          </p>
        )}
        {changed ? confirmChange(save) : <Feedback error={save.error} />}
        <button
          ref={submit}
          type="button"
          disabled={
            changed ||
            !ids.length ||
            ids.length > capacity ||
            save.isPending ||
            catalog.isFetching ||
            catalog.isError
          }
          onClick={() => save.mutate(undefined)}
        >
          {review ? "Изпрати за одобрение" : "Добави избраните"}
        </button>
      </div>
    </Modal>
  );
}
