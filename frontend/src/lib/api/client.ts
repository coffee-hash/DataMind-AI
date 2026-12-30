import { z } from "zod";

const failure = z.object({
  error: z.object({ message: z.string(), request_id: z.string() }),
});
export async function apiGet<T>(
  path: string,
  schema: z.ZodType<T>,
  signal?: AbortSignal,
): Promise<T> {
  const timeout = AbortSignal.timeout(8000);
  let response: Response;
  try {
    response = await fetch("/api/v1" + path, {
      cache: "no-store",
      signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
    });
  } catch {
    throw new Error(
      timeout.aborted ? "Request timed out" : "Unable to reach API",
    );
  }
  const data: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const error = failure.safeParse(data);
    if (error.success)
      throw new Error(
        error.data.error.message + " · Ref " + error.data.error.request_id,
      );
    throw new Error("Service unavailable (HTTP " + response.status + ")");
  }
  const parsed = schema.safeParse(data);
  if (!parsed.success) throw new Error("Unexpected service response");
  return parsed.data;
}
