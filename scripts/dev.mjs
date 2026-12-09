import { spawn } from "node:child_process";
import fs from "node:fs";
import net from "node:net";
import { createRequire } from "node:module";
import path from "node:path";

const require = createRequire(import.meta.url);
const nextBin = require.resolve("next/dist/bin/next");

const winPy = path.join("backend", ".venv", "Scripts", "python.exe");
const unixPy = path.join("backend", ".venv", "bin", "python");
const pythonBin = fs.existsSync(winPy)
  ? winPy
  : fs.existsSync(unixPy)
    ? unixPy
    : null;

function isPortOpen(port) {
  return new Promise((resolve) => {
    const socket = net.createConnection({ host: "127.0.0.1", port });
    socket.once("connect", () => {
      socket.destroy();
      resolve(true);
    });
    socket.once("error", () => resolve(false));
  });
}

const children = [];

if (pythonBin && !(await isPortOpen(8000))) {
  console.log("[dev] Menyalakan backend FastAPI di port 8000...");
  children.push(
    spawn(
      pythonBin,
      ["-m", "uvicorn", "backend.main:app", "--reload", "--port", "8000"],
      { stdio: "inherit" },
    ),
  );
} else if (!pythonBin) {
  console.warn(
    "[dev] backend/.venv belum ada; backend tidak dinyalakan otomatis.",
  );
}

const frontend = spawn(process.execPath, [nextBin, "dev"], {
  stdio: "inherit",
});
children.push(frontend);

const shutdown = () => {
  for (const child of children) {
    if (!child.killed) child.kill();
  }
  process.exit(0);
};

process.on("SIGINT", shutdown);
process.on("SIGTERM", shutdown);
frontend.on("exit", (code) => {
  for (const child of children) {
    if (child !== frontend && !child.killed) child.kill();
  }
  process.exit(code ?? 0);
});
