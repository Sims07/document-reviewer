import { describe, expect, it } from "vitest";
import {
  allowsNavigation,
  isSourceId,
  navigationPolicy,
  secureUrl,
} from "../../src/review/domain/navigation";
describe("navigation policy", () => {
  it("recognises the two sources only", () => {
    expect(isSourceId("mega")).toBe(true);
    expect(isSourceId("confluence")).toBe(true);
    expect(isSourceId("other")).toBe(false);
  });
  it("allows only HTTPS URLs without embedded credentials", () => {
    expect(secureUrl("https://example.invalid/path").hostname).toBe(
      "example.invalid",
    );
    for (const value of [
      null,
      1,
      "a".repeat(4097),
      "https://example.invalid/a b",
      "http://example.invalid",
      "file:///x",
      "javascript:alert(1)",
      "https://user:pass@example.invalid",
      "https://user@example.invalid",
      "not-a-url",
    ]) {
      expect(() => secureUrl(value)).toThrow();
    }
  });
  it("matches exact origins, not domain prefixes or suffixes", () => {
    const p = navigationPolicy(
      "https://example.invalid/path",
      " https://sso.example.invalid  https://example.invalid:8443 ",
    );
    expect(p.url).toBe("https://example.invalid/path");
    for (const url of [
      "https://example.invalid/next",
      "https://sso.example.invalid/login",
      "https://example.invalid:8443/",
    ])
      expect(allowsNavigation(url, p.origins)).toBe(true);
    for (const url of [
      "https://example.invalid.other.invalid",
      "https://other.invalid",
      "http://example.invalid",
      "https://example.invalid:8080",
      "file:///x",
    ])
      expect(allowsNavigation(url, p.origins)).toBe(false);
  });
  it("rejects malformed or path-specific extra origins", () => {
    for (const value of [
      null,
      "a".repeat(4097),
      "https://example.invalid/path",
      "https://example.invalid/?x=1",
      "https://example.invalid/#hash",
    ])
      expect(() =>
        navigationPolicy("https://example.invalid", value),
      ).toThrow();
    expect(navigationPolicy("https://example.invalid", "").origins.size).toBe(
      1,
    );
  });
});
