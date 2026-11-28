// Stores the borrower's recorded answers so the loan officer can replay them.
// Prototype: files on disk in DATA_DIR/audio. Production: storage hosted in India.
import { mkdirSync, writeFileSync, existsSync, unlinkSync } from 'node:fs';
import { randomBytes } from 'node:crypto';
import path from 'node:path';

const TYPES = { wav: 'audio/wav', webm: 'audio/webm', ogg: 'audio/ogg', mp4: 'audio/mp4' };

export function createAudioStore(dataDir) {
  const dir = path.join(dataDir, 'audio');
  mkdirSync(dir, { recursive: true });
  const valid = (id) => /^[a-f0-9]{16}\.(wav|webm|ogg|mp4)$/.test(id);

  return {
    save(buffer, contentType = 'audio/wav') {
      const ext = Object.entries(TYPES).find(([, t]) => contentType.startsWith(t))?.[0] || 'wav';
      const id = `${randomBytes(8).toString('hex')}.${ext}`;
      writeFileSync(path.join(dir, id), buffer);
      return id;
    },
    file(id) {
      if (!valid(id)) return null;
      const p = path.join(dir, id);
      return existsSync(p) ? { path: p, type: TYPES[id.split('.').pop()] } : null;
    },
    remove(ids = []) {
      let n = 0;
      for (const id of ids) {
        const f = this.file(id);
        if (f) { unlinkSync(f.path); n++; }
      }
      return n;
    },
  };
}
