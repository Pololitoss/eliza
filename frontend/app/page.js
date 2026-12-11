"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import ChatMessage from "@/components/ChatMessage";
import CodeBlock from "@/components/CodeBlock";
import MermaidDiagram from "@/components/MermaidDiagram";
import { chatWithRepository, ingestRepository } from "@/lib/api";
import { parseMessageContent } from "@/lib/messageParser";

const WELCOME_MESSAGE = {
  id: "boot_message",
  role: "assistant",
  content:
    "Paste a GitHub URL, click Analyze, then ask architecture or implementation questions.",
  relevantChunks: [],
};

function generateMessageId() {
  return `msg_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`;
}

function formatBytes(bytes) {
  if (!bytes) {
    return "0 B";
  }
  const units = ["B", "KB", "MB", "GB"];
  const power = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
  const value = bytes / 1024 ** power;
  return `${value.toFixed(value >= 10 || power === 0 ? 0 : 1)} ${units[power]}`;
}

export default function Page() {
  const [githubUrl, setGithubUrl] = useState("");
  const [question, setQuestion] = useState("");
  const [sessionId, setSessionId] = useState("");
  const [projectInfo, setProjectInfo] = useState(null);
  const [messages, setMessages] = useState([WELCOME_MESSAGE]);
  const [selectedMessageId, setSelectedMessageId] = useState(WELCOME_MESSAGE.id);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [isChatLoading, setIsChatLoading] = useState(false);
  const [error, setError] = useState("");

  const scrollAnchorRef = useRef(null);

  useEffect(() => {
    scrollAnchorRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const selectedMessage = useMemo(() => {
    const explicit = messages.find((message) => message.id === selectedMessageId);
    if (explicit) {
      return explicit;
    }

    return [...messages].reverse().find((message) => message.role === "assistant") || messages[0];
  }, [messages, selectedMessageId]);

  const selectedSegments = useMemo(
    () => parseMessageContent(selectedMessage?.content || ""),
    [selectedMessage]
  );

  async function onAnalyzeRepository(event) {
    event.preventDefault();
    setError("");

    if (!githubUrl.trim()) {
      setError("A GitHub URL is required");
      return;
    }

    try {
      setIsAnalyzing(true);
      const response = await ingestRepository(githubUrl.trim(), sessionId || null);
      setSessionId(response.session_id);
      setProjectInfo(response);

      const systemMessage = {
        id: generateMessageId(),
        role: "assistant",
        content:
          `Repository indexed successfully.\n` +
          `Session: ${response.session_id}\n` +
          `Files: ${response.file_count}\n` +
          `Payload: ${formatBytes(response.total_bytes)}`,
        relevantChunks: [],
      };

      setMessages((previous) => [...previous, systemMessage]);
      setSelectedMessageId(systemMessage.id);
    } catch (requestError) {
      setError(requestError.message || "Unable to ingest repository");
    } finally {
      setIsAnalyzing(false);
    }
  }

  async function onSendQuestion(event) {
    event.preventDefault();
    setError("");

    const cleanQuestion = question.trim();
    if (!cleanQuestion) {
      return;
    }

    if (!sessionId) {
      setError("Analyze a repository first to start a session");
      return;
    }

    const userMessage = {
      id: generateMessageId(),
      role: "user",
      content: cleanQuestion,
      relevantChunks: [],
    };

    setMessages((previous) => [...previous, userMessage]);
    setSelectedMessageId(userMessage.id);
    setQuestion("");

    try {
      setIsChatLoading(true);
      const response = await chatWithRepository(sessionId, cleanQuestion);

      const assistantMessage = {
        id: generateMessageId(),
        role: "assistant",
        content: response.answer,
        relevantChunks: response.relevant_chunks || [],
      };

      setMessages((previous) => [...previous, assistantMessage]);
      setSelectedMessageId(assistantMessage.id);
    } catch (requestError) {
      setError(requestError.message || "Unable to send the message");
    } finally {
      setIsChatLoading(false);
    }
  }

  const mermaidSegment = selectedSegments.find((segment) => segment.type === "mermaid");
  const codeSegment = selectedSegments.find((segment) => segment.type === "code");

  return (
    <div className="dashboard-shell">
      <div className="background-grid" />

      <header className="top-toolbar">
        <div>
          <p className="toolbar-kicker">Consulting cockpit</p>
          <h1>Repository Intelligence Dashboard</h1>
        </div>

        <form className="ingest-form" onSubmit={onAnalyzeRepository}>
          <input
            type="url"
            value={githubUrl}
            onChange={(event) => setGithubUrl(event.target.value)}
            placeholder="https://github.com/owner/repo"
            disabled={isAnalyzing}
          />
          <button type="submit" disabled={isAnalyzing}>
            {isAnalyzing ? "Analyse..." : "Analyser"}
          </button>
        </form>
      </header>

      <main className="workspace-columns">
        <section className="chat-column">
          <div className="chat-scroll-region">
            {messages.map((message) => (
              <ChatMessage
                key={message.id}
                message={message}
                selected={selectedMessageId === message.id}
                onSelect={setSelectedMessageId}
              />
            ))}
            <div ref={scrollAnchorRef} />
          </div>

          <form className="chat-composer" onSubmit={onSendQuestion}>
            <input
              type="text"
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
              placeholder="Ask about architecture, functions, or file-level behavior"
              disabled={isChatLoading}
            />
            <button type="submit" disabled={isChatLoading || !sessionId}>
              {isChatLoading ? "Envoi..." : "Envoyer"}
            </button>
          </form>
        </section>

        <aside className="insight-column">
          <div className="insight-panel">
            <h2>Dynamic display</h2>

            <div className="session-card">
              <span>Session</span>
              <strong>{sessionId || "No active session"}</strong>
              {projectInfo ? (
                <p>
                  {projectInfo.github_url} | {projectInfo.file_count} files | {formatBytes(projectInfo.total_bytes)}
                </p>
              ) : (
                <p>Ingest a GitHub repository to populate context.</p>
              )}
            </div>

            {mermaidSegment ? (
              <div className="dynamic-card">
                <h3>Mermaid diagram</h3>
                <MermaidDiagram code={mermaidSegment.content} />
              </div>
            ) : null}

            {!mermaidSegment && codeSegment ? (
              <div className="dynamic-card">
                <h3>Highlighted code</h3>
                <CodeBlock language={codeSegment.language} code={codeSegment.content} />
              </div>
            ) : null}

            {!mermaidSegment && !codeSegment && selectedMessage?.relevantChunks?.length > 0 ? (
              <div className="dynamic-card">
                <h3>Relevant chunks</h3>
                <div className="chunk-list">
                  {selectedMessage.relevantChunks.map((chunk, index) => (
                    <article className="chunk-card" key={`${chunk.file_path}_${index}`}>
                      <p className="chunk-path">
                        {chunk.file_path}:{chunk.start_line}-{chunk.end_line}
                      </p>
                      <CodeBlock language="text" code={chunk.content_preview} />
                    </article>
                  ))}
                </div>
              </div>
            ) : null}

            {!mermaidSegment && !codeSegment && selectedMessage?.relevantChunks?.length === 0 ? (
              <div className="dynamic-card empty-state">
                <h3>Awaiting contextual artifacts</h3>
                <p>
                  Ask for architecture to trigger Mermaid, or request code details to display highlighted
                  snippets.
                </p>
              </div>
            ) : null}

            {error ? <p className="error-banner">{error}</p> : null}
          </div>
        </aside>
      </main>
    </div>
  );
}
