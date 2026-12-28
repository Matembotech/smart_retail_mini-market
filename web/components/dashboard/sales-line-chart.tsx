"use client";

import { useEffect, useId, useMemo, useRef, useState } from "react";

import type { SalesTrendPoint } from "@/lib/dashboard-types";
import {
  formatCompactMoney,
  formatDate,
  formatMoney,
  formatShortDate,
} from "@/lib/format";

type NormalizedPoint = {
  dateLabel: string;
  shortLabel: string;
  net: number;
  gross: number | null;
  transactions: number | null;
};

function toNumber(value: string | number | null | undefined): number {
  if (value === null || value === undefined || value === "") return 0;
  const parsed = typeof value === "number" ? value : Number(value);
  return Number.isFinite(parsed) ? parsed : 0;
}

function niceCeiling(value: number): number {
  if (value <= 0) return 1_000;
  const exponent = Math.floor(Math.log10(value));
  const base = 10 ** exponent;
  const fraction = value / base;
  const step =
    [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10].find((candidate) => fraction <= candidate) ??
    10;
  return step * base;
}

/** Smooth cubic path through points; control points are clamped to the plot. */
function smoothPath(
  points: { x: number; y: number }[],
  minY: number,
  maxY: number,
): string {
  if (points.length === 0) return "";
  const first = points[0]!;
  if (points.length === 1) return `M ${first.x} ${first.y}`;
  let path = `M ${first.x} ${first.y}`;
  const clampY = (value: number) => Math.min(maxY, Math.max(minY, value));
  for (let index = 0; index < points.length - 1; index += 1) {
    const p0 = points[index - 1] ?? points[index]!;
    const p1 = points[index]!;
    const p2 = points[index + 1]!;
    const p3 = points[index + 2] ?? p2;
    const cp1x = p1.x + (p2.x - p0.x) / 6;
    const cp1y = clampY(p1.y + (p2.y - p0.y) / 6);
    const cp2x = p2.x - (p3.x - p1.x) / 6;
    const cp2y = clampY(p2.y - (p3.y - p1.y) / 6);
    path += ` C ${cp1x} ${cp1y}, ${cp2x} ${cp2y}, ${p2.x} ${p2.y}`;
  }
  return path;
}

