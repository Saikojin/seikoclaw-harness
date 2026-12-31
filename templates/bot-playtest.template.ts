import { expect, test } from '@playwright/test';

// Copy this file to tests/bot-playtest.spec.ts to enable automated web-game playtests.
// Supports TWO execution modes:
//   1. Goal-Seeking NavMesh / Waypoint Bot (preferred when `getNavPath` or `getObjectives`
//      is exposed on `__GAME_TEST_HOOKS__`): navigates dynamically from spawn to goal,
//      captures a diagnostic screenshot + world coordinates + blocking collider name
//      every time the bot gets stuck, and logs sustained frame-time metrics (p95 ms).
//   2. Deterministic Scripted Input Fallback (`stepFrames(frames, keys)` or keyboard holds).
//
// Compatible with window.__GAME_DIAGNOSTICS__ / window.__THREE_GAME_DIAGNOSTICS__
// and window.__GAME_TEST_HOOKS__ / window.__THREE_GAME_TEST_HOOKS__.

type Vec3 = { x: number; y: number; z: number };

type BotSnapshot = {
  frame: number;
  score: number;
  complete: boolean;
  x: number;
  y: number;
  z: number;
  yaw: number;
  frameTimeMs: number | null;
  nearestObstacle: string | null;
};

type StuckSpot = {
  index: number;
  frame: number;
  position: Vec3;
  targetWaypoint: Vec3 | null;
  nearestObstacle: string | null;
  screenshot: string;
};

type FrameInputStep = {
  keys: string[];
  /** Exact fixed-timestep frames to advance when `stepFrames` hook is available (at 60Hz, 60 = 1s). */
  frames: number;
  /** Wall-clock fallback duration in ms if `stepFrames` is not yet implemented. */
  fallbackMs: number;
};

// Optional performance ceiling for sustained real-GPU runs (set via env or override per project).
const MAX_P95_FRAME_MS = Number(process.env.BOT_MAX_P95_FRAME_MS ?? '25');
const MAX_NAV_STEPS = Number(process.env.BOT_MAX_NAV_STEPS ?? '60');
const STUCK_DISPLACEMENT_M = 0.2;

// Adapt INPUT_SCRIPT to the target game's controls when NavMesh/objective hooks are not exposed.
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

function computeKeysToward(pos: Vec3, target: Vec3): string[] {
  const dx = target.x - pos.x;
  const dz = target.z - pos.z;
  const keys: string[] = [];
  if (Math.abs(dx) > 0.25) keys.push(dx > 0 ? 'KeyD' : 'KeyA');
  if (Math.abs(dz) > 0.25) keys.push(dz > 0 ? 'KeyS' : 'KeyW');
  return keys.length > 0 ? keys : ['KeyW'];
}

function percentile(values: number[], p: number): number | null {
  if (values.length === 0) return null;
  const sorted = [...values].sort((a, b) => a - b);
  const idx = Math.min(sorted.length - 1, Math.ceil((p / 100) * sorted.length) - 1);
  return Number(sorted[idx].toFixed(2));
}

