import { z } from "zod";

const publicEnvSchema = z.object({
  NEXT_PUBLIC_APP_ENV: z.enum(["local", "staging", "production"]).default("local"),
  NEXT_PUBLIC_DEFAULT_REGION_CODE: z.string().min(1).default("karawang"),
  NEXT_PUBLIC_PROTOTYPE_MODE: z
    .enum(["true", "false"])
    .default("true")
    .transform((value) => value === "true"),
});

export type PublicEnv = z.infer<typeof publicEnvSchema>;

export function parsePublicEnv(raw: Record<string, string | undefined>): PublicEnv {
  return publicEnvSchema.parse({
    NEXT_PUBLIC_APP_ENV: raw.NEXT_PUBLIC_APP_ENV || undefined,
    NEXT_PUBLIC_DEFAULT_REGION_CODE: raw.NEXT_PUBLIC_DEFAULT_REGION_CODE || undefined,
    NEXT_PUBLIC_PROTOTYPE_MODE: raw.NEXT_PUBLIC_PROTOTYPE_MODE || undefined,
  });
}

export const publicEnv: PublicEnv = parsePublicEnv({
  NEXT_PUBLIC_APP_ENV: process.env.NEXT_PUBLIC_APP_ENV,
  NEXT_PUBLIC_DEFAULT_REGION_CODE: process.env.NEXT_PUBLIC_DEFAULT_REGION_CODE,
  NEXT_PUBLIC_PROTOTYPE_MODE: process.env.NEXT_PUBLIC_PROTOTYPE_MODE,
});
