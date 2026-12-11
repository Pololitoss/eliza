const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://localhost:8000";

async function apiRequest(path, payload) {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });

  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.detail || data.message || `Request failed (${response.status})`);
  }

  return data;
}

export async function ingestRepository(githubUrl, sessionId) {
  return apiRequest("/ingest", {
    github_url: githubUrl,
    session_id: sessionId || null,
  });
}

export async function chatWithRepository(sessionId, question) {
  return apiRequest("/chat", {
    session_id: sessionId,
    question,
  });
}
