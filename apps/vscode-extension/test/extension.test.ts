import test from "node:test";
import assert from "node:assert/strict";
import { summarizeActiveFile } from "../src/api";

test("summarizeActiveFile detects python language and counts lines", () => {
  const result = summarizeActiveFile("src/handler.py", "def run():\n    return 1\n");
  assert.equal(result.fileName, "handler.py");
  assert.equal(result.languageHint, "python");
  assert.equal(result.lineCount, 3);
});

test("summarizeActiveFile detects javascript files", () => {
  const result = summarizeActiveFile("web/index.js", "export const x = 1;");
  assert.equal(result.languageHint, "javascript");
  assert.equal(result.lineCount, 1);
});
