#!/usr/bin/env node
/**
 * SeikoClaw Universal Interactive App & Prototype Probe (`play.eval` / `app.eval`)
 *
 * Gives agents eyes and hands on ANY web app, local dev server, or standalone
 * single-file HTML prototype (`.scratch/<feature>/prototype.html`):
 *   - Injects deterministic hooks (`__APP_TEST_HOOKS__` / `__GAME_TEST_HOOKS__`)
 *   - Runs scripted user inputs (`click`, `fill`, `press`, `stepFrames`, `waitFor`)
 *   - Evaluates live state assertions mid-interaction (`eval` + `expect`)
 *   - Captures screenshots and runs an automatic DOM layout & broken-asset audit
 *   - Records console errors, uncaught page errors, and step durations
 *
 * Usage:
 *   node scripts/app_probe.mjs --url http://127.0.0.1:5173 --out artifacts/probe
 *   node scripts/app_probe.mjs --file .scratch/checkout/prototype.html --script probe.json --out artifacts/probe
 *   node scripts/app_probe.mjs --validate-script probe.json
 */

import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { existsSync } from 'node:fs';
import { createRequire } from 'node:module';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const VALID_ACTIONS = new Set([
  'seed',
  'setClock',
  'setState',
  'stepFrames',
  'click',
  'fill',
  'press',
  'waitFor',
  'eval',
  'screenshot',
  'auditLayout',
]);

const USAGE = `Usage:
  node scripts/app_probe.mjs [--url URL | --file PATH] [--script PROBE.json] [--out DIR] [--headed] [--mobile] [--json]
  node scripts/app_probe.mjs --validate-script PROBE.json [--json]

Options:
  --url URL              Target HTTP/HTTPS URL to probe
  --file PATH            Local HTML file (e.g. .scratch/feature/prototype.html) converted to file:// URL
  --script PATH          JSON probe script with an array of { action, ... } steps
  --out DIR              Output directory for probe-report.json and screenshots (default: artifacts/app-probe)
  --headed               Run visible browser window (recommended for visual sign-off)
  --mobile               Use iPhone 13 CSS viewport (390x844) instead of desktop (1280x720)
  --validate-script PATH Validate probe JSON schema without launching a browser
  --json                 Print full JSON report to stdout
  --help                 Show this help message`;

export function parseArgs(argv) {
  const args = {
    url: null,
    file: null,
    script: null,
    out: 'artifacts/app-probe',
    headed: false,
    mobile: false,
    validateScript: null,
    json: false,
    help: false,
  };
  for (let i = 0; i < argv.length; i += 1) {
    const token = argv[i];
    const next = () => {
      const val = argv[++i];
      if (!val || val.startsWith('--')) throw new Error(`Missing value for ${token}`);
      return val;
    };
    if (token === '--url') args.url = next();
    else if (token === '--file') args.file = next();
    else if (token === '--script') args.script = next();
    else if (token === '--out') args.out = next();
    else if (token === '--headed') args.headed = true;
    else if (token === '--mobile') args.mobile = true;
    else if (token === '--validate-script') args.validateScript = next();
    else if (token === '--json') args.json = true;
    else if (token === '--help' || token === '-h') args.help = true;
    else throw new Error(`Unknown argument: ${token}`);
  }
  return args;
}

