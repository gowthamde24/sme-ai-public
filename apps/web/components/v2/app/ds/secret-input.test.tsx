import { readdirSync, readFileSync, statSync } from "node:fs";
import path from "node:path";

import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { SecretInput } from "./secret-input";

afterEach(() => vi.unstubAllGlobals());
const draw = () => {
  render(<SecretInput aria-label="Access key" defaultValue="k" className="x" />);
  return screen.getByLabelText("Access key") as HTMLInputElement;
};

describe("a key of another company is never a sign-in field", () => {
  it("is a text field drawn as dots, closed to browser and password-manager filling", () => {
    vi.stubGlobal("CSS", { supports: () => true });
    const field = draw();
    expect(field.type).toBe("text");
    expect(field.getAttribute("autocomplete")).toBe("off");
    for (const a of ["data-1p-ignore", "data-lpignore", "data-bwignore", "data-form-type"]) expect(field.hasAttribute(a), a).toBe(true);
    expect(field.className).toContain("[-webkit-text-security:disc]");
  });
  it("where the browser cannot draw dots it is a NEW password field, which saved sign-ins are not put into", () => {
    vi.stubGlobal("CSS", { supports: () => false });
    const field = draw();
    expect(field.type).toBe("password");
    expect(field.getAttribute("autocomplete")).toBe("new-password");
  });
});

describe("no screen of the app asks for a key with a password field", () => {
  const files = (dir: string): string[] => readdirSync(dir).flatMap((n) => (statSync(path.join(dir, n)).isDirectory() ? files(path.join(dir, n)) : /(?<!\.test)\.tsx$/.test(n) ? [path.join(dir, n)] : []));
  it("only the sign-in screens (components/v2/auth, app/login, app/signup, app/auth) may; a key uses SecretInput", () => {
    const found = ["components/v2/app", "app/app", "app/connect"].flatMap(files).filter((f) => f !== path.join("components/v2/app/ds/secret-input.tsx") && /type=("password"|\{[^}]*"password"[^}]*\})/.test(readFileSync(f, "utf8")));
    expect(found).toEqual([]);
  });
});
