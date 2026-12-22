/** Cookie/CSRF API client. Tokens remain in memory; mutations are never replayed. */
export interface SessionUser {
  id: string;
  username: string | null;
  email: string | null;
  display_name: string;
  active: boolean;
  must_change_password: boolean;
  version: number;
  roles: string[];
  permissions: string[];
}
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}
export function publicApiBase(
  value = import.meta.env.VITE_API_BASE_URL ?? "/api/v1",
) {
  // Authenticated integration deliberately requires one origin for cookies/CSRF.
  if (
    !value.startsWith("/") ||
    value.startsWith("//") ||
    /[\\?#]/.test(value)
  ) {
    throw new Error("Configure a same-origin API path for employee sessions.");
  }
  return value.replace(/\/$/, "");
}
export class AuthClient {
  private csrf: string | null = null;
  constructor(private base: string = publicApiBase()) {}
  async request<T>(
    path: string,
    method = "GET",
    body?: unknown,
    signal?: AbortSignal,
  ): Promise<T> {
    if (method !== "GET" && !this.csrf) await this.refreshCsrf(signal);
    const headers: Record<string, string> = {};
    if (body !== undefined) headers["Content-Type"] = "application/json";
    if (method !== "GET") headers["X-CSRF-Token"] = this.csrf!;
    const response = await fetch(this.base + path, {
      method,
      credentials: "same-origin",
      cache: "no-store",
      headers,
      signal,
      ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
    });
    if (!response.ok) {
      if (response.status === 401 || response.status === 403) this.csrf = null;
      let detail = "The request could not be completed. Please try again.";
      try {
        const data: unknown = await response.json();
        if (
          data &&
          typeof data === "object" &&
          "detail" in data &&
          typeof data.detail === "string"
        )
          detail = data.detail;
      } catch {
        /* Do not display proxy HTML, submitted secrets or server exception text. */
      }
      throw new ApiError(response.status, detail);
    }
    return response.status === 204
      ? (undefined as T)
      : ((await response.json()) as T);
  }
  async refreshCsrf(signal?: AbortSignal) {
    const data = await this.request<{ csrf_token: string }>(
      "/auth/csrf",
      "GET",
      undefined,
      signal,
    );
    if (typeof data.csrf_token !== "string" || data.csrf_token.length !== 43)
      throw new Error("Invalid session response.");
    this.csrf = data.csrf_token;
  }
  me(signal?: AbortSignal) {
    return this.request<SessionUser>("/auth/me", "GET", undefined, signal);
  }
  async login(username: string, password: string) {
    await this.refreshCsrf();
    const data = await this.request<{ user: SessionUser; csrf_token: string }>(
      "/auth/login",
      "POST",
      { ...(username.includes("@") ? { email: username } : { username }), password },
    );
    this.csrf = data.csrf_token;
    return data.user;
  }
  async reauthenticate(password: string) {
    const data = await this.request<{ csrf_token: string }>(
      "/auth/reauthenticate",
      "POST",
      { password },
    );
    this.csrf = data.csrf_token;
  }
  async logout() {
    try {
      // Another tab can rotate this session's token while ours is still cached.
      await this.refreshCsrf();
      const result = await this.request<unknown>("/auth/logout", "POST");
      if (result !== undefined) throw new Error("Unexpected sign-out response.");
    } finally {
      this.csrf = null;
    }
  }
  async upload(orderId: string, file: File) {
    if (!this.csrf) await this.refreshCsrf();
    const response = await fetch(
      `${this.base}/work-orders/${orderId}/files?filename=${encodeURIComponent(file.name)}`,
      {
        method: "POST",
        credentials: "same-origin",
        cache: "no-store",
        headers: { "X-CSRF-Token": this.csrf! },
        body: file,
      },
    );
    if (!response.ok)
      throw new ApiError(
        response.status,
        "Drawing upload failed. Check its format, size and your access.",
      );
    return (await response.json()) as {
      id: string;
      name: string;
      size: number;
      type: string;
      url: string;
    };
  }
  async download(path: string): Promise<Blob> {
    if (!path.startsWith("/api/v1/"))
      throw new Error("Unexpected private download path.");
    const response = await fetch(this.base + path.slice("/api/v1".length), {
      credentials: "same-origin",
      cache: "no-store",
    });
    if (!response.ok)
      throw new ApiError(
        response.status,
        "Download unavailable or access denied.",
      );
    return response.blob();
  }
}
export const authClient = new AuthClient();
