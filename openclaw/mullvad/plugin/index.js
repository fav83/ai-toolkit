import { createConnection } from "node:net";

const country = { type: "string", description: "Country code or name from vpn_countries" };
const city = { type: "string", description: "Exact city from vpn_cities" };
const server = { type: "string", description: "Exact hostname from vpn_servers" };

const tools = [
  ["vpn_status", "Verify the shared mullvad browser exit before VPN browsing. Only browser profile mullvad uses it. Never retry VPN-only work with web_fetch or a direct browser."],
  ["vpn_countries", "List Mullvad country codes, names and server counts."],
  ["vpn_cities", "List available Mullvad cities in one country.", { country }, ["country"]],
  ["vpn_servers", "List Mullvad servers in a country, optionally filtered by city.", { country, city }, ["country"]],
  ["vpn_connect", "Change the shared exit for all mullvad tabs only when requested. Supply country with optional city, or server alone. Wait for verification before browsing with profile mullvad. Never fall back to a direct connection.", { country, city, server }],
];

export function request(action, params, path = "/run/scout-vpn.sock") {
  return new Promise((resolve, reject) => {
    const socket = createConnection(path);
    let reply = "";
    socket.setEncoding("utf8");
    socket.setTimeout(310000, () => socket.destroy(new Error("VPN request timed out. Check vpn_status.")));
    socket.on("error", reject);
    socket.on("connect", () => socket.write(JSON.stringify({ action, params }) + "\n"));
    socket.on("data", chunk => {
      reply += chunk;
      if (reply.length > 65536) socket.destroy(new Error("Unexpected VPN response size."));
    });
    socket.on("end", () => {
      try {
        const result = JSON.parse(reply);
        if (typeof result.text !== "string" || typeof result.ok !== "boolean") throw new Error();
        resolve(result);
      } catch {
        reject(new Error("Invalid VPN service response."));
      }
    });
  });
}

export default {
  id: "mullvad",
  name: "Mullvad Browser VPN",
  register(api) {
    for (const [name, description, properties = {}, required = []] of tools) {
      api.registerTool(ctx => {
        if (ctx.agentId !== "main") return null;
        return {
          name,
          description,
          parameters: { type: "object", properties, required, additionalProperties: false },
          async execute(_id, params) {
            const details = await request(name, params);
            return { content: [{ type: "text", text: details.text }], details, isError: !details.ok };
          },
        };
      }, { names: [name], optional: true });
    }
  },
};
