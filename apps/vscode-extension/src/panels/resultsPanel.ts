import * as vscode from "vscode";
import type { VSCodeFinding, VSCodeTestItem } from "../api";

function escapeHtml(raw: string): string {
  return raw
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function renderShell(title: string, subtitle: string, bodyHtml: string): string {
  return `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline';" />
<style>
  body { background:#090b0d; color:#f4f6f7; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; padding:20px; line-height:1.5; }
  .header { border-bottom:1px solid #222933; padding-bottom:14px; margin-bottom:18px; }
  .brand { font-weight:800; letter-spacing:1px; font-size:13px; color:#c7ff35; }
  h1 { margin:6px 0 4px; font-size:20px; color:#ffffff; }
  .sub { font-size:12px; color:#aab2b9; }
  .card { background:#0f1318; border:1px solid #222933; border-radius:10px; padding:14px; margin-bottom:12px; }
  .badge { display:inline-block; padding:2px 8px; border-radius:4px; font-size:11px; font-family: monospace; text-transform:uppercase; margin-right:6px; border:1px solid #323c4a; }
  .high { color:#ff7a18; border-color:#ff7a18; }
  .medium { color:#fbbf24; border-color:#fbbf24; }
  .low { color:#c7ff35; border-color:#c7ff35; }
  pre { background:#06080a; border:1px solid #222933; padding:10px; border-radius:6px; overflow-x:auto; font-size:12px; color:#e2e8f0; }
  .rec { color:#c7ff35; font-size:12px; margin-top:8px; }
</style>
</head>
<body>
  <div class="header">
    <div class="brand">REPOSYN • REPOSITORY INTELLIGENCE REWIRED</div>
    <h1>${escapeHtml(title)}</h1>
    <div class="sub">${escapeHtml(subtitle)}</div>
  </div>
  ${bodyHtml}
</body>
</html>`;
}

export function showFindingsPanel(
  title: string,
  subtitle: string,
  findings: VSCodeFinding[]
): void {
  const panel = vscode.window.createWebviewPanel(
    "reposynResults",
    `REPOSYN: ${title}`,
    vscode.ViewColumn.Beside,
    { enableScripts: false }
  );

  const cards =
    findings.length === 0
      ? `<div class="card">No findings detected for this target.</div>`
      : findings
          .map((f) => {
            const sevClass =
              f.severity === "critical" || f.severity === "high"
                ? "high"
                : f.severity === "medium"
                ? "medium"
                : "low";
            const loc = f.line_start ? `${f.file_path}:${f.line_start}` : f.file_path;
            return `<div class="card">
              <div>
                <span class="badge ${sevClass}">${escapeHtml(f.severity)}</span>
                <span class="badge">${escapeHtml(f.scanner_source)}</span>
                <span class="sub">${escapeHtml(loc)}</span>
              </div>
              <h3>${escapeHtml(f.title)}</h3>
              <p class="sub">${escapeHtml(f.description)}</p>
              ${f.evidence ? `<pre>${escapeHtml(f.evidence)}</pre>` : ""}
              ${
                f.recommendation
                  ? `<div class="rec"><strong>Recommendation:</strong> ${escapeHtml(f.recommendation)}</div>`
                  : ""
              }
            </div>`;
          })
          .join("");

  panel.webview.html = renderShell(title, subtitle, cards);
}

export function showExplanationPanel(
  filePath: string,
  providerUsed: string,
  explanation: string
): void {
  const panel = vscode.window.createWebviewPanel(
    "reposynExplain",
    "REPOSYN: Code Explanation",
    vscode.ViewColumn.Beside,
    { enableScripts: false }
  );
  const body = `<div class="card"><pre style="white-space:pre-wrap">${escapeHtml(explanation)}</pre></div>`;
  panel.webview.html = renderShell(
    `Explanation — ${filePath}`,
    `Provider: ${providerUsed}`,
    body
  );
}

export function showGeneratedTestsPanel(
  filePath: string,
  tests: VSCodeTestItem[]
): void {
  const panel = vscode.window.createWebviewPanel(
    "reposynTests",
    "REPOSYN: Generated Unit Tests",
    vscode.ViewColumn.Beside,
    { enableScripts: false }
  );
  const cards =
    tests.length === 0
      ? `<div class="card">No testable Python or JavaScript functions were found in ${escapeHtml(filePath)}.</div>`
      : tests
          .map(
            (t) => `<div class="card">
              <div>
                <span class="badge low">${escapeHtml(t.framework)}</span>
                <span class="badge">${escapeHtml(t.validation_status)}</span>
              </div>
              <h3>${escapeHtml(t.function_name)}</h3>
              ${
                t.edge_cases.length
                  ? `<p class="sub">Edge cases: ${escapeHtml(t.edge_cases.join(" • "))}</p>`
                  : ""
              }
              <pre>${escapeHtml(t.test_code)}</pre>
            </div>`
          )
          .join("");
  panel.webview.html = renderShell("Generated Unit Tests", filePath, cards);
}
