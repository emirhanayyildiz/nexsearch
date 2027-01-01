import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { test } from 'node:test';

// Expose helpers only in the test copy of the worker module.
const source = await readFile(new URL('../proxy/worker.js', import.meta.url), 'utf8');
const moduleText = source + '\nexport { unwrapTracking, rewriteUrl, rewriteSrcset, rewriteCss, cors, isAllowedOrigin };';
const { unwrapTracking, rewriteUrl, rewriteSrcset, rewriteCss, cors, isAllowedOrigin } =
  await import('data:text/javascript;base64,' + Buffer.from(moduleText).toString('base64'));

test('unwrap search results and preserve unrelated links', () => {
  const dest = 'https://example.org/path?query=one';
  const ddg = new URL('https://duckduckgo.com/l/?uddg=' + encodeURIComponent(dest));
  const bing = new URL('https://www.bing.com/ck/a?u=a1' + Buffer.from(dest).toString('base64url'));
  for (const link of [ddg, bing]) assert.equal(unwrapTracking(link).href, dest);
  const plain = new URL('https://example.org/l/?uddg=test');
  assert.equal(unwrapTracking(plain), plain);
});

test('rewrite relative links, srcsets and stylesheets', () => {
  const base = 'https://example.org/assets/page';
  const prefix = '/p/https/example.org/assets/';
  assert.equal(rewriteUrl('a?q=1&amp;k=2#c', base), prefix + 'a?q=1&k=2#c');
  for (const raw of ['#here', 'mailto:a@example.org', 'data:text/plain,ok']) {
    assert.equal(rewriteUrl(raw, base), raw);
  }
  assert.equal(rewriteSrcset('a.png 1x, b.png 2x', base), prefix + 'a.png 1x, ' + prefix + 'b.png 2x');
  assert.equal(rewriteCss('@import "a.css";a{background:url(b.png)}', base),
    '@import "' + prefix + 'a.css";a{background:url(' + prefix + 'b.png)}');
});


test('CORS is limited to the NexSearch app and configured development origins', () => {
  const allowedOrigin = 'https://nexsearchh.vercel.app';
  const allowedRequest = new Request('https://proxy.example/health', {
    headers: { origin: allowedOrigin },
  });
  const allowedHeaders = cors(new Headers(), allowedRequest, {});
  assert.equal(isAllowedOrigin(allowedOrigin, {}), true);
  assert.equal(allowedHeaders.get('access-control-allow-origin'), allowedOrigin);
  assert.match(allowedHeaders.get('vary') || '', /Origin/);

  const attackerRequest = new Request('https://proxy.example/health', {
    headers: { origin: 'https://untrusted.example' },
  });
  const deniedHeaders = cors(new Headers(), attackerRequest, {});
  assert.equal(isAllowedOrigin('https://untrusted.example', {}), false);
  assert.equal(deniedHeaders.has('access-control-allow-origin'), false);

  const configuredRequest = new Request('https://proxy.example/health', {
    headers: { origin: 'https://preview.example' },
  });
  const configuredHeaders = cors(new Headers(), configuredRequest, { APP_ORIGINS: 'https://preview.example' });
  assert.equal(configuredHeaders.get('access-control-allow-origin'), 'https://preview.example');
});
