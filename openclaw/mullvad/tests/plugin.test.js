import assert from "node:assert/strict";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";
import plugin, { request } from "../plugin/index.js";

test("only the main agent receives the five optional tools", async () => {
  const manifest = JSON.parse(await readFile(new URL("../plugin/openclaw.plugin.json", import.meta.url)));
  const names = [];
  plugin.register({
    registerTool(factory, opts) {
      assert.equal(factory({ agentId: "other" }), null);
      const tool = factory({ agentId: "main" });
      assert.deepEqual(opts, { names: [tool.name], optional: true });
      assert.equal(tool.parameters.additionalProperties, false);
      names.push(tool.name);
    },
  });
  assert.deepEqual(names, manifest.contracts.tools);
});

test("the client sends one structured command and checks its reply", async t => {
  const dir = await mkdtemp(join(tmpdir(), "mullvad-test-"));
  const path = join(dir, "control.sock");
  const server = createServer(socket => {
    socket.once("data", data => {
      const { action, params } = JSON.parse(data);
      assert.deepEqual(params, {});
      socket.end(action === "vpn_status" ? '{"ok":true,"text":"verified"}\n' : "bad response");
    });
  });
  t.after(async () => {
    server.close();
    await rm(dir, { recursive: true, force: true });
  });
  await new Promise(resolve => server.listen(path, resolve));
  assert.deepEqual(await request("vpn_status", {}, path), { ok: true, text: "verified" });
  await assert.rejects(request("vpn_countries", {}, path), /Invalid VPN service response/);
});
