import { z } from "zod";

const failure = z.object({
  error: z.object({ message: z.string(), request_id: z.string() }),
});
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}
type Method = "GET" | "POST" | "PATCH" | "DELETE";
function proof() {
  return typeof document === "undefined"
    ? ""
    : (document.cookie.match(/(?:^|; *)dm_csrf=([a-f0-9]+)/)?.[1] ?? "");
}

async function send(
  path: string,
  method: Method,
  body?: unknown,
  signal?: AbortSignal,
) {
  const timeout = AbortSignal.timeout(8000);
  try {
    return await fetch("/api/v1" + path, {
      cache: "no-store",
      credentials: "same-origin",
      method,
      headers: {
        ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
        ...(method !== "GET" ? { "X-CSRF-Token": proof() } : {}),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
    });
  } catch {
    throw new Error(
      timeout.aborted ? "Request timed out" : "Unable to reach API",
    );
  }
}

let renewal: Promise<boolean> | undefined;
async function renew(expected: string): Promise<boolean> {
  const rotate = async () => {
    if (expected !== proof()) return false;
    const response = await send("/auth/refresh", "POST");
    if (response.status >= 500)
      throw new Error("Unable to verify your session. Try again.");
    return response.ok;
  };
  return navigator.locks
    ? navigator.locks.request("datamind-refresh", rotate)
    : rotate();
}

export async function api<T>(
  path: string,
  schema: z.ZodType<T>,
  method: Method = "GET",
  body?: unknown,
  signal?: AbortSignal,
): Promise<T> {
  const before = proof();
  let response = await send(path, method, body, signal);
  const anonymous = [
    "/auth/login",
    "/auth/register",
    "/auth/reset-password",
    "/auth/forgot-password",
  ];
  if (response.status === 401 && !anonymous.includes(path) && before) {
    renewal ??= renew(before).finally(() => {
      renewal = undefined;
    });
    if ((await renewal) && before === proof())
      response = await send(path, method, body, signal);
  }
  if (
    response.status === 401 &&
    !anonymous.includes(path) &&
    typeof window !== "undefined"
  ) {
    window.dispatchEvent(new Event("datamind:expired"));
  }
  const data: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const error = failure.safeParse(data);
    if (error.success)
      throw new ApiError(
        response.status,
        error.data.error.message + " · Ref " + error.data.error.request_id,
      );
    throw new ApiError(
      response.status,
      "Service unavailable (HTTP " + response.status + ")",
    );
  }
  const parsed = schema.safeParse(data);
  if (!parsed.success) throw new Error("Unexpected service response");
  return parsed.data;
}
export function apiGet<T>(
  path: string,
  schema: z.ZodType<T>,
  signal?: AbortSignal,
) {
  return api(path, schema, "GET", undefined, signal);
}
