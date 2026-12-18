import type { NarrationRequest, StreamEvent } from "./types/index.ts";

export async function streamNarration(
  saveId: number,
  request: NarrationRequest,
  onEvent: (event: StreamEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const route = "message_id" in request ? "rewrite" : "opening_pitch" in request ? "opening" : "turn";
  const res = await fetch(`/api/saves/${saveId}/${route}/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request),
    signal,
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      if (data?.detail) detail = String(data.detail);
    } catch {
      // ignore
    }
    throw new Error(detail);
  }
  if (!res.body) throw new Error("浏览器未收到流式响应体");
  const reader = res.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";
  const emitBlocks = (blocks: string[]) => {
    for (const rawBlock of blocks) {
      const line = rawBlock.split(/\r?\n/).find((l) => l.startsWith("data: "));
      if (!line) continue;
      try {
        onEvent(JSON.parse(line.slice(6)) as StreamEvent);
      } catch {
        // ignore
      }
    }
  };
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split(/\r?\n\r?\n/);
    buffer = parts.pop() ?? "";
    emitBlocks(parts);
  }
  buffer += decoder.decode();
  if (buffer.trim()) {
    emitBlocks(buffer.split(/\r?\n\r?\n/));
  }
}
