import { test, expect, vi } from "vitest";
import { z } from "zod";
import { apiGet } from "../../src/lib/api/client";
import { useWorkspace } from "../../src/stores/workspace";

const schema = z.object({ status: z.literal("ok") });
test("versioned API request validates JSON", async () => {
  const fetch = vi.fn().mockResolvedValue(Response.json({ status: "ok" }));
  vi.stubGlobal("fetch", fetch);
  expect(await apiGet("/health", schema)).toEqual({ status: "ok" });
  expect(fetch).toHaveBeenCalledWith(
    "/api/v1/health",
    expect.objectContaining({ cache: "no-store" }),
  );
});
test("unexpected data cannot indicate health", async () => {
  vi.stubGlobal("fetch", async () => Response.json({ status: "unknown" }));
  await expect(apiGet("/health", schema)).rejects.toThrow(
    "Unexpected service response",
  );
});
test("errors preserve the server reference", async () => {
  vi.stubGlobal("fetch", async () =>
    Response.json(
      { error: { message: "Unavailable", request_id: "req1" } },
      { status: 503 },
    ),
  );
  await expect(apiGet("/health/db", schema)).rejects.toThrow(
    "Unavailable · Ref req1",
  );
});
test("sidebar is reversible", () => {
  const initial = useWorkspace.getState();
  initial.toggle();
  expect(useWorkspace.getState().collapsed).toBe(!initial.collapsed);
  initial.toggle();
  expect(useWorkspace.getState().collapsed).toBe(initial.collapsed);
});
