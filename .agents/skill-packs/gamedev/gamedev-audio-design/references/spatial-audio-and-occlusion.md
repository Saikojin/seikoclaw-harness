# Spatial Audio, Reverb Zones, Wall Occlusion & `ffmpeg` Prep

Turn flat stereo SFX into grounded 3D soundscapes across Web Audio (Three.js), Godot 4.7, Unity 6.3 LTS, Unreal Engine 5, and FMOD/Wwise.

> **Golden Rule for 3D SFX:** Spatialized 3D sources **must be mono** (`--mono`). Stereo files collapse panning and break HRTF azimuth cues. Keep stereo strictly for music, 2D UI, and non-positional ambience beds.

---

## 1. Automated Asset Prep with `ffmpeg` (`scripts/prep_audio_assets.py`)

Never import raw AI-generated or recorded clips with leading silence, inconsistent loudness, or clipped tails. Run the repo prep lever before engine import:

```bash
# 3D positional SFX variations (mono, silence-trimmed, -18 LUFS web / -24 LUFS PC, click-free micro-fades)
python scripts/prep_audio_assets.py assets/audio/raw/sfx \
  --out assets/audio/sfx --format ogg --mono --lufs -18 --max-duration-sec 1.5

# Looping ambience beds (stereo, preserves exact loop boundaries)
python scripts/prep_audio_assets.py assets/audio/raw/ambience \
  --out assets/audio/ambience --format ogg --loop --lufs -24
```

Equivalent standalone `ffmpeg` one-liner (trim head+tail silence + loudnorm + micro-fade + mono OGG):
```bash
ffmpeg -y -i raw_footstep_01.wav \
  -af "silenceremove=start_periods=1:start_threshold=-45dB:detection=peak,areverse,silenceremove=start_periods=1:start_threshold=-45dB:detection=peak,areverse,loudnorm=I=-18:TP=-1:LRA=11,afade=t=in:st=0:d=0.005" \
  -ac 1 -ar 44100 -c:a libvorbis -q:a 5 footstep_01.ogg
```

**Variation Pool Rule:** Generate or source **3–5 distinct takes** per repetitive action (footsteps, impacts, gunshots, reloads) and combine round-robin/non-repeating selection with `±4–6%` pitch jitter and `±1.5 dB` gain jitter.

---

## 2. Web Audio API (Three.js / Browser): HRTF 3D Audio, Occlusion & Reverb Zones

### A. Sync `AudioListener` to Camera Every Frame
```ts
const _fwd = new THREE.Vector3();
const _up = new THREE.Vector3();
const _pos = new THREE.Vector3();

export function syncAudioListener(ctx: AudioContext, camera: THREE.Camera): void {
  camera.getWorldPosition(_pos);
  camera.getWorldDirection(_fwd);
  _up.copy(camera.up).applyQuaternion(camera.quaternion).normalize();

  const l = ctx.listener;
  const t = ctx.currentTime;
  l.positionX.setTargetAtTime(_pos.x, t, 0.015);
  l.positionY.setTargetAtTime(_pos.y, t, 0.015);
  l.positionZ.setTargetAtTime(_pos.z, t, 0.015);
  l.forwardX.setTargetAtTime(_fwd.x, t, 0.015);
  l.forwardY.setTargetAtTime(_fwd.y, t, 0.015);
  l.forwardZ.setTargetAtTime(_fwd.z, t, 0.015);
  l.upX.setTargetAtTime(_up.x, t, 0.015);
  l.upY.setTargetAtTime(_up.y, t, 0.015);
  l.upZ.setTargetAtTime(_up.z, t, 0.015);
}
```

### B. 3D Emitter Graph with Wall Occlusion (`BiquadFilterNode`) + Reverb Send (`ConvolverNode`)
```
BufferSource → OcclusionLPF (BiquadFilter) → OcclusionGain → PannerNode (HRTF) ──┬──► DryBus ──► Master
                                                                                  └──► ReverbSendGain ──► ConvolverNode ──► Master
```

