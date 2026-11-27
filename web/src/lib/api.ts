import { z } from "zod";

export const MeSchema = z.object({
  username: z.string(),
  role: z.enum(["admin", "procurement_manager", "buyer", "planner", "quality_lead", "auditor"]),
  permissions: z.array(z.string()),
});
export type Me = z.infer<typeof MeSchema>;

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

/**
 * Typed fetch: same-origin, cookie session, CSRF header, response validated by Zod.
 * @param path API path beginning with /api
 * @param schema Zod schema the JSON response must satisfy
 */
export async function api<T>(path: string, schema: z.ZodType<T>, init: RequestInit = {}): Promise<T> {
  const res = await fetch(path, {
    ...init,
    credentials: "same-origin",
    headers: { ...(init.body instanceof FormData ? {} : { "Content-Type": "application/json" }), "X-MAA-Client": "web", ...init.headers },
  });
  const data: unknown = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(res.status, z.object({ error: z.string() }).safeParse(data).data?.error ?? "request failed");
  return schema.parse(data);
}

/** Permission check against the list the server sent; "*" means admin. */
export function can(me: Me | null, perm: string): boolean {
  return !!me && (me.permissions.includes("*") || me.permissions.includes(perm));
}
