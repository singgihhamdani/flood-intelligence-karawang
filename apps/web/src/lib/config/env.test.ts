import { describe, expect, it } from "vitest";

import { parsePublicEnv } from "./env";

describe("parsePublicEnv", () => {
  it("applies safe prototype defaults when optional vars are omitted", () => {
    const parsed = parsePublicEnv({});
    expect(parsed).toEqual({
      NEXT_PUBLIC_APP_ENV: "local",
      NEXT_PUBLIC_DEFAULT_REGION_CODE: "karawang",
      NEXT_PUBLIC_PROTOTYPE_MODE: true,
    });
  });

  it("parses explicit production values", () => {
    const parsed = parsePublicEnv({
      NEXT_PUBLIC_APP_ENV: "production",
      NEXT_PUBLIC_DEFAULT_REGION_CODE: "karawang",
      NEXT_PUBLIC_PROTOTYPE_MODE: "false",
    });
    expect(parsed.NEXT_PUBLIC_APP_ENV).toBe("production");
    expect(parsed.NEXT_PUBLIC_PROTOTYPE_MODE).toBe(false);
  });

  it("rejects invalid environment names", () => {
    expect(() =>
      parsePublicEnv({
        NEXT_PUBLIC_APP_ENV: "invalid_env",
      }),
    ).toThrow();
  });
});