```ts
export interface SpatialEmitter {
  panner: PannerNode;
  lpf: BiquadFilterNode;
  occGain: GainNode;
  reverbSend: GainNode;
  updateOcclusion(occludedWalls: number, reverbWet: number): void;
}

export function createSpatialEmitter(
  ctx: AudioContext,
  dryBus: AudioNode,
  reverbBus: AudioNode,
  refDistance = 2.0,
  maxDistance = 40.0,
): SpatialEmitter {
  const lpf = ctx.createBiquadFilter();
  lpf.type = 'lowpass';
  lpf.frequency.value = 18000;
  lpf.Q.value = 0.7;

  const occGain = ctx.createGain();
  occGain.gain.value = 1.0;

  const panner = ctx.createPanner();
  panner.panningModel = 'HRTF';
  panner.distanceModel = 'inverse';
  panner.refDistance = refDistance;
  panner.maxDistance = maxDistance;
  panner.rolloffFactor = 1.2;

  const reverbSend = ctx.createGain();
  reverbSend.gain.value = 0.15;

  lpf.connect(occGain).connect(panner);
  panner.connect(dryBus);
  panner.connect(reverbSend).connect(reverbBus);

  return {
    panner,
    lpf,
    occGain,
    reverbSend,
    updateOcclusion(occludedWalls: number, reverbWet: number) {
      const t = ctx.currentTime;
      // 0 walls = 18 kHz open; 1 wall = 900 Hz muffled; 2+ walls = 420 Hz deep muffle
      const targetFreq = occludedWalls <= 0 ? 18000 : occludedWalls === 1 ? 900 : 420;
      const targetGain = occludedWalls <= 0 ? 1.0 : occludedWalls === 1 ? 0.52 : 0.25;
      lpf.frequency.setTargetAtTime(targetFreq, t, 0.06);
      occGain.gain.setTargetAtTime(targetGain, t, 0.06);
      reverbSend.gain.setTargetAtTime(reverbWet, t, 0.12);
    },
  };
}
```

**Raycast Wall Occlusion Cadence:** Cast 1 ray from listener to each active 3D emitter at **10–15 Hz** (staggered across frames, never every audio sample) against the static wall/occluder physics layer. Pass hit count into `updateOcclusion(...)`. Use `setTargetAtTime(..., 0.06)` so sudden doorway peeks never zipper-click.

---

## 3. Engine-Native Reverb Zones & Wall Occlusion

| Engine | 3D Positional Node | Reverb Zones | Wall Occlusion |
|---|---|---|---|
| **Godot 4.7** | `AudioStreamPlayer3D` (`attenuation_model = INVERSE_DISTANCE`, `attenuation_filter_cutoff_hz = 5000`) | Place `Area3D` with `reverb_bus_enabled = true`, `reverb_bus_name = &"CaveReverb"`, `reverb_bus_amount = 0.65`, `reverb_bus_uniformity = 0.4` | Staggered `intersect_ray` from `Camera3D` to emitter; lerp `AudioStreamPlayer3D.attenuation_filter_cutoff_hz` (`18000` → `800`) and `volume_db` (`0` → `-8`), or route through an `"OccludedSFX"` bus with `AudioEffectLowPassFilter` |
| **Unity 6.3 LTS** | `AudioSource` (`spatialBlend = 1.0f`, `rolloffMode = Logarithmic`) | Add `AudioReverbZone` (`minDistance`, `maxDistance`, `reverbPreset = Cave / Hallway / Alley`) | Attach `AudioLowPassFilter` to emitter; `Physics.RaycastNonAlloc` on Wall layer at 10 Hz → `Mathf.Lerp(lpf.cutoffFrequency, occluded ? 850f : 22000f, dt * 10f)` |
| **Unreal 5.5–5.8** | `UAudioComponent` + `USoundAttenuation` asset | Place `AAudioVolume` with `ReverbSettings` (`bApplyReverb = true`, `ReverbEffect`, `Volume`, `FadeTime = 0.5`) | Enable `bEnableOcclusion = true` in `USoundAttenuation` (`OcclusionTraceChannel = ECC_Visibility`, `OcclusionLowPassFilterFrequency = 850.0f`, `OcclusionVolumeAttenuation = 0.45f`, `OcclusionInterpolationTime = 0.15f`) |
| **FMOD / Wwise** | 3D Spatializer / 3D Position | Trigger Snapshot (`snapshot:/Reverb_Cathedral`) or Auxiliary Send on zone overlap | Drive local RTPC / Parameter `"Occlusion"` (`0.0..1.0`) from staggered engine raycasts; bind to LPF cutoff + send gain curve inside middleware |

---

## 4. Verification Checklist

- [ ] Every 3D SFX clip is **mono**, trimmed of leading silence (`< 5 ms` onset), and normalized within target LUFS (`±2 dB`).
- [ ] Walking behind a thick wall audibly muffles the emitter (`< 1 kHz` LPF) and attenuates volume smoothly with zero clicking.
- [ ] Entering a cave/hallway/exterior zone crossfades reverb wet level without clipping Master (`<= -1 dBTP`).
- [ ] Rapid repeated impacts (footsteps, hits) never sound robotic (pool of `>= 3` takes + pitch/gain variance).
