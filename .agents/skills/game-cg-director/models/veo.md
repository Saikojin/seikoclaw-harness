# Veo model profile (Gemini / Google Veo 3)

```json machine-checks
{"model":"veo","min_duration_sec":4,"max_duration_sec":8,"max_reference_images":3,"max_reference_videos":0,"max_reference_audio":0,"max_reference_files":3}
```

## Limits

- Output: 4–8 seconds (standard durations: 4, 6, or 8 seconds; default 6–8 seconds depending on scene beat count).
- Aspect ratios: `16:9` (cinematic landscape default) or `9:16` (vertical promo).
- Base modes: `text_to_video` (T2VA), `first_frame_to_video` (I2VA), `first_last_frame_to_video` (FL2VA).
- Reference mode (`reference_to_video` / Ref2VA): up to 3 reference images (`reference_image_paths`) for subject/character/style consistency; do not pass `reference_video_paths` or `reference_audio_paths`.

## Language and Prompt Dialect

Write the complete prompt in clear, concrete, production-ready English prose structured as one cohesive director's paragraph (or clearly separated beat sentences) covering:

1. **Shot Framing & Camera Movement**: Explicit lens/shot size (e.g., wide establishing, low-angle tracking, rapid whip-pan), camera motion trajectory, and spatial orientation.
2. **Subject Continuity & Performance Beats**: Exact recurring visual anchors (silhouette, wardrobe, colors, props) and chronological physical action (`start → preparation → action → reaction → end`).
3. **Environment, Lighting & Surface Materiality**: Concrete atmosphere, light direction, color temperature, particles, and weather cues matching `art/BAR.md`.
4. **Native Audio, Dialogue & Music Cues**: Veo 3 synthesizes synchronized native audio directly from prompt prose. Explicitly specify diegetic SFX (footsteps, impacts, cloth, ambient room tone), spoken lines verbatim in quotes with speaker delivery (e.g., `The knight whispers sharply, "Hold the gate."`), and optional non-diegetic score direction.

## Mode-Specific Rules

- **T2VA (`text_to_video`)**: Establish all recurring visual anchors, lighting, and soundscape explicitly without referencing external files.
- **I2VA (`first_frame_to_video`)**: Treat `first_frame_path` as exact frame `t=0`. Describe only the motion, camera evolution, lighting shift, and audio unfolding *from* that exact starting frame; do not contradict visible elements in the first frame.
- **FL2VA (`first_last_frame_to_video`)**: Treat `first_frame_path` as `t=0` and `last_frame_path` as the final frame. Specify the physically coherent camera and character transition connecting the two endpoints smoothly across `duration_sec`.
- **Ref2VA (`reference_to_video`)**: Preserve the identity, costume, and silhouette of the 1–3 supplied reference images while placing them into the directed action, lighting, and camera move.

## Hygiene Rules

- Never mention model names (`Veo`, `Gemini`, `Google`), skill names, JSON keys, or prompt-meta labels inside `prompt`.
- Keep every beat achievable within 4–8 seconds (1–2 clean shots max; avoid rapid multi-cut montages inside an 8-second clip).
