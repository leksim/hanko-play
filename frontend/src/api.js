const BASE = "/api";

async function request(path, options = {}) {
  const res = await fetch(`${BASE}${path}`, options);
  if (!res.ok) {
    let detail;
    try {
      detail = (await res.json()).detail;
    } catch {
      detail = res.statusText;
    }
    throw new Error(detail || `Request to ${path} failed (${res.status})`);
  }
  return res;
}

export async function createSession() {
  const res = await request("/sessions", { method: "POST" });
  return res.json();
}

export async function getLatestDeviceKey() {
  const res = await request("/device-keys/latest");
  return res.json();
}

export async function uploadPdf(sessionId, file) {
  const form = new FormData();
  form.append("file", file);
  const res = await request(`/sessions/${sessionId}/upload`, {
    method: "POST",
    body: form,
  });
  return res.json();
}

export function pdfUrl(sessionId) {
  return `${BASE}/sessions/${sessionId}/pdf`;
}

export async function prepare(sessionId, body) {
  const res = await request(`/sessions/${sessionId}/prepare`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return res.json();
}

export function signedAttrsUrl(sessionId, revision) {
  return `${BASE}/sessions/${sessionId}/signed-attrs/${revision}.der`;
}

export function signerKeyUrl(sessionId, revision) {
  return `${BASE}/sessions/${sessionId}/signer-key/${revision}.pem`;
}

export async function signWithOpenssl(sessionId, revision) {
  const res = await request(
    `/sessions/${sessionId}/sign-with-openssl/${revision}`,
    { method: "POST" }
  );
  return res.json();
}

export async function finish(sessionId, signatureBase64) {
  const res = await request(`/sessions/${sessionId}/finish`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ signature_base64: signatureBase64 }),
  });
  return res.json();
}

export async function getTimeline(sessionId) {
  const res = await request(`/sessions/${sessionId}/timeline`);
  return res.json();
}

export function downloadUrl(sessionId) {
  return `${BASE}/sessions/${sessionId}/download`;
}

export function bytesToBase64(bytes) {
  let binary = "";
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    binary += String.fromCharCode.apply(
      null,
      bytes.subarray(i, i + chunk)
    );
  }
  return btoa(binary);
}
