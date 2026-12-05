"use client";

import { useEffect, useRef, useState } from "react";

// Gambar panda 8-bit: K = hitam, W = putih, P = pink, titik = kosong.
// Setiap huruf adalah satu kotak (piksel).
const SPRITE = [
  "..KKK......KKK..",
  ".KKKKK....KKKKK.",
  ".KKKKKKKKKKKKKK.",
  ".KKKWWWWWWWWKKK.",
  ".KWWWWWWWWWWWWK.",
  "KWWKKKKWWKKKKWWK",
  "KWWKKKKWWKKKKWWK",
  "KWWKKKKWWKKKKWWK",
  "KWPPWWWWWWWWPPWK",
  ".KWWWWKKKKWWWWK.",
  ".KWWWWWKKWWWWWK.",
  ".KWWWWKWWKWWWWK.",
  "..KWWWWKKWWWWK..",
  "..KKKKKKKKKKKK..",
];

const COLOR: Record<string, string> = {
  K: "#1B1B2F",
  W: "#FFFFFF",
  P: "#FFC099",
};

// Gabungkan kotak yang berwarna sama dalam satu baris supaya ringan.
const RECTS = SPRITE.flatMap((row, y) => {
  const out: { x: number; y: number; w: number; fill: string }[] = [];
  let x = 0;
  while (x < row.length) {
    const ch = row[x];
    if (ch === ".") {
      x++;
      continue;
    }
    let end = x;
    while (end < row.length && row[end] === ch) end++;
    out.push({ x, y, w: end - x, fill: COLOR[ch] });
    x = end;
  }
  return out;
});

const clamp = (v: number) => Math.max(-1, Math.min(1, v));

// Ekspresi panda: biasa, senang (ada kilauan), atau sedih (mata ke bawah
// dan ada air mata).
export type PandaMood = "normal" | "happy" | "sad";

const SPARKLE = "#FFB45C";
const TEAR = "#6EC6FF";

export default function Panda({
  className = "bp-panda",
  mood = "normal",
  follow = true,
  label = "Maskot panda",
}: {
  className?: string;
  mood?: PandaMood;
  /** Mata mengikuti kursor. Matikan untuk panda yang diam. */
  follow?: boolean;
  label?: string;
}) {
  const ref = useRef<SVGSVGElement>(null);
  const [look, setLook] = useState({ dx: 0, dy: 0 });

  useEffect(() => {
    if (!follow) return;
    // Hormati pengguna yang tidak mau ada gerakan.
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    const onMove = (e: PointerEvent) => {
      if (e.pointerType !== "mouse" || !ref.current) return;
      const r = ref.current.getBoundingClientRect();
      const vx = e.clientX - (r.left + r.width / 2);
      const vy = e.clientY - (r.top + r.height / 2);
      const step = r.width * 0.2;
      const next = {
        dx: clamp(Math.round(vx / step)),
        dy: clamp(Math.round(vy / step)),
      };
      setLook((prev) =>
        prev.dx === next.dx && prev.dy === next.dy ? prev : next,
      );
    };

    window.addEventListener("pointermove", onMove);
    return () => window.removeEventListener("pointermove", onMove);
  }, [follow]);

  // Saat sedih mata melihat ke bawah, selain itu ikut kursor (atau ke depan).
  const eye =
    mood === "sad" ? { dx: 0, dy: 1 } : follow ? look : { dx: 0, dy: 0 };

  return (
    <svg
      ref={ref}
      viewBox="0 0 16 14"
      overflow="visible"
      shapeRendering="crispEdges"
      role="img"
      aria-label={label}
      className={className}
    >
      {RECTS.map((r, i) => (
        <rect key={i} x={r.x} y={r.y} width={r.w} height={1} fill={r.fill} />
      ))}
      {/* Bola mata: ikut bergeser mengikuti kursor */}
      <rect
        x={5 + eye.dx}
        y={6 + eye.dy}
        width={1}
        height={1}
        fill="#FFFFFF"
      />
      <rect
        x={10 + eye.dx}
        y={6 + eye.dy}
        width={1}
        height={1}
        fill="#FFFFFF"
      />
      {mood === "happy" && (
        <g fill={SPARKLE}>
          <rect x={-1.5} y={2} width={1} height={1} />
          <rect x={16.5} y={1} width={1} height={1} />
          <rect x={17} y={3} width={0.6} height={0.6} />
        </g>
      )}
      {mood === "sad" && (
        <g fill={TEAR}>
          <rect x={4} y={8} width={1} height={1} />
          <rect x={4} y={9} width={1} height={1} />
          <rect x={11} y={8} width={1} height={1} />
          <rect x={11} y={9} width={1} height={1} />
        </g>
      )}
    </svg>
  );
}