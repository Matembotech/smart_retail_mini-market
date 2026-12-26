"use client";

import { useMemo } from "react";

type Bar = { label: string; value: number };

/**
 * Tiny SVG bar chart with no external dependencies.
 * Bars are scaled to the max value and rendered with a subtle label underneath.
 */
export function BarChart({
  bars,
  height = 120,
  width = 300,
  barColor = "#0b2d5b",
}: {
  bars: Bar[];
  height?: number;
  width?: number;
  barColor?: string;
}) {
  const maxValue = useMemo(
    () => Math.max(1, ...bars.map((b) => b.value)),
    [bars],
  );

  return (
    <svg
      width={width}
      height={height}
      viewBox={`0 0 ${width} ${height}`}
      role="img"
      aria-label="Bar chart"
    >
      <defs>
        <linearGradient id="barGradient" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={barColor} />
          <stop offset="100%" stopColor="#14b8a6" />
        </linearGradient>
      </defs>
      {bars.map((bar, i) => {
        const barHeight = Math.max(6, (bar.value / maxValue) * (height - 32));
        const y = height - barHeight - 8;
        const x = i * (width / bars.length) + (width / bars.length) * 0.25;
        const barWidth = (width / bars.length) * 0.5;
        return (
          <g key={i}>
            <rect
              x={x}
              y={y}
              width={barWidth}
              height={barHeight}
              fill="url(#barGradient)"
              rx={2}
            />
            <text
              x={x + barWidth / 2}
              y={height - 4}
              textAnchor="middle"
              fontSize="9"
              fill="#5b5e67"
            >
              {bar.label}
            </text>
          </g>
        );
      })}
    </svg>
  );
}
