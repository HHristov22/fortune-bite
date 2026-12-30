import { QueryClient, QueryObserver } from "@tanstack/react-query";
import { expect, test, vi } from "vitest";
import { signalBatch } from "./signalBatch";

test("signals during a slow read yield one fresh snapshot without a cancellation loop", async () => {
  vi.useFakeTimers();
  const client = new QueryClient();
  const batch = signalBatch(client);
  const queryKey = ["/groups/a/overview"];
  let finish!: () => void;
  const slow = new Promise<void>((resolve) => {
    finish = resolve;
  });
  let reads = 0;
  const observer = new QueryObserver(client, {
    queryKey,
    queryFn: async ({ signal }) => {
      const id = ++reads;
      if (id === 1) await slow;
      expect(signal.aborted).toBe(false);
      return id;
    },
  });
  const unsubscribe = observer.subscribe(() => {});
  try {
    for (let i = 0; i < 5; i++) {
      batch.queue(() => true);
      await vi.advanceTimersByTimeAsync(150);
    }
    expect(reads).toEqual(1);
    finish();
    await vi.advanceTimersByTimeAsync(110);
    expect(client.getQueryData(queryKey)).toEqual(2);
    // A local write refreshes its own data before the next batch.
    batch.queue(() => true);
    await observer.refetch();
    await vi.advanceTimersByTimeAsync(110);
    expect(reads).toEqual(3);
    batch.queue(() => true);
    batch.close();
    await vi.advanceTimersByTimeAsync(110);
    expect(reads).toEqual(3);
  } finally {
    batch.close();
    unsubscribe();
    client.clear();
    vi.useRealTimers();
  }
});
