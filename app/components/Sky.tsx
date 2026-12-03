import type { CSSProperties } from "react";

// Awan 8-bit: W = putih, S = bayangan bawah, titik = kosong.
const SHAPES = [
  [
    "......WWWW..........",
    "....WWWWWWWW..WWW...",
    "...WWWWWWWWWWWWWWW..",
    ".WWWWWWWWWWWWWWWWWW.",
    "WWWWWWWWWWWWWWWWWWWW",
    "WWWWWWWWWWWWWWWWWWWW",
    ".SSSSSSSSSSSSSSSSSS.",
  ],
  [
    "...WWW......",
    ".WWWWWWWWW..",
    "WWWWWWWWWWWW",
    "WWWWWWWWWWWW",
    ".SSSSSSSSSS.",
  ],
];

const FILL: Record<string, string> = { W: "#FFFFFF", S: "#FFE8CC" };

// Gabungkan kotak sewarna dalam satu baris supaya ringan.
const SPRITES = SHAPES.map((rows) => ({
  w: rows[0].length,
  h: rows.length,
  rects: rows.flatMap((row, y) => {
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
      out.push({ x, y, w: end - x, fill: FILL[ch] });
      x = end;
    }
    return out;
  }),
}));

// top = posisi vertikal, w = lebar (px desain 1440x900),
// dur = lama satu putaran, delay negatif supaya awan sudah tersebar saat dibuka,
// x = posisi diam kalau pengguna mematikan animasi.
const CLOUDS = [
  { s: 0, top: "13%", w: 220, dur: 75, delay: -12, x: "18%", o: 1 },
  { s: 1, top: "27%", w: 130, dur: 95, delay: -60, x: "70%", o: 0.75 },
  { s: 0, top: "7%", w: 150, dur: 110, delay: -80, x: "55%", o: 0.7 },
  { s: 1, top: "43%", w: 110, dur: 85, delay: -30, x: "8%", o: 0.8 },
  { s: 0, top: "58%", w: 190, dur: 70, delay: -45, x: "80%", o: 0.9 },
  { s: 1, top: "20%", w: 90, dur: 120, delay: -20, x: "40%", o: 0.6 },
];

export default function Sky() {
  return (
    <div className="bp-sky" aria-hidden="true">
      {CLOUDS.map((c, i) => {
        const sp = SPRITES[c.s];
        return (
          <svg
            key={i}
            className="bp-cloud"
            viewBox={`0 0 ${sp.w} ${sp.h}`}
            shapeRendering="crispEdges"
            style={
              {
                top: c.top,
                opacity: c.o,
                "--w": c.w,
                "--dur": `${c.dur}s`,
                "--delay": `${c.delay}s`,
                "--x": c.x,
              } as CSSProperties
            }
          >
            {sp.rects.map((r, j) => (
              <rect
                key={j}
                x={r.x}
                y={r.y}
                width={r.w}
                height={1}
                fill={r.fill}
              />
            ))}
          </svg>
        );
      })}
    </div>
  );
}