export function validateProbeScript(payload) {
  const errors = [];
  if (!payload || typeof payload !== 'object' || !Array.isArray(payload.steps)) {
    return { ok: false, errors: ['Probe script must be a JSON object with a "steps" array.'] };
  }
  if (payload.steps.length === 0) {
    errors.push('"steps" must contain at least one step.');
  }
  payload.steps.forEach((step, idx) => {
    if (!step || typeof step !== 'object') {
      errors.push(`steps[${idx}] must be an object.`);
      return;
    }
    if (!VALID_ACTIONS.has(step.action)) {
      errors.push(`steps[${idx}].action "${step.action}" is not supported. Valid: ${[...VALID_ACTIONS].join(', ')}`);
      return;
    }
    if ((step.action === 'click' || step.action === 'fill' || step.action === 'waitFor') && !step.selector) {
      errors.push(`steps[${idx}] (${step.action}) requires a "selector".`);
    }
    if (step.action === 'fill' && typeof step.value !== 'string') {
      errors.push(`steps[${idx}] (fill) requires a string "value".`);
    }
    if (step.action === 'press' && typeof step.key !== 'string') {
      errors.push(`steps[${idx}] (press) requires a string "key".`);
    }
    if (step.action === 'eval' && typeof step.expression !== 'string') {
      errors.push(`steps[${idx}] (eval) requires a string "expression".`);
    }
    if (step.action === 'setState' && typeof step.state !== 'string') {
      errors.push(`steps[${idx}] (setState) requires a string "state".`);
    }
    if (step.action === 'seed' && typeof step.value !== 'number') {
      errors.push(`steps[${idx}] (seed) requires a numeric "value".`);
    }
    if (step.action === 'stepFrames' && (typeof step.frames !== 'number' || step.frames < 1)) {
      errors.push(`steps[${idx}] (stepFrames) requires a positive numeric "frames".`);
    }
  });
  return { ok: errors.length === 0, errors };
}

function loadPlaywright() {
  const localRequire = createRequire(path.join(process.cwd(), 'package.json'));
  for (const mod of ['@playwright/test', 'playwright']) {
    try {
      return localRequire(mod);
    } catch {}
  }
  const scriptRequire = createRequire(import.meta.url);
  for (const mod of ['@playwright/test', 'playwright']) {
    try {
      return scriptRequire(mod);
    } catch {}
  }
  throw new Error('Playwright not found. Install @playwright/test or playwright in the target project.');
}

async function runDomLayoutAudit(page) {
  return page.evaluate(() => {
    const issues = [];
    const doc = document.documentElement;
    if (doc.scrollWidth > doc.clientWidth + 2) {
      issues.push({
        type: 'horizontal_overflow',
        detail: `scrollWidth (${doc.scrollWidth}) exceeds clientWidth (${doc.clientWidth})`,
      });
    }
    const imgs = Array.from(document.querySelectorAll('img'));
    for (const img of imgs) {
      const style = window.getComputedStyle(img);
      if (style.display === 'none' || style.visibility === 'hidden') continue;
      if (img.complete && img.naturalWidth === 0) {
        issues.push({
          type: 'broken_image',
          detail: `Broken image: ${img.getAttribute('src') || img.alt || '(no src)'}`,
        });
      }
    }
    const interactive = Array.from(document.querySelectorAll('button, a[href], input, select, textarea'))
      .filter((el) => {
        const s = window.getComputedStyle(el);
        return s.display !== 'none' && s.visibility !== 'hidden' && s.opacity !== '0';
      });
    const rects = interactive.map((el) => ({
      el,
      label: (el.textContent || el.getAttribute('aria-label') || el.id || el.tagName).trim().slice(0, 40),
      rect: el.getBoundingClientRect(),
    }));
    for (let i = 0; i < rects.length; i += 1) {
      const a = rects[i];
      if (a.rect.width === 0 || a.rect.height === 0) continue;
      for (let j = i + 1; j < rects.length; j += 1) {
        const b = rects[j];
        if (b.rect.width === 0 || b.rect.height === 0) continue;
        if (a.el.contains(b.el) || b.el.contains(a.el)) continue;
        const overlapX = Math.max(0, Math.min(a.rect.right, b.rect.right) - Math.max(a.rect.left, b.rect.left));
        const overlapY = Math.max(0, Math.min(a.rect.bottom, b.rect.bottom) - Math.max(a.rect.top, b.rect.top));
        if (overlapX > 4 && overlapY > 4) {
          issues.push({
            type: 'interactive_overlap',
            detail: `"${a.label}" overlaps "${b.label}" by ${Math.round(overlapX)}x${Math.round(overlapY)}px`,
          });
          if (issues.length >= 25) return issues;
        }
      }
    }
    return issues;
  });
}

