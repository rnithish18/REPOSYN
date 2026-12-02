import * as path from "path";
import * as vscode from "vscode";
import {
  ReposynApiError,
  ReposynClient,
  VSCodeFinding,
  filterWorkspaceCandidatePaths,
  mapFindingsToDiagnosticDescriptors,
  summarizeActiveFile,
} from "./api";
import {
  showExplanationPanel,
  showFindingsPanel,
  showGeneratedTestsPanel,
} from "./panels/resultsPanel";

const TOKEN_SECRET_KEY = "reposyn.authToken";

export function activate(context: vscode.ExtensionContext): void {
  const output = vscode.window.createOutputChannel("REPOSYN");
  const diagnostics = vscode.languages.createDiagnosticCollection("reposyn");

  const getBackendUrl = (): string => {
    const config = vscode.workspace.getConfiguration("reposyn");
    return config.get<string>("backendUrl", "http://localhost:8000/api/v1");
  };

  const getClient = async (requireAuth = true): Promise<ReposynClient | undefined> => {
    const backendUrl = getBackendUrl();
    const token = await context.secrets.get(TOKEN_SECRET_KEY);
    if (requireAuth && !token) {
      const choice = await vscode.window.showInformationMessage(
        "Sign in to REPOSYN to run repository analysis.",
        "Sign In"
      );
      if (choice === "Sign In") {
        await vscode.commands.executeCommand("reposyn.signIn");
        const updatedToken = await context.secrets.get(TOKEN_SECRET_KEY);
        if (updatedToken) {
          return new ReposynClient(backendUrl, updatedToken);
        }
      }
      return undefined;
    }
    return new ReposynClient(backendUrl, token);
  };

  const publishFileDiagnostics = (uri: vscode.Uri, findings: VSCodeFinding[]): void => {
    const descriptors = mapFindingsToDiagnosticDescriptors(findings);
    const items = descriptors.map((d) => {
      const range = new vscode.Range(
        d.startLineZeroBased,
        0,
        d.endLineZeroBased,
        200
      );
      const sev =
        d.severity === "error"
          ? vscode.DiagnosticSeverity.Error
          : d.severity === "warning"
          ? vscode.DiagnosticSeverity.Warning
          : vscode.DiagnosticSeverity.Information;
      const diag = new vscode.Diagnostic(range, d.message, sev);
      diag.source = "REPOSYN";
      diag.code = d.code;
      return diag;
    });
    diagnostics.set(uri, items);
  };

  const getRelativePath = (doc: vscode.TextDocument): string => {
    const wsFolder = vscode.workspace.getWorkspaceFolder(doc.uri);
    if (wsFolder) {
      return path.relative(wsFolder.uri.fsPath, doc.uri.fsPath).replace(/\\/g, "/");
    }
    return path.basename(doc.fileName);
  };

  const handleApiError = (err: unknown): void => {
    if (err instanceof ReposynApiError && err.statusCode === 401) {
      context.secrets.delete(TOKEN_SECRET_KEY);
      vscode.window.showErrorMessage(
        "Your REPOSYN session expired. Run 'REPOSYN: Sign In' to authenticate again."
      );
      return;
    }
    const message = err instanceof Error ? err.message : "Unknown backend error";
    output.appendLine(`[REPOSYN ERROR] ${message}`);
    vscode.window.showErrorMessage(`REPOSYN: ${message}`);
  };

  const signIn = vscode.commands.registerCommand("reposyn.signIn", async () => {
    const email = await vscode.window.showInputBox({
      prompt: "Enter your REPOSYN account email",
      ignoreFocusOut: true,
    });
    if (!email) return;

    const password = await vscode.window.showInputBox({
      prompt: "Enter your REPOSYN account password",
      password: true,
      ignoreFocusOut: true,
    });
    if (!password) return;

    try {
      const client = new ReposynClient(getBackendUrl());
      const res = await client.login(email.trim(), password);
      await context.secrets.store(TOKEN_SECRET_KEY, res.access_token);
      vscode.window.showInformationMessage(`Signed in to REPOSYN as ${res.user.email}.`);
    } catch (err) {
      handleApiError(err);
    }
  });

  const signOut = vscode.commands.registerCommand("reposyn.signOut", async () => {
    await context.secrets.delete(TOKEN_SECRET_KEY);
    diagnostics.clear();
    vscode.window.showInformationMessage("Signed out of REPOSYN.");
  });

  const checkConnection = vscode.commands.registerCommand(
    "reposyn.checkConnection",
    async () => {
      try {
        const client = new ReposynClient(getBackendUrl());
        const health = await client.checkHealth();
        vscode.window.showInformationMessage(
          `REPOSYN backend is ${health.status} (${health.project}).`
        );
      } catch (err) {
        handleApiError(err);
      }
    }
  );

  const runActiveFileCommand = async (
    title: string,
    fn: (
      client: ReposynClient,
      doc: vscode.TextDocument,
      relPath: string
    ) => Promise<void>
  ): Promise<void> => {
    const editor = vscode.window.activeTextEditor;
    if (!editor) {
      vscode.window.showWarningMessage("Open a source file first to run REPOSYN.");
      return;
    }
    const client = await getClient(true);
    if (!client) return;

    const doc = editor.document;
    const relPath = getRelativePath(doc);
    await vscode.window.withProgress(
      {
        location: vscode.ProgressLocation.Notification,
        title: `REPOSYN: ${title}`,
      },
      async () => {
        try {
          await fn(client, doc, relPath);
        } catch (err) {
          handleApiError(err);
        }
      }
    );
  };

  const analyzeCurrentFile = vscode.commands.registerCommand(
    "reposyn.analyzeCurrentFile",
    () =>
      runActiveFileCommand("Analyzing Current File", async (client, doc, relPath) => {
        const summary = summarizeActiveFile(doc.fileName, doc.getText());
        output.appendLine(`[REPOSYN] Analyzing ${summary.fileName} (${summary.languageHint})`);
        const result = await client.analyzeFile({
          file_path: relPath,
          language: summary.languageHint !== "other" ? summary.languageHint : undefined,
          content: doc.getText(),
        });
        publishFileDiagnostics(doc.uri, result.findings);
        showFindingsPanel("File Analysis", result.summary, result.findings);
      })
  );

  const findPotentialBugs = vscode.commands.registerCommand(
    "reposyn.findPotentialBugs",
    () =>
      runActiveFileCommand("Finding Potential Bugs", async (client, doc, relPath) => {
        const summary = summarizeActiveFile(doc.fileName, doc.getText());
        const result = await client.findBugs({
          file_path: relPath,
          language: summary.languageHint !== "other" ? summary.languageHint : undefined,
          content: doc.getText(),
        });
        publishFileDiagnostics(doc.uri, result.findings);
        showFindingsPanel("Potential Bugs & Safety", result.summary, result.findings);
      })
  );

  const reviewCurrentFile = vscode.commands.registerCommand(
    "reposyn.reviewCurrentFile",
    () =>
      runActiveFileCommand("Reviewing Current File", async (client, doc, relPath) => {
        const summary = summarizeActiveFile(doc.fileName, doc.getText());
        const result = await client.reviewFile({
          file_path: relPath,
          language: summary.languageHint !== "other" ? summary.languageHint : undefined,
          content: doc.getText(),
        });
        publishFileDiagnostics(doc.uri, result.findings);
        showFindingsPanel("Code Review", result.summary, result.findings);
      })
  );

  const explainSelectedCode = vscode.commands.registerCommand(
    "reposyn.explainSelectedCode",
    () =>
      runActiveFileCommand("Explaining Code", async (client, doc, relPath) => {
        const editor = vscode.window.activeTextEditor;
        const sel = editor && !editor.selection.isEmpty ? doc.getText(editor.selection) : undefined;
        const summary = summarizeActiveFile(doc.fileName, doc.getText());
        const res = await client.explainCode({
          file_path: relPath,
          language: summary.languageHint !== "other" ? summary.languageHint : undefined,
          content: doc.getText(),
          selection: sel,
        });
        showExplanationPanel(res.file_path, res.provider_used, res.explanation);
      })
  );

  const generateUnitTests = vscode.commands.registerCommand(
    "reposyn.generateUnitTests",
    () =>
      runActiveFileCommand("Generating Unit Tests", async (client, doc, relPath) => {
        const summary = summarizeActiveFile(doc.fileName, doc.getText());
        const res = await client.generateTests({
          file_path: relPath,
          language: summary.languageHint !== "other" ? summary.languageHint : undefined,
          content: doc.getText(),
        });
        showGeneratedTestsPanel(res.file_path, res.tests);
      })
  );

  const analyzeWorkspace = vscode.commands.registerCommand(
    "reposyn.analyzeWorkspace",
    async () => {
      const folders = vscode.workspace.workspaceFolders;
      if (!folders || folders.length === 0) {
        vscode.window.showWarningMessage("Open a workspace folder before running REPOSYN workspace analysis.");
        return;
      }
      const client = await getClient(true);
      if (!client) return;

      const rootFolder = folders[0];
      const maxFiles = vscode.workspace
        .getConfiguration("reposyn")
        .get<number>("maxWorkspaceFiles", 100);

      const uris = await vscode.workspace.findFiles(
        "**/*",
        "{**/node_modules/**,**/.git/**,**/.venv/**,**/venv/**,**/__pycache__/**,**/dist/**,**/build/**}"
      );
      const relCandidates = uris.map((u) =>
        path.relative(rootFolder.uri.fsPath, u.fsPath).replace(/\\/g, "/")
      );
      const filteredPaths = filterWorkspaceCandidatePaths(relCandidates, maxFiles);

      if (filteredPaths.length === 0) {
        vscode.window.showInformationMessage("No supported Python/JS/TS or config files found in this workspace.");
        return;
      }

      // Mandatory explicit user consent before uploading workspace context
      const consent = await vscode.window.showWarningMessage(
        `REPOSYN will upload ${filteredPaths.length} filtered source file(s) from "${rootFolder.name}" to ${getBackendUrl()} for parsing and five-agent analysis. Secret files (.env, keys) and dependencies are excluded.`,
        { modal: true },
        "Upload & Analyze"
      );
      if (consent !== "Upload & Analyze") {
        return;
      }

      await vscode.window.withProgress(
        {
          location: vscode.ProgressLocation.Notification,
          title: "REPOSYN: Analyzing Workspace",
        },
        async () => {
          try {
            const payloadFiles: Array<{ file_path: string; content: string }> = [];
            for (const rel of filteredPaths) {
              const fileUri = vscode.Uri.file(path.join(rootFolder.uri.fsPath, rel));
              const raw = await vscode.workspace.fs.readFile(fileUri);
              if (raw.byteLength > 200_000) continue;
              payloadFiles.push({
                file_path: rel,
                content: Buffer.from(raw).toString("utf-8"),
              });
            }

            const started = await client.analyzeWorkspace({
              workspace_name: rootFolder.name,
              consent_confirmed: true,
              files: payloadFiles,
            });

            let status = await client.getAnalysisJob(started.job_id);
            for (let i = 0; i < 45 && (status.status === "queued" || status.status === "running"); i++) {
              await new Promise((r) => setTimeout(r, 1000));
              status = await client.getAnalysisJob(started.job_id);
            }

            const findingsRes = await client.getJobFindings(started.job_id);
            diagnostics.clear();
            const byFile = new Map<string, VSCodeFinding[]>();
            for (const f of findingsRes.items) {
              const list = byFile.get(f.file_path) ?? [];
              list.push(f);
              byFile.set(f.file_path, list);
            }
            for (const [rel, list] of byFile.entries()) {
              publishFileDiagnostics(
                vscode.Uri.file(path.join(rootFolder.uri.fsPath, rel)),
                list
              );
            }

            showFindingsPanel(
              `Workspace Analysis — ${rootFolder.name}`,
              `Status: ${status.status} • ${started.files_indexed} files indexed • ${findingsRes.total} findings`,
              findingsRes.items
            );
          } catch (err) {
            handleApiError(err);
          }
        }
      );
    }
  );

  context.subscriptions.push(
    output,
    diagnostics,
    signIn,
    signOut,
    checkConnection,
    analyzeCurrentFile,
    findPotentialBugs,
    reviewCurrentFile,
    explainSelectedCode,
    generateUnitTests,
    analyzeWorkspace
  );
}

export function deactivate(): void {}
