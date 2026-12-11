"use client";

import { Prism as SyntaxHighlighter } from "react-syntax-highlighter";
import { oneDark } from "react-syntax-highlighter/dist/esm/styles/prism";

export default function CodeBlock({ language, code }) {
  return (
    <div className="code-block-shell">
      <div className="code-block-header">
        <span>{language || "text"}</span>
      </div>
      <SyntaxHighlighter
        language={language || "text"}
        style={oneDark}
        customStyle={{
          margin: 0,
          borderRadius: "0 0 12px 12px",
          background: "#0a111c",
          fontSize: "0.82rem",
          lineHeight: 1.55,
          maxHeight: "360px",
        }}
        wrapLongLines
      >
        {code}
      </SyntaxHighlighter>
    </div>
  );
}