async function runProbe(args) {
  let targetUrl = args.url;
  if (args.file) {
    const abs = path.resolve(args.file);
    if (!existsSync(abs)) throw new Error(`Local HTML file not found: ${abs}`);
    targetUrl = pathToFileURL(abs).href;
  }
  if (!targetUrl) {
    throw new Error('Provide either --url URL or --file PATH.');
  }

  let scriptPayload = {
    steps: [
      { action: 'auditLayout' },
      { action: 'screenshot', name: 'initial' },
    ],
  };
  if (args.script) {
    const raw = await readFile(path.resolve(args.script), 'utf-8');
    scriptPayload = JSON.parse(raw);
    const check = validateProbeScript(scriptPayload);
    if (!check.ok) {
      throw new Error(`Invalid probe script:\n  - ${check.errors.join('\n  - ')}`);
    }
  }

  const outDir = path.resolve(args.out);
  await mkdir(outDir, { recursive: true });

  const pw = loadPlaywright();
  const browser = await pw.chromium.launch({
    headless: !args.headed,
    channel: 'chromium',
  });
  const viewport = args.mobile ? { width: 390, height: 844 } : { width: 1280, height: 720 };
  const context = await browser.newContext({ viewport });
  const page = await context.newPage();

  const consoleErrors = [];
  const pageErrors = [];
  page.on('console', (msg) => {
    if (msg.type() === 'error') consoleErrors.push(msg.text().slice(0, 500));
  });
  page.on('pageerror', (err) => pageErrors.push(String(err.message || err).slice(0, 500)));

  const stepResults = [];
  const screenshots = [];
  let layoutIssues = [];
  let allPassed = true;

  try {
    await page.goto(targetUrl, { waitUntil: 'domcontentloaded', timeout: 15000 });
    await page.waitForLoadState('networkidle', { timeout: 5000 }).catch(() => {});

    for (const [idx, step] of scriptPayload.steps.entries()) {
      const t0 = Date.now();
      const entry = { index: idx, action: step.action, ok: true, durationMs: 0 };
      try {
        if (step.action === 'seed') {
          await page.evaluate((v) => {
            const h = window.__APP_TEST_HOOKS__ ?? window.__GAME_TEST_HOOKS__ ?? window.__THREE_GAME_TEST_HOOKS__;
            if (!h?.seed) throw new Error('seed hook not found on window.__APP_TEST_HOOKS__ or __GAME_TEST_HOOKS__');
            return h.seed(v);
          }, step.value);
        } else if (step.action === 'setClock') {
          await page.evaluate((v) => {
            const h = window.__APP_TEST_HOOKS__;
            if (!h?.setClock) throw new Error('setClock hook not found on window.__APP_TEST_HOOKS__');
            return h.setClock(v);
          }, step.value);
        } else if (step.action === 'setState') {
          entry.result = await page.evaluate((st) => {
            const h = window.__APP_TEST_HOOKS__ ?? window.__GAME_TEST_HOOKS__ ?? window.__THREE_GAME_TEST_HOOKS__;
            if (!h?.setState) throw new Error('setState hook not found');
            return h.setState(st);
          }, step.state);
        } else if (step.action === 'stepFrames') {
          entry.result = await page.evaluate(({ frames, keys }) => {
            const h = window.__GAME_TEST_HOOKS__ ?? window.__THREE_GAME_TEST_HOOKS__ ?? window.__APP_TEST_HOOKS__;
            if (!h?.stepFrames) throw new Error('stepFrames hook not found');
            return h.stepFrames(frames, keys || []);
          }, { frames: step.frames, keys: step.keys });
        } else if (step.action === 'click') {
          await page.locator(step.selector).first().click({ timeout: step.timeoutMs || 5000 });
        } else if (step.action === 'fill') {
          await page.locator(step.selector).first().fill(step.value, { timeout: step.timeoutMs || 5000 });
        } else if (step.action === 'press') {
          await page.keyboard.press(step.key);
        } else if (step.action === 'waitFor') {
          await page.locator(step.selector).first().waitFor({ state: 'visible', timeout: step.timeoutMs || 5000 });
        } else if (step.action === 'eval') {
          const val = await page.evaluate((expr) => {
            // eslint-disable-next-line no-eval
            return (0, eval)(`(${expr})`);
          }, step.expression);
          entry.result = val;
          if (Object.prototype.hasOwnProperty.call(step, 'expect')) {
            const matched = JSON.stringify(val) === JSON.stringify(step.expect);
            if (!matched) {
              entry.ok = false;
              entry.error = `Expected ${JSON.stringify(step.expect)}, got ${JSON.stringify(val)}`;
            }
          } else if (step.expectTruthy && !val) {
            entry.ok = false;
            entry.error = `Expected truthy result, got ${JSON.stringify(val)}`;
          }
        } else if (step.action === 'screenshot') {
          const safeName = String(step.name || `step-${idx}`).replace(/[^A-Za-z0-9._-]/g, '_');
          const shotPath = path.join(outDir, `${safeName}.png`);
          await page.screenshot({ path: shotPath, fullPage: Boolean(step.fullPage) });
          screenshots.push(shotPath);
          entry.path = shotPath;
        } else if (step.action === 'auditLayout') {
          const issues = await runDomLayoutAudit(page);
          layoutIssues = layoutIssues.concat(issues);
          entry.issueCount = issues.length;
          if (issues.length > 0 && !step.allowIssues) {
            entry.ok = false;
            entry.error = `${issues.length} layout/asset issue(s) detected`;
          }
        }
      } catch (err) {
        entry.ok = false;
        entry.error = String(err?.message || err);
      }
      entry.durationMs = Date.now() - t0;
      if (!entry.ok) allPassed = false;
      stepResults.push(entry);
    }
  } finally {
    await browser.close();
  }

  const ok = allPassed && consoleErrors.length === 0 && pageErrors.length === 0;
  const report = {
    ok,
    targetUrl,
    viewport,
    steps: stepResults,
    layoutIssues,
    consoleErrors,
    pageErrors,
    screenshots,
  };
  const reportPath = path.join(outDir, 'probe-report.json');
  await writeFile(reportPath, JSON.stringify(report, null, 2), 'utf-8');
  return { report, reportPath };
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  if (args.help) {
    console.log(USAGE);
    process.exit(0);
  }
  if (args.validateScript) {
    const raw = await readFile(path.resolve(args.validateScript), 'utf-8');
    const parsed = JSON.parse(raw);
    const result = validateProbeScript(parsed);
    if (args.json) {
      console.log(JSON.stringify(result, null, 2));
    } else if (result.ok) {
      console.log(`[OK] Probe script valid (${parsed.steps.length} step(s)).`);
    } else {
      console.error(`[FAIL] Probe script invalid:\n  - ${result.errors.join('\n  - ')}`);
    }
    process.exit(result.ok ? 0 : 1);
  }

  const { report, reportPath } = await runProbe(args);
  if (args.json) {
    console.log(JSON.stringify(report, null, 2));
  } else {
    const status = report.ok ? '[OK]' : '[FAIL]';
    console.log(
      `${status} app_probe finished (${report.steps.length} steps, ` +
      `${report.layoutIssues.length} layout issues, ${report.consoleErrors.length} console errors, ` +
      `${report.pageErrors.length} page errors). Report: ${reportPath}`
    );
  }
  process.exit(report.ok ? 0 : 1);
}

const isDirectRun = process.argv[1] && path.resolve(process.argv[1]) === path.resolve(new URL(import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1'));
if (isDirectRun) {
  main().catch((err) => {
    console.error(`[FAIL] ${err.message}`);
    process.exit(1);
  });
}