test('bot playtest: goal-seeking or deterministic input drives progress, logs stuck spots & FPS', async ({ page }, testInfo) => {
  test.skip(
    testInfo.project.name !== 'desktop-chrome',
    'The bot uses keyboard input; exercise mobile touch controls in responsive specs.',
  );
  test.setTimeout(120_000);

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
      hasNavPath: typeof hooks.getNavPath === 'function',
      hasObjectives: typeof hooks.getObjectives === 'function',
      hasStepBotToward: typeof hooks.stepBotToward === 'function',
      hasOfflineAudio: typeof hooks.renderOfflineAudio === 'function',
    };
  });
  expect(setup.state, 'bot must start in the requested state').toBe('active-play');

  const sample = (): Promise<BotSnapshot | null> =>
    page.evaluate(() => {
      const d = (window as any).__GAME_DIAGNOSTICS__ ?? (window as any).__THREE_GAME_DIAGNOSTICS__;
      const hooks = (window as any).__GAME_TEST_HOOKS__ ?? (window as any).__THREE_GAME_TEST_HOOKS__;
      if (!d) return null;
      const obstacle = typeof hooks?.getNearestObstacle === 'function' ? hooks.getNearestObstacle() : null;
      return {
        frame: d.frame,
        score: d.score ?? 0,
        complete: Boolean(d.complete),
        x: d.player?.position?.x ?? 0,
        y: d.player?.position?.y ?? 0,
        z: d.player?.position?.z ?? d.player?.position?.y ?? 0,
        yaw: d.player?.rotation?.y ?? 0,
        frameTimeMs: typeof d.frameTimeMs === 'number' ? d.frameTimeMs : (typeof d.renderer?.frameTimeMs === 'number' ? d.renderer.frameTimeMs : null),
        nearestObstacle: obstacle ? (typeof obstacle === 'string' ? obstacle : JSON.stringify(obstacle)) : null,
      };
    });

  const nextWaypoint = async (): Promise<Vec3 | null> =>
    page.evaluate(() => {
      const hooks = (window as any).__GAME_TEST_HOOKS__ ?? (window as any).__THREE_GAME_TEST_HOOKS__;
      if (typeof hooks?.getNavPath === 'function') {
        const path = hooks.getNavPath();
        if (Array.isArray(path) && path.length > 0) return path[0];
      }
      if (typeof hooks?.getObjectives === 'function') {
        const objs = hooks.getObjectives();
        const active = Array.isArray(objs) ? objs.find((o: any) => !o.completed) : null;
        if (active?.position) return active.position;
      }
      return null;
    });

  const before = await sample();
  expect(before, 'diagnostics must be published before the bot can play').not.toBeNull();

  const snapshots: BotSnapshot[] = [before as BotSnapshot];
  const stuckSpots: StuckSpot[] = [];
  const frameTimesMs: number[] = [];
  if (before?.frameTimeMs != null) frameTimesMs.push(before.frameTimeMs);

  let softlockWindows = 0;
  let distance = 0;
  let stepOfFirstScore = -1;
  const useNavMode = setup.hasNavPath || setup.hasObjectives;
  const totalIterations = useNavMode ? MAX_NAV_STEPS : INPUT_SCRIPT.length;

  for (let index = 0; index < totalIterations; index++) {
    const prev = snapshots[snapshots.length - 1];
    if (prev.complete) break;

    let activeWaypoint: Vec3 | null = null;
    let keys: string[] = [];
    let stepFrames = 30;
    let fallbackMs = 500;

    if (useNavMode) {
      activeWaypoint = await nextWaypoint();
      if (!activeWaypoint) break;
      keys = computeKeysToward({ x: prev.x, y: prev.y, z: prev.z }, activeWaypoint);
    } else {
      const step = INPUT_SCRIPT[index];
      keys = step.keys;
      stepFrames = step.frames;
      fallbackMs = step.fallbackMs;
    }

    if (useNavMode && setup.hasStepBotToward && activeWaypoint) {
      await page.evaluate(
        ({ target, frames }) => {
          const hooks = (window as any).__GAME_TEST_HOOKS__ ?? (window as any).__THREE_GAME_TEST_HOOKS__;
          hooks.stepBotToward(target, frames);
        },
        { target: activeWaypoint, frames: stepFrames },
      );
    } else if (setup.hasStepFrames) {
      await page.evaluate(
        ({ frames, keys: stepKeys }) => {
          const hooks = (window as any).__GAME_TEST_HOOKS__ ?? (window as any).__THREE_GAME_TEST_HOOKS__;
          hooks.stepFrames(frames, stepKeys);
        },
        { frames: stepFrames, keys },
      );
    } else {
      for (const key of keys) await page.keyboard.down(key);
      await page.waitForTimeout(fallbackMs);
      for (const key of keys) await page.keyboard.up(key);
    }

    const snap = await sample();
    if (!snap) continue;
    if (snap.frameTimeMs != null) frameTimesMs.push(snap.frameTimeMs);

    const moved = Math.hypot(snap.x - prev.x, snap.z - prev.z);
    distance += moved;
    const progressed = snap.score > prev.score || (snap.complete && !prev.complete);
    if (progressed && stepOfFirstScore === -1) stepOfFirstScore = index;

    // Stuck-spot signature: frames advance while input neither moves player nor progresses objective.
    if (snap.frame > prev.frame && moved < STUCK_DISPLACEMENT_M && !progressed) {
      softlockWindows += 1;
      const shotPath = testInfo.outputPath(`stuck-spot-${stuckSpots.length + 1}.png`);
      await page.screenshot({ path: shotPath });
      await testInfo.attach(`stuck-spot-${stuckSpots.length + 1}`, {
        path: shotPath,
        contentType: 'image/png',
      });
      stuckSpots.push({
        index,
        frame: snap.frame,
        position: { x: Number(snap.x.toFixed(2)), y: Number(snap.y.toFixed(2)), z: Number(snap.z.toFixed(2)) },
        targetWaypoint: activeWaypoint,
        nearestObstacle: snap.nearestObstacle,
        screenshot: shotPath,
      });
    }
    snapshots.push(snap);
  }

  let offlineAudioReport: Record<string, unknown> | null = null;
  if (setup.hasOfflineAudio) {
    offlineAudioReport = await page.evaluate(async () => {
      const hooks = (window as any).__GAME_TEST_HOOKS__ ?? (window as any).__THREE_GAME_TEST_HOOKS__;
      return hooks.renderOfflineAudio(500);
    });
  }

  const after = snapshots[snapshots.length - 1];
  const p95FrameTimeMs = percentile(frameTimesMs, 95);
  const avgFrameTimeMs =
    frameTimesMs.length > 0
      ? Number((frameTimesMs.reduce((a, b) => a + b, 0) / frameTimesMs.length).toFixed(2))
      : null;

  const report = {
    botMode: useNavMode ? 'navmesh-goal-seeking' : 'deterministic-scripted',
    steppingMode: setup.hasStepFrames || setup.hasStepBotToward ? 'deterministic-stepFrames' : 'wall-clock-fallback',
    stepsExecuted: snapshots.length - 1,
    framesAdvanced: after.frame - (before as BotSnapshot).frame,
    scoreBefore: (before as BotSnapshot).score,
    scoreAfter: after.score,
    complete: after.complete,
    distanceTravelled: Number(distance.toFixed(2)),
    stepOfFirstScore,
    softlockWindows,
    stuckSpots,
    performance: {
      samples: frameTimesMs.length,
      avgFrameTimeMs,
      p95FrameTimeMs,
      maxAllowedP95FrameTimeMs: MAX_P95_FRAME_MS,
    },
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
  expect(report.distanceTravelled, 'player must move in response to bot input').toBeGreaterThan(1.0);
  expect(report.softlockWindows, `bot hit stuck spots: ${JSON.stringify(stuckSpots)}`).toBeLessThan(
    Math.max(3, Math.floor((snapshots.length - 1) * 0.5)),
  );
  if (p95FrameTimeMs !== null) {
    expect(p95FrameTimeMs, `p95 frame time ${p95FrameTimeMs}ms exceeded ${MAX_P95_FRAME_MS}ms budget`).toBeLessThanOrEqual(
      MAX_P95_FRAME_MS,
    );
  }
  if (offlineAudioReport && typeof offlineAudioReport.clipped === 'boolean') {
    expect(offlineAudioReport.clipped, 'offline audio mix must not clip').toBe(false);
  }
});
