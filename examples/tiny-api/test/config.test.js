import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { after, describe, it } from 'node:test';
import { loadConfig, parseEnvFile } from '../src/config.js';

const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'tiny-api-config-'));
after(() => fs.rmSync(dir, { recursive: true, force: true }));

function writeEnv(text) {
  const file = path.join(dir, `${Math.random().toString(36).slice(2)}.env`);
  fs.writeFileSync(file, text);
  return file;
}

describe('parseEnvFile', () => {
  it('reads KEY=value lines and skips comments and blanks', () => {
    const values = parseEnvFile('# comment\n\nPORT=4000\nNAME = "quoted value"\nnot a pair\n');
    assert.deepEqual(values, { PORT: '4000', NAME: 'quoted value' });
  });
});

describe('loadConfig', () => {
  it('reads the port from the env file', () => {
    const config = loadConfig({ env: {}, envFile: writeEnv('PORT=4100\nSHOP_ADMIN_TOKEN=abc\n') });
    assert.equal(config.port, 4100);
    assert.equal(config.adminToken, 'abc');
  });

  it('lets real environment variables override the file', () => {
    const config = loadConfig({ env: { PORT: '4200' }, envFile: writeEnv('PORT=4100\n') });
    assert.equal(config.port, 4200);
  });

  it('defaults to port 3000 when nothing sets it', () => {
    const config = loadConfig({ env: {}, envFile: path.join(dir, 'missing.env') });
    assert.equal(config.port, 3000);
    assert.equal(config.adminToken, '');
  });

  it('rejects a port that is not a valid number', () => {
    assert.throws(() => loadConfig({ env: { PORT: 'abc' }, envFile: path.join(dir, 'missing.env') }), /Invalid PORT/);
    assert.throws(() => loadConfig({ env: { PORT: '70000' }, envFile: path.join(dir, 'missing.env') }), /Invalid PORT/);
  });
});
