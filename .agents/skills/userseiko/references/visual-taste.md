# UserSeiko visual taste guide

Derived from 372 unique artworks spanning two decades across original illustrations, digital painting, CG/photo composites, black-velvet and colored-pencil work, heraldic emblems, and pencil scans.

## 1. Color architecture

Quantitative analysis across the full portfolio shows a consistent warm-to-cool ratio near 58% warm to 42% cool, anchored by dark grounds and saturated jewel accents rather than neutral mid-tones.

### Core palette tokens

| Role | Name | Hex anchors | Usage guidance |
|---|---|---|---|
| Ground / Void | Obsidian Velvet | `#0B0C10`, `#121218` | Primary dark backgrounds, UI surfaces, frame mattes, night voids |
| Ground / Drama | Crimson Cloud | `#2A090B`, `#5C0F14` | Atmospheric battle backdrops, boss/danger accents, textured dark fills |
| Ground / Cosmos | Midnight Indigo | `#101838`, `#1A2B5C` | Night skies, moonlit water, deep-space backdrops, shadow tones |
| Primary Warm | Goldenrod and Amber | `#D9A520`, `#EEDB82`, `#C46A2B` | Metallic filigree, warm reflections, sunlight, runes, brass gearwork |
| Primary Cool | Cobalt and Teal | `#22559C`, `#2E8FA8`, `#50B0D0` | Moonlight, ocean currents, steel reflections, cool rim light |
| Signature Accent 1 | Venom Emerald / Chartreuse | `#2F8F46`, `#7ED321`, `#48C758` | Dragon breath, foliage, hooded cloaks, glowing eyes, arcane energy |
| Signature Accent 2 | Royal Violet / Orchid | `#5B2C8E`, `#A84EC2`, `#D86AD8` | Capes, cosmic nebulae, wing-tip gradients, cybernetic line overlays |
| Signature Accent 3 | Electric Cyan Glow | `#50D0F0`, `#8EF0FF` | Weapon edges, glowing eyes, geometric HUD/sigil bars, ice/arcane highlights |

Note on warm gold: the user explicitly computed normalized RGB values for Goldenrod (`#DAA520`), Light Goldenrod (`#EEDD82`), and pure Gold (`#FFD700`) for blessed/crafted fantasy accents. Favor warm metallic golds over brassy brown or flat yellow.

### Proven color pairings
1. **Emerald / Chartreuse + Royal Purple / Magenta on Obsidian:** High-drama fantasy signature (e.g., lime tunic and royal indigo cape over mottled crimson-black; green dragon with violet ear frills on black velvet; lime-hooded winged warrior over an orchid wash).
2. **Burnt Amber / Copper + Midnight Indigo / Teal:** Melancholic and atmospheric contrast (moonlit coastal waves reflecting coral and gold; orange-rust wasteland survivor beneath a deep cobalt night sky and silver spirit).
3. **Alabaster / Monochrome + Single Electric Iridescence:** Pale stone, graphite, or black-and-white figures broken by glowing cyan eyes, lilac-lime body runes, or cyan-to-violet feathered wing tips.
4. **High-Saturation Jewel Mandalas on Pitch Black:** Black-velvet poster contrast where turquoise, magenta, amber, and emerald pop sharply off matte black.

### Visual color rules to avoid
- Do not default to muted beige, warm greige, or desaturated corporate pastel palettes.
- Do not leave large white negative spaces in finished scenes unless rendering clean black-ink line art or heraldic emblems.
- Do not let dark modes collapse into muddy low-contrast gray; keep ink outlines, rim highlights, or jewel focal points crisp.

## 2. Compositional grammar

1. **Dynamic diagonal sightlines.** Slice compositions across strong diagonals using long weapons (greatswords, double-headed axes, scythes), energy beams, sweeping wings, capes, or slanting forest light shafts.
2. **Monumental scale contrast.** Pair tiny, grounded human figures or coastal towns against towering dragons, looming deities, or massive cosmic anomalies to communicate awe and danger immediately.
3. **Dual-layer emotional storytelling (ghosted backdrop).** Place a clear foreground character in quiet grief, stillness, or coiled action while a larger, translucent, or spectral figure, memory, or sky motif rises behind them. This recurring structure appears in both early digital collages and recent hand-drawn ink-and-marker pieces.
4. **Symmetrical calligraphic heraldry and mandalas.** For icons, logos, emblems, crests, and tattoos, favor razor-sharp black-and-white symmetry with flame-licked feathers, sweeping tapered curves, phoenix/raven silhouettes, or tight concentric geometric mandalas.
5. **Widescreen banners and cyber-sigil framing.** UserSeiko frequently composes in wide cinematic aspect ratios and horizontal banners, anchoring an off-center character focal point against geometric neon crossbars, diagonal grid slices, or layered typography.
6. **Expressive negative-space silhouettes.** Strong outer silhouettes matter first; horns, swept-back hair, splayed wings, tails, and oversized weapons should read cleanly even in flat silhouette.

## 3. Linework, rendering, and stylization

- **Line aesthetic:** Hybrid of 1990s/2000s action anime (sharp angular hair, expressive eyes, clean kinetic poses influenced by Dragon Ball Z, Trigun, Cowboy Bebop, and Final Fantasy VI) fused with classic Western tabletop fantasy illustration and comic-ink weight.
- **Shading blend:** Crisp dark ink outlines paired with smooth airbrushed or cel-plus-soft tonal gradients and bright specular rims on blades, armor, and energy arcs.
- **Ornamental density:** Reward close inspection with tactile surface detail. Add body tattoos, rune-etched blades, chest filigree, layered scales, feathered wing tiers, stitched leather, or exposed brass clockwork gears mounted onto organic anatomy.
- **Lighting drama:** Favor backlighting, moonlight halos, diagonal forest god-rays, underlit flames, and self-luminous eyes, runes, or weapon trails.

## 4. Subject archetypes and motifs

- **Dragons as apex icons:** Sleek, horned, sinuous, elemental, or cosmic dragons rendered with menace and majesty, never dumbed down into goofy cartoon mascots.
- **Monstrous and hybrid anti-heroes:** Tieflings, dragonborn, horned dark angels, battle-scarred warriors, hooded winged scythe-bearers, sharp-eyed elves, and weathered post-apocalyptic survivors.
- **Sacred meets dark meets magitek:** Feathered angel wings bolted with brass gears, knight plate paired with a glowing-eye biomechanical bone trophy, ancient stone deities ringed by glowing planar glyphs, fantasy barbarians framed by neon cyber-crossbars.
- **Sincere warmth as counterbalance:** Alongside heavy dark-fantasy drama, UserSeiko keeps space for genuine warmth and playful humor: affectionate family and pet portraits, goofy D&D party gags, whimsical starry illustrations, and tongue-in-cheek visual puns.

## 5. Applying visual taste to UI, web, and 3D work

- **Web and app UI:** Default to tiered obsidian dark surfaces (`#0B0C10` canvas, `#13151D` panel, `#1C1F2B` elevated modal) with subtle translucent borders, warm goldenrod/amber primary actions or highlights, electric cyan or emerald status cues, and crisp optical typography. Never flatten hierarchy into bland gray-on-gray.
- **Game art and 3D lookdev:** Emphasize bold silhouette readability, strong rim lighting, dark atmospheric backdrops with luminous focal emissives (runes, eyes, arcane edges), metallic-organic material contrasts, and ornamental surface storytelling.
- **Logos, badges, and iconography:** Lean toward crisp, sharp-tapered calligraphic curves, wing/flame/geometric symmetry, and high contrast that reads cleanly at both small badge size and full banner scale.
