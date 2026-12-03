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
  P: "#FF8FB1",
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

export default function Panda() {
  const ref = useRef<SVGSVGElement>(null);
  const [look, setLook] = useState({ dx: 0, dy: 0 });

  useEffect(() => {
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
  }, []);

  return (
    <svg
      ref={ref}
      viewBox="0 0 16 14"
      shapeRendering="crispEdges"
      role="img"
      aria-label="Maskot panda"
      style={{
        width: "min(24rem, 60vw, 34vh)",
        height: "auto",
        display: "block",
      }}
    >
      {RECTS.map((r, i) => (
        <rect key={i} x={r.x} y={r.y} width={r.w} height={1} fill={r.fill} />
      ))}
      {/* Bola mata: ikut bergeser mengikuti kursor */}
      <rect
        x={5 + look.dx}
        y={6 + look.dy}
        width={1}
        height={1}
        fill="#FFFFFF"
      />
      <rect
        x={10 + look.dx}
        y={6 + look.dy}
        width={1}
        height={1}
        fill="#FFFFFF"
      />
    </svg>
  );
}
