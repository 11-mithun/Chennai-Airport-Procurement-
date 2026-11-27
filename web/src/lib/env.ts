import { createEnv } from "@t3-oss/env-nextjs";
import { z } from "zod";

/** Validated env. No secrets live in the web app; the only value is the local API origin. */
export const env = createEnv({
  server: { API_ORIGIN: z.url().default("http://127.0.0.1:5000") },
  client: {},
  runtimeEnv: { API_ORIGIN: process.env.API_ORIGIN },
  emptyStringAsUndefined: true,
});
