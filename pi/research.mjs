// One bounded Pi turn per process. No coding-agent extensions, shell or network providers.
import { Agent } from "@earendil-works/pi-agent-core";
import { createAssistantMessageEventStream } from "@earendil-works/pi-ai";
import { createInterface } from "node:readline";
const input = createInterface({ input: process.stdin, crlfDelay: Infinity });
const iter = input[Symbol.asyncIterator]();
const send = (data) => process.stdout.write(JSON.stringify(data) + "\n");
async function receive() {
  const { value, done } = await iter.next();
  if (done || value.length > 16000) throw Error("invalid bridge");
  return JSON.parse(value);
}
const { question, registry } = await receive();
const tools = Object.entries(registry).map(([name, [label, description]]) => ({
  name,
  label,
  description,
  parameters: { type: "object", properties: {}, additionalProperties: false },
  async execute() {
    send({ kind: "execute", name });
    const { data, terminate } = await receive();
    return {
      content: [{ type: "text", text: JSON.stringify(data) }],
      details: data,
      terminate,
    };
  },
}));
let turns = 0;
const trace = [];
const model = {
  id: "qwen-local",
  name: "Qwen",
  provider: "local",
  api: "tickerlight",
  input: ["text"],
  reasoning: false,
  contextWindow: 3072,
  maxTokens: 18,
  cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 },
};
const agent = new Agent({
  initialState: {
    model,
    tools,
    systemPrompt: "Choose read-only evidence and a chart for the question.",
  },
  toolExecution: "sequential",
  // Adapt the in-process llama.cpp grammar sampler to Pi's provider interface.
  async streamFn(model, ctx) {
    if (++turns > 4) throw Error("budget");
    const observations = ctx.messages
      .filter((m) => m.role === "toolResult")
      .map((m) => [m.toolName, JSON.parse(m.content[0].text)]);
    send({ kind: "infer", observations });
    const { name } = await receive();
    if (!Object.hasOwn(registry, name)) throw Error("unknown tool");
    const out = createAssistantMessageEventStream();
    const message = {
      role: "assistant",
      api: model.api,
      provider: model.provider,
      model: model.id,
      timestamp: Date.now(),
      stopReason: "toolUse",
      usage: {
        input: 0,
        output: 0,
        cacheRead: 0,
        cacheWrite: 0,
        totalTokens: 0,
        cost: { ...model.cost, total: 0 },
      },
      content: [
        { type: "toolCall", id: "local_" + turns, name, arguments: {} },
      ],
    };
    out.push({ type: "done", reason: "toolUse", message });
    out.end();
    return out;
  },
});
agent.subscribe((ev) => {
  if (ev.type === "tool_execution_end" && !ev.isError) trace.push(ev.toolName);
});
try {
  await agent.prompt(question);
  send({
    kind: "end",
    trace,
    ok: !agent.state.error && trace.length === turns,
  });
} finally {
  input.close();
}
