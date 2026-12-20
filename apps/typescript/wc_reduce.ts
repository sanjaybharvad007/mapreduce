// Word count, reduce and combine, in TypeScript.
import { readFileSync, writeSync } from "node:fs";

const lines: string[] = readFileSync(0).toString("latin1").split("\n");
const out: string[] = [];
let current: string | null = null;
let total = 0;
for (const line of lines) {
  if (line === "") continue;
  const tab: number = line.indexOf("\t");
  const key: string = tab < 0 ? line : line.slice(0, tab);
  if (key !== current) {
    if (current !== null) out.push(current + "\t" + total + "\n");
    current = key;
    total = 0;
  }
  total += tab < 0 ? 0 : Number(line.slice(tab + 1));
}
if (current !== null) out.push(current + "\t" + total + "\n");
writeSync(1, Buffer.from(out.join(""), "latin1"));
