import type { SourceId } from "./navigation";

export interface WindowBounds {
  left: number;
  top: number;
  width: number;
  height: number;
}

export function reviewLayout(
  area: WindowBounds,
  documentPercent: number,
): Record<SourceId | "document", WindowBounds> {
  const ratio = Math.min(68, Math.max(32, documentPercent)) / 100;
  const leftWidth = Math.round(area.width * ratio);
  const rightWidth = area.width - leftWidth;
  const topHeight = Math.round(area.height / 2);
  const right = area.left + leftWidth;
  return {
    document: { ...area, width: leftWidth },
    mega: {
      left: right,
      top: area.top,
      width: rightWidth,
      height: topHeight,
    },
    confluence: {
      left: right,
      top: area.top + topHeight,
      width: rightWidth,
      height: area.height - topHeight,
    },
  };
}

export function popupFeatures(bounds: WindowBounds): string {
  return [
    "noopener",
    "noreferrer",
    "popup",
    "left=" + bounds.left,
    "top=" + bounds.top,
    "width=" + bounds.width,
    "height=" + bounds.height,
  ].join(",");
}
