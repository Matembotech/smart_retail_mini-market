"use client";

import JsBarcode from "jsbarcode";
import { useEffect, useRef } from "react";

/** Renders a Code 128 barcode (with the human-readable value) as SVG. */
export function BarcodeSvg({
  value,
  height = 56,
  className,
}: {
  value: string;
  height?: number;
  className?: string;
}) {
  const ref = useRef<SVGSVGElement>(null);

  useEffect(() => {
    if (!ref.current) return;
    try {
      JsBarcode(ref.current, value, {
        format: "CODE128",
        height,
        width: 2,
        fontSize: 14,
        margin: 8,
        displayValue: true,
        font: "RedHatMono, monospace",
      });
    } catch {
      // Non-encodable value: leave the SVG empty rather than crashing.
    }
  }, [value, height]);

  return <svg ref={ref} className={className} role="img" aria-label={`Barcode ${value}`} />;
}
