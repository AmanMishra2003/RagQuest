const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

export async function fetchRoles() {
  const response = await fetch(`${API_BASE_URL}/api/roles`);
  if (!response.ok) {
    throw new Error(`Failed to load roles (${response.status})`);
  }
  return response.json();
}

export async function checkHealth() {
  const response = await fetch(`${API_BASE_URL}/api/health`);
  if (!response.ok) {
    throw new Error(`Health check failed (${response.status})`);
  }
  return response.json();
}

// Sends ONLY the selected role and question; the backend resolves employee ID & scopes.
export async function sendChatMessage({ role, question, signal }) {
  const response = await fetch(`${API_BASE_URL}/api/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ role, question }),
    signal,
  });

  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(payload.detail || payload.error || `Request failed (${response.status})`);
  }
  return payload;
}

export async function fetchSourceDetail({ sourceId, role, citation }) {
  const url = new URL(`${API_BASE_URL}/api/sources/${encodeURIComponent(sourceId)}`);
  if (role) {
    url.searchParams.set('role', role);
  }
  if (citation) {
    url.searchParams.set('citation', citation);
  }
  const response = await fetch(url.toString());
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(payload.detail || payload.error || `Unable to access source (${response.status})`);
  }
  return payload;
}

export function getSourcePdfUrl({ sourceId, role }) {
  const url = new URL(`${API_BASE_URL}/api/sources/${encodeURIComponent(sourceId)}/file`);
  if (role) {
    url.searchParams.set('role', role);
  }
  return url.toString();
}
