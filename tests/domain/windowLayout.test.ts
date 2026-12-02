import { describe, expect, it } from "vitest";
import {
  popupFeatures,
  reviewLayout,
} from "../../src/review/domain/windowLayout";

describe("review window layout", () => {
  const area = { left: -1920, top: 24, width: 1920, height: 1041 };

  it("tiles the available area without gaps even with an odd height", () => {
    expect(reviewLayout(area, 50)).toEqual({
      document: { left: -1920, top: 24, width: 960, height: 1041 },
      mega: { left: -960, top: 24, width: 960, height: 521 },
      confluence: { left: -960, top: 545, width: 960, height: 520 },
    });
  });

  it("applies the selected width within the supported range", () => {
    expect(reviewLayout(area, 60).document.width).toBe(1152);
    expect(reviewLayout(area, 0).document.width).toBe(614);
    expect(reviewLayout(area, 100).document.width).toBe(1306);
  });

  it("requests popup geometry without exposing the opener or referrer", () => {
    expect(popupFeatures(reviewLayout(area, 50).mega)).toBe(
      "noopener,noreferrer,popup,left=-960,top=24,width=960,height=521",
    );
  });
});
