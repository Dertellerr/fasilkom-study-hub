// Angka piksel 5x7 buatan sendiri supaya bentuknya tegas di gaya 8-bit
// (angka 2 dan 5 dari font kurang jelas di ukuran badge).
const GLYPHS: Record<number, string[]> = {
  1: [
    "..#..",
    ".##..",
    "..#..",
    "..#..",
    "..#..",
    "..#..",
    ".###.",
  ],
  2: [
    ".###.",
    "#...#",
    "....#",
    "...#.",
    "..#..",
    ".#...",
    "#####",
  ],
  3: [
    "####.",
    "....#",
    "....#",
    ".###.",
    "....#",
    "....#",
    "####.",
  ],
  4: [
    "...#.",
    "..##.",
    ".#.#.",
    "#..#.",
    "#####",
    "...#.",
    "...#.",
  ],
  5: [
    "#####",
    "#....",
    "####.",
    "....#",
    "....#",
    "#...#",
    ".###.",
  ],
};

export default function PixelDigit({ n }: { n: number }) {
  const rows = GLYPHS[n];
  if (!rows) return <>{n}</>;

  return (
    <svg
      className="bp-digit"
      viewBox="0 0 5 7"
      shapeRendering="crispEdges"
      aria-hidden="true"
    >
      {rows.flatMap((row, y) =>
        [...row].map((ch, x) =>
          ch === "#" ? (
            <rect
              key={`${x}-${y}`}
              x={x}
              y={y}
              width={1}
              height={1}
              fill="currentColor"
            />
          ) : null,
        ),
      )}
    </svg>
  );
}