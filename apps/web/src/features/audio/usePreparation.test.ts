import { expect, test } from "vitest";
import { QueryClient, QueryObserver } from "@tanstack/react-query";
import { preparationQuery } from "./usePreparation";

const first = { id: "one", content_version: 1 };
const event = {
  id: "event",
  status: "open",
  is_owner: true,
  read_only: false,
  audio_mode: "required",
  count: 1,
  pending: 0,
  failed: 0,
  fortunes: [first],
} as const;

test("the audio cache follows the content and visibility of the latest table poll", () => {
  const key = preparationQuery(event).queryKey;
  expect(key[0]).toBe("/events/event/preparation");
  const next = {
    ...event,
    writer_mode: "all",
    fortunes: [{ ...first, drawn: true }],
  };
  expect(preparationQuery(next).queryKey).toEqual(key);
  for (const change of [
    { fortunes: [{ ...first, content_version: 2 }] },
    { fortunes: [{ ...first, id: "replacement" }] },
    { fortunes: [], count: 0 },
    { count: 2 },
    { is_owner: false },
    { pending: 1 },
    { failed: 1 },
  ]) {
    expect(preparationQuery({ ...event, ...change }).queryKey).not.toEqual(key);
  }
});

test("pending refresh keeps only unchanged previews from the same access scope", () => {
  const client = new QueryClient();
  const query = preparationQuery(event);
  const preview = {
    fortune_id: first.id,
    status: "ready",
    error_code: null,
    preview_url: "/api/v1/events/event/fortunes/one/preview",
  };
  client.setQueryData(query.queryKey, {
    version: 1,
    status: event.status,
    ready: 1,
    total: 1,
    failed: 0,
    items: [preview],
  });
  const observer = new QueryObserver(client, query);
  observer.setOptions(preparationQuery({ ...event, count: 2 }));
  expect(observer.getCurrentResult().data?.items).toEqual([preview]);
  observer.setOptions(
    preparationQuery({
      ...event,
      fortunes: [{ ...first, content_version: 2 }],
    }),
  );
  expect(observer.getCurrentResult().data?.items).toEqual([]);
  observer.setOptions(preparationQuery({ ...event, is_owner: false }));
  expect(observer.getCurrentResult().data).toBeUndefined();
  observer.setOptions(preparationQuery({ ...event, id: "another" }));
  expect(observer.getCurrentResult().data).toBeUndefined();
  client.clear();
});
