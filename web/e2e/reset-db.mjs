/* E2E yordamchisi: ishlab chiqish bazasini (faqat dmd_dev) tozalaydi, tavsiflarni yuklaydi va birinchi administratorni yaratadi.
   server/tests/conftest.py dagi chaqiruvlar bilan bir xil. `import dmd.main` — hodisa obunachilari roʻyxatdan oʻtishi uchun. */
import { execFileSync } from 'node:child_process';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

// E2E_SERVER_DIR — serverning boshqa nusxasi (masalan, toza git holati) bilan sinash uchun; odatda — repodagi server/.
export const SERVER_DIR = process.env.E2E_SERVER_DIR ?? join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'server');
export const DB_URL = process.env.DMD_DATABASE_URL ?? 'postgresql+psycopg://dmd:dmd@127.0.0.1:5432/dmd_dev';
export const serverEnv = () => ({ ...process.env, DMD_DATABASE_URL: DB_URL, DMD_COOKIE_SECURE: '0' });

const PY = `
import os, sys
import dmd.main  # noqa: F401
from sqlalchemy import text
from dmd.core.config import settings
from dmd.core.db import SCHEMAS, create_schema, engine, session_scope
from dmd.core.events import Actor
from dmd.modules.identity import service as identity
from dmd.modules.registry import service as registry

with engine.begin() as conn:
    for s in SCHEMAS:
        conn.execute(text(f"DROP SCHEMA IF EXISTS {s} CASCADE"))
create_schema()
with session_scope() as db:
    registry.load_dir(db, Actor.system(), settings.descriptions_dir)
    from dmd.modules.visits import icd_variants
    icd_variants.load(db, settings.descriptions_dir)      # 3,9 mln klinik formulirovka (DMED reyestri) — prodakshndagidek
    identity.create_platform_admin(db, os.environ["E2E_ADMIN_LOGIN"], os.environ["E2E_ADMIN_PASSWORD"], "Platforma administratori")
print("ok")
`;

export function resetDb(login, password) {
  // Sinov bazasiga (dmd_test) va boshqa har qanday bazaga tegilmaydi.
  if (!/\/dmd_dev(\?|$)/.test(DB_URL)) throw new Error(`E2E faqat dmd_dev bazasida ishlaydi, berilgan: ${DB_URL.replace(/:\/\/.*@/, '://…@')}`);
  const out = execFileSync('python3', ['-c', PY], { cwd: SERVER_DIR, env: { ...serverEnv(), E2E_ADMIN_LOGIN: login, E2E_ADMIN_PASSWORD: password }, encoding: 'utf8' });
  if (!out.includes('ok')) throw new Error(`bazani tayyorlab boʻlmadi: ${out}`);
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  resetDb(process.env.E2E_ADMIN_LOGIN ?? 'admin', process.env.E2E_ADMIN_PASSWORD ?? 'Admin-parol-2026');
  console.log('dmd_dev: sxemalar qayta yaratildi, tavsiflar yuklandi, administrator yaratildi');
}
