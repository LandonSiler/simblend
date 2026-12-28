// SPDX-License-Identifier: GPL-3.0-or-later
// The server inside the extension for Claude Desktop. It passes what Claude asks for on to the Blender that is open.
// Claude Desktop starts it with its own Node.js, so nothing else has to be installed.
"use strict";
const fs = require("fs"), net = require("net"), os = require("os"), path = require("path"), readline = require("readline");

const NEW = "2026-07-28", OLD = ["2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"], PRE = "io.modelcontextprotocol/";
const HOME = process.env.FLOW_NETWORK_HOME || path.join(os.homedir(), ".flow_network");
const CLOSED = "Blender can't be reached. It has to be open, with Allow AI Apps on This Computer turned on in the Extensions tab of Flow Network, under Flow Assistant.";
let open = 0, over = false;

// What the installed add-on offers now. The copy in the extension serves until Blender was started once.
function told() {
  for (const file of [path.join(HOME, "tools.json"), path.join(__dirname, "tools.json")]) {
    try { return JSON.parse(fs.readFileSync(file, "utf8")); } catch (err) { /* the next one */ }
  }
  return { version: "0", guide: "", tools: [] };
}

function send(row) { process.stdout.write(JSON.stringify({ jsonrpc: "2.0", ...row }) + "\n"); }

function ask(tool, input) {
  return new Promise((done) => {
    let door, heard = "", line;
    const end = (text, bad) => { if (line) line.destroy(); done([text, bad]); };
    try { door = JSON.parse(fs.readFileSync(path.join(HOME, "door.json"), "utf8")); } catch (err) { return end(CLOSED, true); }
    line = net.connect({ host: "127.0.0.1", port: door.port });
    line.setEncoding("utf8");
    line.setTimeout(600000, () => end("Blender took too long", true));
    line.on("connect", () => line.write(JSON.stringify({ word: door.word, tool, input }) + "\n"));
    line.on("data", (part) => {
      heard += part;
      if (heard.endsWith("\n")) {
        try { const row = JSON.parse(heard); end(row.text, row.bad); } catch (err) { end(CLOSED, true); }
      }
    });
    line.on("error", () => end(CLOSED, true));
    line.on("close", () => end(CLOSED, true));
  });
}

async function answer(row) {
  if (row === null || typeof row !== "object" || Array.isArray(row)) return send({ id: null, error: { code: -32600, message: "Invalid Request" } });
  const { id, method } = row, params = row.params || {};
  if (id === undefined || id === null) return;      // a notice, which gets no answer
  const version = (params._meta || {})[PRE + "protocolVersion"], modern = version !== undefined, now = told();
  const self = { name: "flow-network", title: "Flow Network in Blender", version: now.version };
  const result = (values, more) => send({ id, result: modern ? { resultType: "complete", ...values, ...more, _meta: { [PRE + "serverInfo"]: self } } : values });
  const fault = (code, message, data) => send({ id, error: { code, message, ...(data && { data }) } });
  if (modern && version !== NEW) return fault(-32022, "Unsupported protocol version", { supported: [NEW, ...OLD], requested: version });
  if (method === "initialize") {
    return result({ protocolVersion: OLD.includes(params.protocolVersion) ? params.protocolVersion : OLD[0], capabilities: { tools: {} }, serverInfo: self, instructions: now.guide });
  }
  if (method === "server/discover" && modern) {
    return result({ supportedVersions: [NEW, ...OLD], capabilities: { tools: {} }, instructions: now.guide }, { ttlMs: 3600000, cacheScope: "private" });
  }
  if (method === "ping") return result({});
  if (method === "tools/list") return result({ tools: now.tools }, { ttlMs: 3600000, cacheScope: "private" });
  if (method === "tools/call") {
    if (!now.tools.some((tool) => tool.name === params.name)) return fault(-32602, `Unknown tool: ${params.name}`);
    const [text, isError] = await ask(params.name, params.arguments || {});
    return result({ content: [{ type: "text", text }], isError });
  }
  return fault(-32601, `Method not found: ${method}`);
}

const leave = () => { if (over && !open) process.stdout.write("", () => process.exit(0)); };
const lines = readline.createInterface({ input: process.stdin });
lines.on("line", async (line) => {
  if (!line.trim()) return;
  let row;
  try { row = JSON.parse(line); } catch (err) { return send({ id: null, error: { code: -32700, message: "Parse error" } }); }
  open += 1;
  for (const one of Array.isArray(row) ? row : [row]) await answer(one);
  open -= 1;
  leave();
});
lines.on("close", () => { over = true; leave(); setTimeout(() => process.exit(0), 5000).unref(); });
