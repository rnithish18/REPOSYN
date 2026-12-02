import * as vscode from "vscode";
import { ReposynClient, summarizeActiveFile } from "./api";

export function activate(context: vscode.ExtensionContext): void {
  const output = vscode.window.createOutputChannel("REPOSYN");

  const getClient = async (): Promise<ReposynClient> => {
    const config = vscode.workspace.getConfiguration("reposyn");
    const backendUrl = config.get<string>("backendUrl", "http://localhost:8000/api/v1");
    const token = await context.secrets.get("reposyn.authToken");
    return new ReposynClient(backendUrl, token);
  };

  const checkConnection = vscode.commands.registerCommand(
    "reposyn.checkConnection",
    async () => {
      try {
        const client = await getClient();
        const health = await client.checkHealth();
        vscode.window.showInformationMessage(
          `REPOSYN backend is ${health.status} (${health.project}).`
        );
      } catch (err) {
        const message = err instanceof Error ? err.message : "Unknown error";
        vscode.window.showErrorMessage(
          `Unable to reach REPOSYN backend: ${message}`
        );
      }
    }
  );

  const analyzeCurrentFile = vscode.commands.registerCommand(
    "reposyn.analyzeCurrentFile",
    async () => {
      const editor = vscode.window.activeTextEditor;
      if (!editor) {
        vscode.window.showWarningMessage(
          "Open a Python or JavaScript/TypeScript file to analyze with REPOSYN."
        );
        return;
      }
      const summary = summarizeActiveFile(
        editor.document.fileName,
        editor.document.getText()
      );
      output.appendLine(
        `[REPOSYN] Active file: ${summary.fileName} (${summary.languageHint}, ${summary.lineCount} lines)`
      );
      vscode.window.showInformationMessage(
        `REPOSYN ready for ${summary.fileName} (${summary.languageHint}, ${summary.lineCount} lines).`
      );
    }
  );

  const deferredCommands = [
    "reposyn.explainSelectedCode",
    "reposyn.findPotentialBugs",
    "reposyn.generateUnitTests",
    "reposyn.reviewCurrentFile",
    "reposyn.analyzeWorkspace",
  ].map((cmd) =>
    vscode.commands.registerCommand(cmd, async () => {
      vscode.window.showInformationMessage(
        `Command ${cmd} is registered and will connect to REPOSYN analysis endpoints in Phase 7.`
      );
    })
  );

  context.subscriptions.push(
    output,
    checkConnection,
    analyzeCurrentFile,
    ...deferredCommands
  );
}

export function deactivate(): void {}
