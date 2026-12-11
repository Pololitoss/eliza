"use client";

import { useEffect, useRef, useState } from "react";

export default function MermaidDiagram({ code }) {
  const containerRef = useRef(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    let isCancelled = false;

    async function renderDiagram() {
      try {
        const mermaidModule = await import("mermaid");
        const mermaid = mermaidModule.default;

        mermaid.initialize({
          startOnLoad: false,
          theme: "dark",
          securityLevel: "loose",
        });

        const graphId = `chart_${Math.random().toString(36).slice(2, 10)}`;
        const result = await mermaid.render(graphId, code);

        if (!isCancelled && containerRef.current) {
          containerRef.current.innerHTML = result.svg;
          setError(null);
        }
      } catch (renderError) {
        if (!isCancelled) {
          setError("Unable to render Mermaid diagram");
        }
      }
    }

    renderDiagram();
    return () => {
      isCancelled = true;
    };
  }, [code]);

  if (error) {
    return <div className="mermaid-error">{error}</div>;
  }

  return <div className="mermaid-canvas" ref={containerRef} />;
}
