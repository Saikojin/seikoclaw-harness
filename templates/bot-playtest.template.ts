import { expect, test } from '@playwright/test';

// Copy this file to tests/bot-playtest.spec.ts to enable automated web-game playtests.
// Prefers deterministic frame-indexed stepping (`stepFrames(frames, keys)`) over
// wall-clock timers so CI and local runs reproduce identical trajectories.
// Falls back to real keyboard holds when `stepFrames` is not exposed and records
// the mode explicitly in the attached JSON report.
//
// Compatible with window.__GAME_DIAGNOSTICS__ / window.__THREE_GAME_DIAGNOSTICS__
// and window.__GAME_TEST_HOOKS__ / window.__THREE_GAME_TEST_HOOKS__.

type BotSnapshot = {
  frame: number;
  score: number;
  complete: boolean;
  x: number;
  z: number;
};

type FrameInputStep = {
  keys: string[];
  /** Exact fixed-timestep frames to advance when `stepFrames` hook is available (at 60Hz, 60 = 1s). */
  frames: number;
  /** Wall-clock fallback duration in ms if `stepFrames` is not yet implemented. */
  fallbackMs: number;
};

// Adapt INPUT_SCRIPT to the target game's controls and level layout.
const INPUT_SCRIPT: FrameInputStep[] = [
  { keys: ['KeyW'], frames: 60, fallbackMs: 1000 },
  { keys: ['KeyA'], frames: 114, fallbackMs: 1900 },
  { keys: ['KeyD'], frames: 204, fallbackMs: 3400 },
  { keys: ['KeyW'], frames: 21, fallbackMs: 350 },
  { keys: ['KeyA'], frames: 204, fallbackMs: 3400 },
  { keys: ['KeyS'], frames: 102, fallbackMs: 1700 },
  { keys: ['KeyD'], frames: 204, fallbackMs: 3400 },
  { keys: ['KeyS'], frames: 21, fallbackMs: 350 },
  { keys: ['KeyA'], frames: 204, fallbackMs: 3400 },
];

test('bot playtest: deterministic input drives progress without errors', async ({ page }, testInfo) => {
  test.skip(
    testInfo.project.name !== 'desktop-chrome',
    'The bot uses keyboard input; exercise mobile touch controls in responsive specs.',
  );
  test.setTimeout(90_000);

  const pageErrors: string[] = [];
  const consoleErrors: string[] = [];
  page.on('pageerror', (error) => pageErrors.push(error.message));
  page.on('console', (message) => {
    if (message.type() === 'error') consoleErrors.push(message.text());
  });

  await page.goto('/');
  await page.waitForFunction(() => {
    const d = (window as any).__GAME_DIAGNOSTICS__ ?? (window as any).__THREE_GAME_DIAGNOSTICS__;
    return (d?.frame ?? 0) > 10;
  });

  const setup = await page.evaluate(async () => {
    const hooks = (window as any).__GAME_TEST_HOOKS__ ?? (window as any).__THREE_GAME_TEST_HOOKS__;
    if (!hooks || typeof hooks.seed !== 'function' || typeof hooks.setState !== 'function') {
      throw new Error('Bot playtests require seed and setState test hooks');
    }
    await hooks.seed(12345);
    const applied = await hooks.setState('active-play');
    if (!applied || applied.state !== 'active-play') {
      throw new Error('setState must acknowledge active-play');
    }
    return {
      state: applied.state,
      hasStepFrames: typeof hooks.stepFrames === 'function',
      hasOfflineAudio: typeof hooks.renderOfflineAudio === 'function',
    };
  });
  expect(setup.state, 'bot must start in the requested state').toBe('active-play');

  const sample = (): Promise<BotSnapshot | null> =>
    page.evaluate(() => {
      const d = (window as any).__GAME_DIAGNOSTICS__ ?? (window as any).__THREE_GAME_DIAGNOSTICS__;
      if (!d) return null;
      return {
        frame: d.frame,
        score: d.score,
        complete: Boolean(d.complete),
        x: d.player?.position?.x ?? 0,
        z: d.player?.position?.z ?? d.player?.position?.y ?? 0,
      };
    });

  const before = await sample();
  expect(before, 'diagnostics must be published before the bot can play').not.toBeNull();

  const snapshots: BotSnapshot[] = [before as BotSnapshot];
  let softlockWindows = 0;
  let distance = 0;
  let stepOfFirstScore = -1;

  for (const [index, step] of INPUT_SCRIPT.entries()) {
    if (setup.hasStepFrames) {
      await page.evaluate(
        ({ frames, keys }) => {
          const hooks = (window as any).__GAME_TEST_HOOKS__ ?? (window as any).__THREE_GAME_TEST_HOOKS__;
          hooks.stepFrames(frames, keys);
        },
        { frames: step.frames, keys: step.keys },
      );
    } else {
      for (const key of step.keys) await page.keyboard.down(key);
      await page.waitForTimeout(step.fallbackMs);
      for (const key of step.keys) await page.keyboard.up(key);
    }

    const snap = await sample();
    const prev = snapshots[snapshots.length - 1];
    if (snap) {
      const moved = Math.hypot(snap.x - prev.x, snap.z - prev.z);
      distance += moved;
      const progressed = snap.score > prev.score || (snap.complete && !prev.complete);
      if (progressed && stepOfFirstScore === -1) stepOfFirstScore = index;
      // Softlock signature: frames advance while held input neither moves player nor progresses objective.
      if (snap.frame > prev.frame && moved < 0.2 && !progressed) softlockWindows += 1;
      snapshots.push(snap);
    }
  }

  let offlineAudioReport: Record<string, unknown> | null = null;
  if (setup.hasOfflineAudio) {
    offlineAudioReport = await page.evaluate(async () => {
      const hooks = (window as any).__GAME_TEST_HOOKS__ ?? (window as any).__THREE_GAME_TEST_HOOKS__;
      return hooks.renderOfflineAudio(500);
    });
  }

  const after = snapshots[snapshots.length - 1];
  const report = {
    steppingMode: setup.hasStepFrames ? 'deterministic-stepFrames' : 'wall-clock-fallback',
    steps: INPUT_SCRIPT.length,
    framesAdvanced: after.frame - (before as BotSnapshot).frame,
    scoreBefore: (before as BotSnapshot).score,
    scoreAfter: after.score,
    complete: after.complete,
    distanceTravelled: Number(distance.toFixed(2)),
    stepOfFirstScore,
    softlockWindows,
    offlineAudio: offlineAudioReport,
    consoleErrors,
    pageErrors,
  };
  await testInfo.attach('bot-playtest-report', {
    body: JSON.stringify(report, null, 2),
    contentType: 'application/json',
  });

  expect(pageErrors, 'zero uncaught page errors').toEqual([]);
  expect(consoleErrors, 'zero console errors').toEqual([]);
  expect(report.framesAdvanced, 'simulation frames must advance during playtest').toBeGreaterThan(30);
  expect(report.distanceTravelled, 'player must move in response to scripted input').toBeGreaterThan(1.0);
  expect(report.softlockWindows, 'no sustained softlock windows').toBeLessThan(INPUT_SCRIPT.length);
  if (offlineAudioReport && typeof offlineAudioReport.clipped === 'boolean') {
    expect(offlineAudioReport.clipped, 'offline audio mix must not clip').toBe(false);
  }
});
