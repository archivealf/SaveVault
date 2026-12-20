// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The Discord invite failover (ui/discord-invite.js): vanity when it resolves, the older invite when it does not, and
// the two URLs kept in one place. Run with: node --test tests/discord_invite.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { dirname, join } from 'node:path';

const here = dirname(fileURLToPath(import.meta.url));
const helperPath = join(here, '..', 'ui', 'discord-invite.js');

// loading the helper attaches globalThis.SGDiscord (no window/document/localStorage in node, so it stays inert otherwise)
await import(pathToFileURL(helperPath).href);
const SG = globalThis.SGDiscord;

const PRIMARY = 'https://discord.gg/savegarage';
const FALLBACK = 'https://discord.gg/7EMQKtMX48';
const okFetch = async () => ({ ok: true, status: 200, json: async () => ({ code: 'savegarage' }) });
const notFound = async () => ({ ok: false, status: 404, json: async () => ({ message: 'Unknown Invite', code: 10006 }) });
const throws = async () => { throw new Error('network down'); };

test('the helper loaded and exposes the two URLs', () => {
  assert.ok(SG, 'window.SGDiscord is set');
  assert.equal(SG.PRIMARY, PRIMARY);
  assert.equal(SG.FALLBACK, FALLBACK);
});

test('vanity ok -> vanity', async () => {
  assert.equal(await SG.check(okFetch), true);
  assert.equal(SG.pick(true), PRIMARY);
  assert.equal(await SG.resolve(okFetch), PRIMARY);   // end to end, from a fresh check
});

test('vanity fails (404 or network error) -> fallback', async () => {
  assert.equal(await SG.check(notFound), false);
  assert.equal(await SG.check(throws), false);
  assert.equal(SG.pick(false), FALLBACK);
});

test('url() defaults to the vanity when nothing is cached', () => {
  assert.equal(SG.url(), PRIMARY);
});

test('single source of truth: the old invite lives only as the fallback', () => {
  const src = readFileSync(helperPath, 'utf8');
  const code = src.split('\n').filter((l) => !l.trimStart().startsWith('//')).join('\n');
  assert.equal((code.match(/7EMQKtMX48/g) || []).length, 1, 'the old invite code appears exactly once in the code (the fallback)');
  assert.equal((code.match(/discord\.gg\/savegarage/g) || []).length, 1, 'the vanity URL appears exactly once in the code (the primary)');
});