export function SalesLineChart({
  data,
  loading = false,
  height = 300,
  unavailableTitle = "Sales trend history unavailable",
  unavailableMessage =
    "Daily sales history is not exposed by the reporting API yet. The selected period totals below are live from the summary endpoint.",
  emptyMessage = "No completed sales were recorded for this period.",
  periodSummary,
}: {
  /** `null` means the backend does not provide historical points yet. */
  data: SalesTrendPoint[] | null;
  loading?: boolean;
  height?: number;
  unavailableTitle?: string;
  unavailableMessage?: string;
  emptyMessage?: string;
  periodSummary?: {
    label: string;
    netSales: string;
    grossSales: string;
    completedTransactions: number;
  };
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const gradientId = `salesNetArea-${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`;
  const [chartWidth, setChartWidth] = useState(640);
  const [activeIndex, setActiveIndex] = useState<number | null>(null);

  useEffect(() => {
    const element = containerRef.current;
    if (!element) return;
    const updateWidth = () => {
      const next = Math.round(element.getBoundingClientRect().width);
      if (next > 0) setChartWidth(Math.max(220, next));
    };
    updateWidth();
    const observer = new ResizeObserver(updateWidth);
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  const points = useMemo<NormalizedPoint[]>(
    () =>
      (data ?? []).map((point) => ({
        dateLabel: point.label ?? formatDate(point.bucket_start),
        shortLabel: formatShortDate(point.bucket_start),
        net: toNumber(point.net_sales),
        gross:
          point.gross_sales === null || point.gross_sales === undefined
            ? null
            : toNumber(point.gross_sales),
        transactions: point.completed_transactions ?? null,
      })),
    [data],
  );

  const hasGross = points.some((point) => point.gross !== null);
  const maxValue = Math.max(
    0,
    ...points.map((point) => Math.max(point.net, point.gross ?? 0)),
  );
  const yMax = niceCeiling(maxValue);
  const ticks = Array.from({ length: 5 }, (_, index) => (yMax / 4) * index);

  const compact = chartWidth < 420;
  const left = compact ? 56 : 64;
  const right = compact ? 12 : 16;
  const top = 20;
  const bottom = height - 40;
  const plotWidth = Math.max(80, chartWidth - left - right);
  const plotHeight = Math.max(80, bottom - top);
  const xFor = (index: number) =>
    points.length <= 1
      ? left + plotWidth / 2
      : left + (index / (points.length - 1)) * plotWidth;
  const yFor = (value: number) => bottom - (value / yMax) * plotHeight;

  const netCoords = points.map((point, index) => ({
    x: xFor(index),
    y: yFor(point.net),
  }));
  const grossCoords = points.map((point, index) => ({
    x: xFor(index),
    y: yFor(point.gross ?? 0),
  }));
  const netPath = smoothPath(netCoords, top, bottom);
  const grossPath = hasGross ? smoothPath(grossCoords, top, bottom) : "";
  const areaPath =
    netCoords.length > 1
      ? `${netPath} L ${netCoords[netCoords.length - 1]!.x} ${bottom} L ${netCoords[0]!.x} ${bottom} Z`
      : "";

  const maxLabels = Math.max(2, Math.floor(plotWidth / (compact ? 54 : 78)));
  const labelIndices = new Set<number>();
  if (points.length <= maxLabels) {
    points.forEach((_, index) => labelIndices.add(index));
  } else {
    const step = Math.ceil((points.length - 1) / (maxLabels - 1));
    for (let index = 0; index < points.length; index += step) {
      labelIndices.add(index);
    }
    labelIndices.add(points.length - 1);
  }

  const activePoint =
    activeIndex !== null && activeIndex < points.length
      ? points[activeIndex]
      : null;
  const activeX =
    activeIndex !== null && activeIndex < points.length
      ? xFor(activeIndex)
      : null;
  const tooltipHalfWidth = Math.min(120, Math.max(50, chartWidth / 2 - 8));
  const tooltipLeft =
    activeX !== null
      ? Math.min(chartWidth - tooltipHalfWidth, Math.max(tooltipHalfWidth, activeX))
      : chartWidth / 2;

  let content: React.ReactNode;
  if (loading) {
    content = (
      <div
        role="status"
        aria-busy="true"
        aria-label="Loading sales performance chart"
        className="flex h-[260px] w-full min-w-0 flex-col justify-end gap-sm rounded-md border border-light-outline-variant bg-light-surface p-lg sm:h-[300px]"
      >
        <div className="flex h-full items-end gap-sm">
          {[42, 64, 48, 76, 58, 82, 68].map((percent, index) => (
            <div
              key={index}
              className="flex-1 animate-pulse rounded-t-sm bg-light-surface-muted"
              style={{ height: `${percent}%` }}
            />
          ))}
        </div>
        <p className="text-center font-body text-body-sm text-light-on-surface-muted">
          Loading sales performance…
        </p>
      </div>
    );
  } else if (data === null) {
    content = (
      <div className="flex min-h-[260px] w-full min-w-0 flex-1 flex-col items-center justify-center gap-md rounded-lg border border-dashed border-light-outline-variant bg-light-surface px-lg py-xl text-center sm:min-h-[320px]">
        <span
          className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-primary-tint text-primary"
          aria-hidden="true"
        >
          <span className="material-symbols-outlined text-[26px]">
            query_stats
          </span>
        </span>
        <div className="mx-auto w-full max-w-[36rem] min-w-0">
          <h3 className="break-words font-headline text-title-md text-light-on-surface">
            {unavailableTitle}
          </h3>
          {periodSummary ? (
            <p className="mt-xs break-words font-label text-label-md uppercase tracking-wide text-light-on-surface-muted">
              {periodSummary.label}
            </p>
          ) : null}
          <p className="mt-xs break-words font-body text-body-md text-light-on-surface-muted">
            {unavailableMessage}
          </p>
        </div>
        {periodSummary ? (
          <dl className="mx-auto grid w-full max-w-[36rem] min-w-0 grid-cols-1 gap-sm sm:grid-cols-3">
            <div className="min-w-0 rounded-md border border-light-outline-variant bg-light-surface-card px-md py-sm">
              <dt className="break-words font-label text-label-md text-light-on-surface-muted">
                Period net sales
              </dt>
              <dd className="mt-xs break-words font-mono text-mono-md text-light-on-surface">
                {periodSummary.netSales}
              </dd>
            </div>
            <div className="min-w-0 rounded-md border border-light-outline-variant bg-light-surface-card px-md py-sm">
              <dt className="break-words font-label text-label-md text-light-on-surface-muted">
                Gross sales
              </dt>
              <dd className="mt-xs break-words font-mono text-mono-md text-light-on-surface">
                {periodSummary.grossSales}
              </dd>
            </div>
            <div className="min-w-0 rounded-md border border-light-outline-variant bg-light-surface-card px-md py-sm">
              <dt className="break-words font-label text-label-md text-light-on-surface-muted">
                Completed sales
              </dt>
              <dd className="mt-xs break-words font-mono text-mono-md text-light-on-surface">
                {periodSummary.completedTransactions}
              </dd>
            </div>
          </dl>
        ) : null}
      </div>
    );
  } else if (points.length === 0) {
    content = (
      <div
        role="status"
        className="flex min-h-[260px] w-full min-w-0 flex-1 flex-col items-center justify-center gap-sm rounded-lg border border-dashed border-light-outline-variant bg-light-surface px-lg py-xl text-center sm:min-h-[320px]"
      >
        <span
          className="material-symbols-outlined text-[36px] text-light-on-surface-muted"
          aria-hidden="true"
        >
          show_chart
        </span>
        <h3 className="font-headline text-title-md text-light-on-surface">
          No sales to plot
        </h3>
        <p className="max-w-[28rem] font-body text-body-md text-light-on-surface-muted">
          {emptyMessage}
        </p>
      </div>
    );
  } else {
    const description = `Sales performance line chart with ${points.length} data points. Net sales: ${formatMoney(maxValue)} peak value.`;
    content = (
      <div className="flex w-full min-w-0 flex-col gap-sm">
        <div className="flex min-w-0 flex-wrap items-center gap-md font-body text-body-sm text-light-on-surface-muted">
          <span className="inline-flex items-center gap-xs">
            <span
              className="h-0.5 w-5 rounded-full bg-kpi-sales"
              aria-hidden="true"
            />
            Net sales
          </span>
          {hasGross ? (
            <span className="inline-flex items-center gap-xs">
              <span
                className="h-0.5 w-5 rounded-full bg-[#0f766e]"
                aria-hidden="true"
              />
              Gross sales
            </span>
          ) : null}
          <span className="ml-auto hidden text-label-md sm:inline">
            Hover or tap a point for details
          </span>
        </div>

        <div
          className="relative w-full min-w-0"
          onPointerLeave={() => setActiveIndex(null)}
        >
          <svg
            width={chartWidth}
            height={height}
            viewBox={`0 0 ${chartWidth} ${height}`}
            role="img"
            aria-label={description}
            className="block h-auto w-full max-w-full touch-pan-y select-none"
          >
            <defs>
              <linearGradient
                id={gradientId}
                x1="0"
                y1="0"
                x2="0"
                y2="1"
              >
                <stop offset="0%" stopColor="#1d4ed8" stopOpacity="0.14" />
                <stop offset="100%" stopColor="#1d4ed8" stopOpacity="0" />
              </linearGradient>
            </defs>

            {ticks.map((tick) => {
              const y = yFor(tick);
              return (
                <g key={tick}>
                  <line
                    x1={left}
                    y1={y}
                    x2={chartWidth - right}
                    y2={y}
                    stroke="#e0e2ec"
                    strokeWidth={1}
                    strokeDasharray={tick === 0 ? undefined : "3 4"}
                  />
                  <text
                    x={left - 8}
                    y={y + 3}
                    textAnchor="end"
                    fontSize={compact ? 9 : 10}
                    fill="#5b5e67"
                  >
                    {formatCompactMoney(tick)}
                  </text>
                </g>
              );
            })}

            {areaPath ? (
              <path d={areaPath} fill={`url(#${gradientId})`} />
            ) : null}

            {hasGross ? (
              <path
                d={grossPath}
                fill="none"
                stroke="#0f766e"
                strokeWidth={2}
                strokeDasharray="5 4"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            ) : null}

            <path
              d={netPath}
              fill="none"
              stroke="#1d4ed8"
              strokeWidth={2.75}
              strokeLinecap="round"
              strokeLinejoin="round"
            />

            {points.length === 1 ? (
              <>
                <circle
                  cx={netCoords[0]!.x}
                  cy={netCoords[0]!.y}
                  r={5}
                  fill="#1d4ed8"
                  stroke="#ffffff"
                  strokeWidth={2}
                />
                {hasGross ? (
                  <circle
                    cx={grossCoords[0]!.x}
                    cy={grossCoords[0]!.y}
                    r={4}
                    fill="#0f766e"
                    stroke="#ffffff"
                    strokeWidth={2}
                  />
                ) : null}
              </>
            ) : points.length <= 36 ? (
              netCoords.map((coord, index) => (
                <circle
                  key={index}
                  cx={coord.x}
                  cy={coord.y}
                  r={activeIndex === index ? 4.5 : 2.5}
                  fill="#1d4ed8"
                  stroke="#ffffff"
                  strokeWidth={activeIndex === index ? 2 : 1}
                />
              ))
            ) : null}

            {Array.from(labelIndices).map((index) => (
              <text
                key={index}
                x={xFor(index)}
                y={height - 14}
                textAnchor={
                  index === 0
                    ? "start"
                    : index === points.length - 1
                      ? "end"
                      : "middle"
                }
                fontSize={compact ? 9 : 10}
                fill="#5b5e67"
              >
                {points[index]!.shortLabel}
              </text>
            ))}

            {activeX !== null ? (
              <line
                x1={activeX}
                y1={top}
                x2={activeX}
                y2={bottom}
                stroke="#94a3b8"
                strokeWidth={1}
                strokeDasharray="3 3"
              />
            ) : null}

            {points.map((point, index) => {
              const slot =
                points.length <= 1
                  ? plotWidth
                  : Math.max(plotWidth / (points.length - 1), 12);
              const x = xFor(index);
              const rectX =
                points.length <= 1
                  ? left
                  : Math.min(
                      Math.max(left, x - slot / 2),
                      left + plotWidth - slot,
                    );
              return (
                <rect
                  key={index}
                  x={rectX}
                  y={top}
                  width={points.length <= 1 ? plotWidth : slot}
                  height={plotHeight}
                  fill="transparent"
                  onPointerEnter={() => setActiveIndex(index)}
                  onPointerDown={() => setActiveIndex(index)}
                >
                  <title>
                    {`${point.dateLabel}: net ${formatMoney(point.net)}${
                      point.gross !== null
                        ? `, gross ${formatMoney(point.gross)}`
                        : ""
                    }${
                      point.transactions !== null
                        ? `, ${point.transactions} completed transactions`
                        : ""
                    }`}
                  </title>
                </rect>
              );
            })}
          </svg>

          {activePoint && activeX !== null ? (
            <div
              className="pointer-events-none absolute top-2 z-10 w-max -translate-x-1/2 rounded-md border border-light-outline-variant bg-light-surface-card p-sm shadow-lg"
              style={{
                left: `${tooltipLeft}px`,
                maxWidth: `${Math.min(240, chartWidth - 16)}px`,
              }}
              role="status"
            >
              <p className="font-label text-label-md text-light-on-surface">
                {activePoint.dateLabel}
              </p>
              <dl className="mt-xs flex flex-col gap-xs font-body text-body-sm">
                <div className="flex items-center justify-between gap-md">
                  <dt className="text-light-on-surface-muted">Net sales</dt>
                  <dd className="font-mono text-mono-sm text-light-on-surface">
                    {formatMoney(activePoint.net)}
                  </dd>
                </div>
                {activePoint.gross !== null ? (
                  <div className="flex items-center justify-between gap-md">
                    <dt className="text-light-on-surface-muted">Gross sales</dt>
                    <dd className="font-mono text-mono-sm text-light-on-surface">
                      {formatMoney(activePoint.gross)}
                    </dd>
                  </div>
                ) : null}
                {activePoint.transactions !== null ? (
                  <div className="flex items-center justify-between gap-md">
                    <dt className="text-light-on-surface-muted">
                      Completed sales
                    </dt>
                    <dd className="font-mono text-mono-sm text-light-on-surface">
                      {activePoint.transactions}
                    </dd>
                  </div>
                ) : null}
              </dl>
            </div>
          ) : null}
        </div>

        <div className="sr-only">
          <table>
            <caption>Sales performance data points</caption>
            <thead>
              <tr>
                <th scope="col">Date</th>
                <th scope="col">Net sales</th>
                {hasGross ? <th scope="col">Gross sales</th> : null}
                <th scope="col">Completed sales</th>
              </tr>
            </thead>
            <tbody>
              {points.map((point, index) => (
                <tr key={index}>
                  <td>{point.dateLabel}</td>
                  <td>{formatMoney(point.net)}</td>
                  {hasGross ? (
                    <td>
                      {point.gross !== null ? formatMoney(point.gross) : "—"}
                    </td>
                  ) : null}
                  <td>{point.transactions ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    );
  }

  return (
    <div ref={containerRef} className="w-full min-w-0">
      {content}
    </div>
  );
}
