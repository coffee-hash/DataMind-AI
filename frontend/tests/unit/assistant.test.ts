import { test, expect, vi } from "vitest";
import { arrange, event } from "../../src/features/assistant/contracts";
import { postStream } from "../../src/lib/api/client";

test("filter and sort without changing original evidence", () => {
  const rows = [
    ["abc", 9],
    ["abd", 23],
    ["xy", 42],
  ];
  expect(arrange(rows, "AB", 1, true)).toEqual([rows[1], rows[0]]);
  expect(rows[0][1]).toBe(9);
});
test("the stream decoder reassembles split UTF-8 events", async () => {
  const bytes = new TextEncoder().encode(
    '{"event":"delta","data":"€"}\n{"event":"status","data":"done"}\n',
  );
  vi.stubGlobal("document", { cookie: "dm_csrf=abc" });
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      new Response(
        new ReadableStream({
          start(controller) {
            for (const b of bytes) controller.enqueue(Uint8Array.of(b));
            controller.close();
          },
        }),
      ),
    ),
  );
  const values: unknown[] = [];
  await postStream("/test/messages", { question: "test" }, (v) =>
    values.push(event.parse(v).data),
  );
  expect(values).toEqual(["€", "done"]);
});
