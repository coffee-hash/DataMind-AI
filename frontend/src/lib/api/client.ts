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
  const timeout = AbortSignal.timeout(
    path.endsWith("/messages")
      ? 180000
      : path.endsWith("/analytics/ask")
        ? 100000
        : path.includes("/datasets")
          ? 45000
          : 8000,
  );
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

async function authorized(path: string, request: () => Promise<Response>) {
  const before = proof();
  let response = await request();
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
    if ((await renewal) && before === proof()) response = await request();
  }
  if (
    response.status === 401 &&
    !anonymous.includes(path) &&
    typeof window !== "undefined"
  ) {
    window.dispatchEvent(new Event("datamind:expired"));
  }
  if (response.ok) return response;
  const data: unknown = await response.json().catch(() => null);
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
export function uploadFile<T>(
  path: string,
  file: File,
  schema: z.ZodType<T>,
  progress: (n: number) => void,
) {
  return authorized(
    path,
    () =>
      new Promise<Response>((resolve, reject) => {
        const xhr = new XMLHttpRequest();
        xhr.open("POST", "/api/v1" + path);
        xhr.setRequestHeader("X-File-Name", encodeURIComponent(file.name));
        xhr.setRequestHeader("X-CSRF-Token", proof());
        xhr.setRequestHeader("Content-Type", "application/octet-stream");
        xhr.timeout = 120000;
        xhr.upload.onprogress = (e) => {
          if (e.lengthComputable)
            progress(Math.round((e.loaded / e.total) * 100));
        };
        xhr.onload = () =>
          resolve(new Response(xhr.responseText, { status: xhr.status }));
        xhr.onerror =
          xhr.ontimeout =
          xhr.onabort =
            () =>
              reject(new Error("Upload interrupted. Check the connection."));
        xhr.send(file);
      }),
  ).then(async (response) => schema.parse(await response.json()));
}
export async function downloadFile(path: string, filename: string) {
  const response = await authorized(path, () => send(path, "GET"));
  const href = URL.createObjectURL(await response.blob());
  const a = document.createElement("a");
  a.href = href;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(href), 60000);
}
export async function api<T>(
  path: string,
  schema: z.ZodType<T>,
  method: Method = "GET",
  body?: unknown,
  signal?: AbortSignal,
): Promise<T> {
  const response = await authorized(path, () =>
    send(path, method, body, signal),
  );
  const data: unknown = await response.json().catch(() => null);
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

export async function postStream(
  path: string,
  body: unknown,
  onEvent: (event: unknown) => void,
) {
  const response = await authorized(path, () => send(path, "POST", body));
  if (!response.body) throw Error("Response stream unavailable");
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += value;
      const lines = buffer.split("\n");
      buffer = lines.pop()!;
      for (const line of lines) if (line) onEvent(JSON.parse(line));
    }
    if (buffer.trim()) throw Error("Incomplete response");
  } finally {
    await reader.cancel();
  }
}
