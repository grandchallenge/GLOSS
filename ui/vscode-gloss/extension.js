"use strict";
const fs = require("fs");
const path = require("path");
const { execFile } = require("child_process");

/**
 * Activate GLOSS VS Code / Lean 4 Infoview companion extension (`docs/10`, `WP10`).
 * Always works offline via `python -m gloss.cli --no-network` when learned rendering is unavailable.
 */
function activate(context) {
  let vscode;
  try {
    vscode = require("vscode");
  } catch (_err) {
    return;
  }

  const openInspector = vscode.commands.registerCommand("gloss.openInspector", () => {
    const panel = vscode.window.createWebviewPanel(
      "glossInspector",
      "GLOSS Semantic & Proof Inspector",
      vscode.ViewColumn.Beside,
      { enableScripts: true }
    );
    const htmlPath = path.resolve(__dirname, "..", "inspector.html");
    panel.webview.html = fs.readFileSync(htmlPath, "utf8");
  });

  const renderOffline = vscode.commands.registerCommand("gloss.renderCanonicalOffline", () => {
    const editor = vscode.window.activeTextEditor;
    if (!editor) {
      return;
    }
    const filePath = editor.document.uri.fsPath;
    const wordRange = editor.document.getWordRangeAtPosition(editor.selection.active);
    const declName = wordRange ? editor.document.getText(wordRange) : "";
    if (!declName) {
      vscode.window.showWarningMessage("GLOSS: Place cursor on a Lean declaration identifier.");
      return;
    }
    execFile(
      "python",
      ["-m", "gloss.cli", "--no-network", "extract", "--file", filePath, "--declaration", declName],
      { timeout: 30000 },
      (err, stdout, stderr) => {
        if (err) {
          vscode.window.showErrorMessage(`GLOSS offline extraction failed: ${stderr || err.message}`);
          return;
        }
        vscode.window.showInformationMessage(`GLOSS extracted SemanticIR for ${declName} (${stdout.length} bytes).`);
      }
    );
  });

  const traceSteps = vscode.commands.registerCommand("gloss.traceProofSteps", () => {
    const editor = vscode.window.activeTextEditor;
    if (!editor) {
      return;
    }
    const filePath = editor.document.uri.fsPath;
    execFile(
      "python",
      ["-m", "gloss.cli", "--no-network", "trace", "--file", filePath],
      { timeout: 30000 },
      (err, stdout, stderr) => {
        if (err) {
          vscode.window.showErrorMessage(`GLOSS proof narration failed: ${stderr || err.message}`);
          return;
        }
        vscode.window.showInformationMessage(`GLOSS synchronized proof trace (${stdout.length} bytes).`);
      }
    );
  });

  context.subscriptions.push(openInspector, renderOffline, traceSteps);
}

function deactivate() {}

module.exports = { activate, deactivate };
