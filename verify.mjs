import { chromium } from 'playwright-core';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { lstatSync, readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';

const [directory, expected] = process.argv.slice(2);
function inspect(dir, digest) {
  assert.deepEqual(readdirSync(dir), ['index.html'], 'unexpected artifact contents');
  const file = join(dir, 'index.html');
  assert(lstatSync(file).isFile(), 'regular file required');
  const bytes = readFileSync(file);
  assert.equal(createHash('sha256').update(bytes).digest('hex'), digest, 'digest mismatch');
  return bytes.toString('utf8');
}

const html = inspect(directory, expected);
assert.throws(() => inspect(directory, '0'.repeat(64)), /digest mismatch/);
const browser = await chromium.launch(process.env.CHROME_BIN ? { executablePath: process.env.CHROME_BIN } : { channel: 'chrome' });
async function check(source, width) {
  const page = await browser.newPage({ viewport: { width, height: 800 }, offline: true });
  try {
    await page.setContent(source);
    const menu = page.getByRole('button', { name: 'Menu' });
    const link = page.getByRole('link', { name: 'Trail map' });
    if (width <= 600) {
      assert.equal(await link.isVisible(), false);
      await menu.click({ timeout: 3000 });
      assert.equal(await link.isVisible(), true, 'menu failed to reveal link');
    } else {
      assert.equal(await menu.isVisible(), false);
    }
    await link.click({ timeout: 3000 });
    assert(page.url().endsWith('#trail'));
  } finally {
    await page.close();
  }
}

try {
  await check(html, 1280);
  await check(html, 375);
  const broken = html.replace('menu.onclick', 'menu.disabledHandler');
  assert.notEqual(broken, html, 'update the mutation for this fixture');
  await assert.rejects(check(broken, 375), /menu failed to reveal link/);
  console.log('Desktop and mobile passed. Rejected broken menu and wrong digest.');
} finally {
  await browser.close();
}
