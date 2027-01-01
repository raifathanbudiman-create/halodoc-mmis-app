/**
 * Centralized API Client for Halodoc MMIS Backend (cookie-based sessions).
 */

export class ApiError extends Error {
  constructor(message, status, payload = null) {
    super(message);
    this.status = status;
    this.payload = payload;
  }
}

export async function apiRequest(url, options = {}) {
  const { body, headers = {}, isFormData = false, ...rest } = options;
  const finalHeaders = { ...headers };
  let finalBody = body;

  if (body && !isFormData && typeof body === 'object') {
    finalHeaders['Content-Type'] = 'application/json';
    finalBody = JSON.stringify(body);
  }

  const response = await fetch(url, {
    credentials: 'include',
    headers: finalHeaders,
    body: finalBody,
    ...rest,
  });

  const contentType = response.headers.get('content-type') || '';
  const data = contentType.includes('application/json') ? await response.json() : await response.text();

  if (!response.ok) {
    const msg = (data && data.error) || `Permintaan gagal (HTTP ${response.status})`;
    throw new ApiError(msg, response.status, data);
  }

  return data;
}

export const api = {
  get: (url) => apiRequest(url, { method: 'GET' }),
  post: (url, body) => apiRequest(url, { method: 'POST', body }),
  put: (url, body) => apiRequest(url, { method: 'PUT', body }),
  patch: (url, body) => apiRequest(url, { method: 'PATCH', body }),
  del: (url) => apiRequest(url, { method: 'DELETE' }),
  upload: (url, formData) => apiRequest(url, { method: 'POST', body: formData, isFormData: true }),
};
