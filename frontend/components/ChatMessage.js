"use client";

import CodeBlock from "@/components/CodeBlock";
import MermaidDiagram from "@/components/MermaidDiagram";
import { parseMessageContent } from "@/lib/messageParser";

export default function ChatMessage({ message, selected, onSelect }) {
  const segments = parseMessageContent(message.content);

  return (
    <article
      className={`message-bubble ${message.role} ${selected ? "selected" : ""}`}
      onClick={() => onSelect(message.id)}
      role="button"
      tabIndex={0}
      onKeyDown={(event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          onSelect(message.id);
        }
      }}
    >
      <header className="message-header">
        <span>{message.role === "user" ? "Vous" : "Consultant AI"}</span>
      </header>

      <div className="message-content">
        {segments.map((segment, index) => {
          if (segment.type === "code") {
            return (
              <CodeBlock
                key={`${message.id}_code_${index}`}
                language={segment.language}
                code={segment.content}
              />
            );
          }

          if (segment.type === "mermaid") {
            return <MermaidDiagram key={`${message.id}_mermaid_${index}`} code={segment.content} />;
          }

          return (
            <p key={`${message.id}_text_${index}`} className="message-text">
              {segment.content}
            </p>
          );
        })}
      </div>
    </article>
  );
}
