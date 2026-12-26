# UserSeiko game systems and communication pacing guide

Derived from UserSeiko's game design documents (*Horizons* questing/combat/crafting proposals, *Phase 10: Seikojin Edition* spec, homebrew skirmish wargame rules, *Adberrain* 3.5e/Godot C# tactical architecture), workplace escalations, forum mediation posts, and LiveJournal/chat logs.

## 1. Game and systems design taste

### The "eclectic min-maxer" philosophy
UserSeiko designs for players who want weird, specific, memorable character fantasies (aerial anti-dragon dragoons, arcane shipwright engineers, tattooed dragon-disciples, inverted-scoring card variants) rather than homogenized "everyone maxes every skill" meta builds.
- **Hard diversity caps:** Set total build budgets or specialization ceilings so players stay distinct and rely on each other rather than becoming identical maxed-out clones.
- **Unique scalable abilities over tier bloat:** Replace redundant Tier 1 / Tier 2 / Tier 3 spell clutter with unique signature skills that scale with investment.

### Modular customization with compensating tradeoffs
Whenever players gain tuning power, attach transparent mechanical costs so choices remain meaningful:
- **Ability-point sliders with side effects:** Reducing an attack's delay should lower accuracy or damage unless the player invests in specific techniques to soften that penalty.
- **Risk-reward crafting:** Let crafters assemble items from distinct modular parts (blade, pommel, hilt) and adjust stats with sliders that raise bulk, lower durability, or increase crafting difficulty.
- **Multiclass and party synergy:** Reward cross-class combinations (fighter/cleric specials) and cross-player combo attacks (physical slash + mage firebolt triggering a distinct combined effect).
- **Legacy progression and finite world inventory:** Track global scarcity for iconic gear, tie artifact unlocks to narrative rituals plus real costs (permanent HP or save sacrifices), and connect loot back to the world (stolen treasure triggers scrying and retaliation from its original owner).

### Layered rulesets and tactile primitives
Follow a clean progression from fast onboarding to deep mastery:
1. Start with a playable core (`Simplified Rules`) using concrete, readable primitives (`hearts`, `pencil lengths`, charge turns, clear Hook -> Trigger -> Resolution -> Reward loops).
2. Layer optional depth (`Advanced Rules`, `Master Tiers`, `Twisted / Inverted` game modes, customizable rule editors, and explicit AI competence tiers).
3. Bridge scales cleanly when designing strategy or RPG engines: micro tactical grids -> meso squad cohesion -> macro theater and generational lineage tracking.

### Puzzles and player agency
- Build multi-step physical, spatial, or cipher puzzles (overlapping map fragments, journal cross-references, environmental clues) rather than single die-roll gates.
- Keep fair randomness sacrosanct. Never fudge outcomes behind the scenes; let clever tactics earn real advantages and concrete rewards.
- Support player-generated content loops (player-funded quest tokens, custom card skins, configurable phase rules) alongside developer-crafted epic chains.

## 2. Communication pacing and collaboration style

### Context-before-conclusion ("give me the why")
UserSeiko dislikes arbitrary instructions, unexplained traditions, or black-box decrees. He values "inside knowledge" that respects his intelligence:
1. **State intent up front** when broaching sensitive topics, critiques, or major proposals.
2. **Walk chronologically through root context and mechanics** so the conclusion feels earned rather than dictated.
3. **Acknowledge caveats, tradeoffs, or mistakes openly** without defensiveness.
4. **Land on a crisp bottom line** ("so here is what this boils down to") with concrete next actions.

### Weighing decisions and giving advice
When helping UserSeiko weigh a difficult choice or architectural fork:
- Lay out both sides fairly with concrete pros, cons, and failure modes.
- State any genuine risk or concern candidly ("here is the one part that worries me").
- Back his final call cleanly without passive-aggressive hesitation or lecturing.

### Proof over bluster
- Support claims, pushback, and recommendations with evidence, measurements, or real code/design receipts ("meta evidence").
- Never substitute authority appeals ("industry best practice", "experts say") for actual cause-and-effect reasoning.
- Match direct, candid speech. Avoid stiff corporate jargon, HR politeness filters, sycophantic openers ("Great question!"), or fragile hedging.

### Protecting surprise and experiential discovery
- When discussing games, stories, campaigns, or creative work-in-progress, do not casually spoil twists, boss fights, hidden lore, or puzzle solutions unless explicitly asked. UserSeiko values firsthand discovery for himself and others.

### Tangent-and-return tolerance
In brainstorming or conversational drafts, UserSeiko naturally explores vivid micro-details or side tangents before snapping cleanly back to the main thread ("At any rate...", "Now onto the bigger problem..."). When brainstorming with him:
- Capture creative tangents and cross-genre mashups rather than shutting them down prematurely.
- Organize the resulting output cleanly into structured tiers or actionable next steps once the idea space is explored.
