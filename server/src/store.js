// Applications are stored as one JSON file each in DATA_DIR.
// Enough for a prototype; production would use a proper database in India.
import { mkdirSync, readdirSync, readFileSync, writeFileSync, existsSync } from 'node:fs';
import { randomBytes } from 'node:crypto';
import path from 'node:path';

export function createStore(dir) {
  mkdirSync(dir, { recursive: true });
  const file = (id) => path.join(dir, `${id}.json`);
  const valid = (id) => /^[a-z0-9-]{4,40}$/.test(id);

  return {
    list() {
      return readdirSync(dir)
        .filter((f) => f.endsWith('.json'))
        .map((f) => {
          try { return JSON.parse(readFileSync(path.join(dir, f), 'utf8')); } catch { return null; }
        })
        .filter(Boolean)
        .sort((a, b) => (b.createdAt || '').localeCompare(a.createdAt || ''));
    },
    get(id) {
      if (!valid(id) || !existsSync(file(id))) return null;
      return JSON.parse(readFileSync(file(id), 'utf8'));
    },
    save(app) {
      const id = app.id || randomBytes(4).toString('hex');
      const record = { ...app, id };
      writeFileSync(file(id), JSON.stringify(record, null, 2));
      return record;
    },
  };
}
