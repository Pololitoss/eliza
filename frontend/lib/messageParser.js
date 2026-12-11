const MERMAID_PATTERNS = [
  /^graph\s+(TD|LR|RL|BT)\b/i,
  /^flowchart\s+(TD|LR|RL|BT)\b/i,
  /^sequenceDiagram\b/i,
  /^classDiagram\b/i,
  /^stateDiagram(?:-v2)?\b/i,
  /^erDiagram\b/i,
  /^journey\b/i,
  /^gantt\b/i,
  /^pie\b/i,
  /^timeline\b/i,
  /^mindmap\b/i,
  /^gitGraph\b/i,
  /^quadrantChart\b/i,
  /^requirementDiagram\b/i,
  /^c4Context\b/i,
  /^c4Container\b/i,
  /^c4Component\b/i,
  /^c4Dynamic\b/i,
  /^c4Deployment\b/i,
];

export function isMermaidSnippet(content) {
  const sample = content.trim();
  return MERMAID_PATTERNS.some((pattern) => pattern.test(sample));
}

export function parseMessageContent(content) {
  if (!content || typeof content !== "string") {
    return [];
  }

  const trimmed = content.trim();
  if (isMermaidSnippet(trimmed)) {
    return [{ type: "mermaid", content: trimmed }];
  }

  const codeBlockRegex = /```([a-zA-Z0-9_-]+)?\n([\s\S]*?)```/g;
  const segments = [];
  let cursor = 0;
  let match;

  while ((match = codeBlockRegex.exec(content)) !== null) {
    const [fullMatch, rawLanguage, rawCode] = match;
    const blockStart = match.index;

    if (blockStart > cursor) {
      const textPart = content.slice(cursor, blockStart).trim();
      if (textPart) {
        segments.push({ type: "text", content: textPart });
      }
    }

    const language = (rawLanguage || "text").toLowerCase();
    const code = rawCode.trim();

    if (language === "mermaid" || isMermaidSnippet(code)) {
      segments.push({ type: "mermaid", content: code });
    } else {
      segments.push({ type: "code", language, content: code });
    }

    cursor = blockStart + fullMatch.length;
  }

  if (cursor < content.length) {
    const trailingText = content.slice(cursor).trim();
    if (trailingText) {
      segments.push({ type: "text", content: trailingText });
    }
  }

  if (segments.length === 0) {
    return [{ type: "text", content }];
  }

  return segments;
}
