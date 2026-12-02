import test from "node:test";
import assert from "node:assert/strict";
import {
  ReposynApiError,
  ReposynClient,
  filterWorkspaceCandidatePaths,
  mapFindingsToDiagnosticDescriptors,
  summarizeActiveFile,
} from "../src/api";

test("summarizeActiveFile detects python and javascript", () => {
  const py = summarizeActiveFile("src/handler.py", "def run():\n    return 1\n");
  assert.equal(py.fileName, "handler.py");
  assert.equal(py.languageHint, "python");
  assert.equal(py.lineCount, 3);

  const js = summarizeActiveFile("web/index.js", "export const x = 1;");
  assert.equal(js.languageHint, "javascript");
});

test("filterWorkspaceCandidatePaths excludes secrets, node_modules, venv, and respects limit", () => {
  const candidates = [
    ".env",
    ".env.production",
    "secrets/id.pem",
    "node_modules/pkg/index.js",
    ".venv/lib/site.py",
    "src/app.py",
    "web/app.js",
    "assets/cover.png",
    "src/extra.ts",
  ];
  const filtered = filterWorkspaceCandidatePaths(candidates, 2);
  assert.deepEqual(filtered, ["src/app.py", "web/app.js"]);
});

test("mapFindingsToDiagnosticDescriptors converts 1-based lines and severities", () => {
  const mapped = mapFindingsToDiagnosticDescriptors([
    {
      title: "Shell injection risk",
      severity: "high",
      type: "security",
      category: "command_injection",
      description: "Avoid shell=True",
      file_path: "app/run.py",
      line_start: 10,
      line_end: 12,
      evidence: "subprocess.run(cmd, shell=True)",
      recommendation: "Use shell=False",
      scanner_source: "bandit",
      rule_id: "B602",
    },
  ]);
  assert.equal(mapped.length, 1);
  assert.equal(mapped[0].startLineZeroBased, 9);
  assert.equal(mapped[0].endLineZeroBased, 11);
  assert.equal(mapped[0].severity, "error");
  assert.equal(mapped[0].code, "B602");
});

test("ReposynClient sends bearer token and maps API errors cleanly", async () => {
  const originalFetch = globalThis.fetch;
  let capturedAuth = "";
  let capturedBody = "";

  globalThis.fetch = (async (_input: string | URL | Request, init?: RequestInit) => {
    const headers = (init?.headers ?? {}) as Record<string, string>;
    capturedAuth = headers.Authorization ?? "";
    capturedBody = String(init?.body ?? "");
    return new Response(
      JSON.stringify({
        file_path: "app.py",
        language: "python",
        findings: [],
        summary: "ok",
        provider_used: "deterministic_only",
      }),
      { status: 200, headers: { "Content-Type": "application/json" } }
    );
  }) as typeof fetch;

  try {
    const client = new ReposynClient("http://localhost:8000/api/v1/", "jwt-123");
    const res = await client.analyzeFile({
      file_path: "app.py",
      language: "python",
      content: "x = 1",
    });
    assert.equal(capturedAuth, "Bearer jwt-123");
    assert.ok(capturedBody.includes("app.py"));
    assert.equal(res.summary, "ok");

    globalThis.fetch = (async () =>
      new Response(
        JSON.stringify({ error: { code: "AUTH_REQUIRED", message: "Please sign in" } }),
        { status: 401 }
      )) as typeof fetch;

    await assert.rejects(
      () => client.checkHealth(),
      (err: unknown) => err instanceof ReposynApiError && err.statusCode === 401
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});
