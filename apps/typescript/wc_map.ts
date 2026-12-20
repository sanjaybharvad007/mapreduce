// Word count, map, in TypeScript (run by Node). A word is a run of ASCII letters and digits, lower-cased.
// The input is decoded as Latin-1 so that every byte is one character and nothing is replaced.
import { readFileSync, writeSync } from "node:fs";

const text: string = readFileSync(0).toString("latin1");
const words: string[] = text.match(/[A-Za-z0-9]+/g) ?? [];
const chunk: string[] = [];
for (const word of words) {
  chunk.push(word.toLowerCase() + "\t1\n");
  if (chunk.length === 8192) {
    writeSync(1, Buffer.from(chunk.join(""), "latin1"));
    chunk.length = 0;
  }
}
writeSync(1, Buffer.from(chunk.join(""), "latin1"));
