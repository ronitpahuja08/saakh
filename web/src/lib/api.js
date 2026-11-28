async function call(path, body) {
  const res = await fetch(path, body === undefined ? undefined : {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
  return data;
}

export const api = {
  config: () => call('/api/config'),
  statement: (statement) => call('/api/statement', { statement }),
  analyze: (answers, statement) => call('/api/analyze', { answers, statement }),
  aiExtract: (payload) => call('/api/ai/extract', payload),
  save: (application) => call('/api/applications', application),
  list: () => call('/api/applications'),
  get: (id) => call(`/api/applications/${encodeURIComponent(id)}`),
  review: (id, review) => call(`/api/applications/${encodeURIComponent(id)}/review`, review),
  discardAudio: (ids) => call('/api/audio/discard', { ids }),
};
