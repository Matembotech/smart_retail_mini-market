"use client";

import { useEffect, useId, useMemo, useRef, useState } from "react";

export type Bar = {
  label: string;
  value: number;
  /** Optional per-bar colour. Falls back to the chart gradient. */
  color?: string;
  /** Optional pre-formatted label shown above the bar. */
  valueLabel?: string;
  /** Optional accessible description/tooltip, e.g. full TZS amount. */
  tooltip?: string;
};

function compactNumber(value: number): string {
  const abs = Math.abs(value);
  if (abs >= 1_000_000_000) return `${(value / 1_000_000_000).toFixed(1).replace(/\.0$/, "")}B`;
  if (abs >= 1_000_000) return `${(value / 1_000_000).toFixed(1).replace(/\.0$/, "")}M`;
  if (abs >= 1_000) return `${(value / 1_000).toFixed(1).replace(/\.0$/, "")}K`;
  return value.toLocaleString("en-US", { maximumFractionDigits: 2 });
}

/** Splits a label into at most two short SVG text lines. */
function wrapLabel(label: string, maxChars: number): string[] {
  const words = label.trim().split(/\s+/).filter(Boolean);
  if (words.length === 0) return ["—"];
  const lines: string[] = [];
  let current = "";
  for (const word of words) {
    const candidate = current ? `${current} ${word}` : word;
    if (candidate.length <= maxChars) {
      current = candidate;
      continue;
    }
    if (current) lines.push(current);
    current = word.length > maxChars ? `${word.slice(0, maxChars - 1)}…` : word;
    if (lines.length === 2) break;
  }
  if (lines.length < 2 && current) lines.push(current);
  if (lines.length === 2 && words.join(" ").length > lines.join(" ").length) {
    const last = lines[1] ?? "";
    lines[1] =
      last.length >= maxChars ? `${last.slice(0, maxChars - 1)}…` : `${last}…`;
  }
  return lines.slice(0, 2);
}

/**
 * Responsive SVG column chart with no external dependencies.
 *
 * The chart measures its container and renders 1:1 pixels so labels stay
 * crisp on phones. Only when the bars need more room than the card offers
 * does the chart scroll horizontally inside its own wrapper. Each bar exposes
 * a full accessible title, shows a compact value label, and wraps long labels
 * across two lines.
 */
export function BarChart({
  bars,
  height = 180,
  width = 320,
  barColor = "#1d4ed8",
}: {
  bars: Bar[];
  height?: number;
  width?: number;
  barColor?: string;
}) {
  const gradientId = `barGradient-${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`;
  const containerRef = useRef<HTMLDivElement>(null);
  const [containerWidth, setContainerWidth] = useState(width);

  useEffect(() => {
    const element = containerRef.current;
    if (!element) return;
    const updateWidth = () => {
      const next = Math.round(element.getBoundingClientRect().width);
      if (next > 0) setContainerWidth(Math.max(160, next));
    };
    updateWidth();
    const observer = new ResizeObserver(updateWidth);
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  const safeBars = useMemo(
    () =>
      bars
        .filter((bar) => Number.isFinite(bar.value))
        .map((bar) => ({ ...bar, value: Math.max(0, bar.value) })),
    [bars],
  );
  const maxValue = useMemo(
    () => Math.max(1, ...safeBars.map((bar) => bar.value)),
    [safeBars],
  );

  if (safeBars.length === 0) {
    return (
      <div
        role="status"
        className="flex min-h-32 w-full min-w-0 items-center justify-center rounded-md border border-dashed border-light-outline-variant bg-light-surface px-md py-lg text-center font-body text-body-sm text-light-on-surface-muted"
      >
        No chart data available.
      </div>
    );
  }

  const minSlotWidth = 64;
  const viewWidth = Math.max(containerWidth, safeBars.length * minSlotWidth);
  const labelArea = 38;
  const valueArea = 18;
  const topPadding = 8;
  const baseline = height - labelArea;
  const plotHeight = Math.max(24, baseline - topPadding - valueArea);
  const slotWidth = viewWidth / safeBars.length;
  const barWidth = Math.min(48, slotWidth * 0.56);
  const maxLabelChars = Math.max(6, Math.floor(slotWidth / 6.2));
  const hasPerBarColours = safeBars.some((bar) => Boolean(bar.color));
  const summary = safeBars
    .map((bar) => `${bar.label}: ${bar.valueLabel ?? compactNumber(bar.value)}`)
    .join(", ");

  return (
    <div ref={containerRef} className="w-full min-w-0">
      <div className="w-full min-w-0 overflow-x-auto pb-1 scrollbar-thin">
        <svg
          width={viewWidth}
          height={height}
          viewBox={`0 0 ${viewWidth} ${height}`}
          className="block select-none"
          preserveAspectRatio="xMidYMid meet"
          role="img"
          aria-label={`Bar chart. ${summary}`}
        >
          <defs>
            <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={barColor} />
              <stop offset="100%" stopColor="#0f766e" />
            </linearGradient>
          </defs>

          <line
            x1={0}
            y1={baseline + 0.5}
            x2={viewWidth}
            y2={baseline + 0.5}
            stroke="#e0e2ec"
            strokeWidth={1}
          />

          {safeBars.map((bar, index) => {
            const barHeight = (bar.value / maxValue) * plotHeight;
            const y = baseline - barHeight;
            const x = index * slotWidth + (slotWidth - barWidth) / 2;
            const valueText = bar.valueLabel ?? compactNumber(bar.value);
            const lines = wrapLabel(bar.label, maxLabelChars);
            const title = bar.tooltip ?? `${bar.label}: ${valueText}`;

            return (
              <g key={`${bar.label}-${index}`}>
                <title>{title}</title>
                {barHeight > 0 ? (
                  <rect
                    x={x}
                    y={y}
                    width={barWidth}
                    height={barHeight}
                    fill={
                      bar.color
                        ? bar.color
                        : hasPerBarColours
                          ? barColor
                          : `url(#${gradientId})`
                    }
                    rx={4}
                  />
                ) : null}
                <text
                  x={x + barWidth / 2}
                  y={Math.max(10, y - 6)}
                  textAnchor="middle"
                  fontSize="9"
                  fontWeight="600"
                  fill="#181c23"
                >
                  {valueText}
                </text>
                <text
                  x={x + barWidth / 2}
                  y={baseline + 14}
                  textAnchor="middle"
                  fontSize="10"
                  fill="#5b5e67"
                >
                  {lines.map((line, lineIndex) => (
                    <tspan
                      key={lineIndex}
                      x={x + barWidth / 2}
                      dy={lineIndex === 0 ? 0 : 11}
                    >
                      {line}
                    </tspan>
                  ))}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
}
