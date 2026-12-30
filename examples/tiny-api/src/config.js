import fs from 'node:fs';
import { fileURLToPath } from 'node:url';

const DEFAULT_PORT = 3000;
const DEFAULT_ENV_FILE = new URL('../.env', import.meta.url);
const SEED_FILE = new URL('../data/seed.json', import.meta.url);

// Parses KEY=value lines. Blank lines and lines starting with # are ignored,
// and a value may be wrapped in single or double quotes.
export function parseEnvFile(text) {
  const values = {};
  for (const line of text.split(/\r?\n/)) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith('#')) continue;
    const eq = trimmed.indexOf('=');
    if (eq === -1) continue;
    const key = trimmed.slice(0, eq).trim();
    let value = trimmed.slice(eq + 1).trim();
    if (/^(["']).*\1$/.test(value)) value = value.slice(1, -1);
    values[key] = value;
  }
  return values;
}

function readEnvFile(file) {
  try {
    return parseEnvFile(fs.readFileSync(file, 'utf8'));
  } catch (err) {
    if (err.code === 'ENOENT') return {};
    throw err;
  }
}

function parsePort(raw) {
  const port = Number(raw);
  if (!Number.isInteger(port) || port < 0 || port > 65535) {
    throw new Error(`Invalid PORT "${raw}": expected an integer between 0 and 65535`);
  }
  return port;
}

// Real environment variables win over values from the .env file.
export function loadConfig({ env = process.env, envFile = DEFAULT_ENV_FILE } = {}) {
  const merged = { ...readEnvFile(envFile), ...env };
  return {
    port: parsePort(merged.PORT ?? DEFAULT_PORT),
    adminToken: merged.SHOP_ADMIN_TOKEN ?? '',
    seedPath: fileURLToPath(SEED_FILE),
  };
}
