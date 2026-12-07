# Practical notes from public tools

These are independently worded investigation guidance, not bundled implementations or game data. Verify each source's current version/license before using it. Platform examples do not establish that a particular ROM uses that format.

## Code investigation: map before disassembling

[Ghidra SuperH language definitions](https://github.com/NationalSecurityAgency/ghidra/blob/master/Ghidra/Processors/SuperH/data/languages/superh.ldefs) distinguish SH-1, SH-2 and SH-2A, including endianness. Select the actual processor, not a similar console's default. A loader's memory mapping matters as much as decoding instructions. Follow copied/relocated source and command producers before interpreting a runtime address as a ROM offset.

[Capstone](https://github.com/capstone-engine/capstone) is useful for bounded instruction inspection. Confirm actual backend/version support locally. Valid disassembly of arbitrary bytes is not proof of code. Follow reachable entries and data consumers, and retain only a behavioral/data specification in the independent implementation.

## Compression: the stream contract matters

The inspected [mdcomp Kosinski implementation](https://github.com/flamewing/mdcomp/blob/72c6df405a75d322c5b3722da46c3abb864d3793/src/lib/kosinski.cc) highlights descriptor ordering, refill, overlapping dictionary copies and distinct control outcomes. Check those separately; partial recognizable output can conceal a faulty parser. A moduled stream also needs its own framing/alignment.

The inspected [mdcomp Nemesis implementation](https://github.com/flamewing/mdcomp/blob/72c6df405a75d322c5b3722da46c3abb864d3793/src/lib/nemesis.cc) separates code-table decoding, run expansion, tile-count termination and an alternate XOR output mode. Random bitstream exhaustion is not a successful end. Derive the actual variant from the target's consumer.

Use confirmed public tools locally to cross-check output bytes, input consumption and sizes. Recompression alone does not validate your decoder. The [project license description](https://github.com/flamewing/mdcomp#license) distinguishes its assembly directory from the rest; inspect the specific file rather than assuming a single permission applies everywhere. No implementation from it is shipped here.

## Graphics: pixels are only one input

The inspected [ClownMapEd sprite composition](https://github.com/Clownacy/ClownMapEd/blob/14bf19402b7fc50081c97a8bced49528a5cd7eb7/sprite-frame.cpp) treats a frame as positioned pieces/tiles with palette selection, rather than one contiguous image. Its [tile rendering](https://github.com/Clownacy/ClownMapEd/blob/14bf19402b7fc50081c97a8bced49528a5cd7eb7/tile-manager.cpp) keeps palette-dependent appearance and transparency distinct from tile indices. Practical consequence: locate both artwork and its assembly/palette inputs before judging a failed decode. This editor is specialized; it is not evidence that another game shares its mapping format.

[SonLVL's indexed compositor](https://github.com/sonicretro/SonLVL/blob/3e57d00a9be8466c363939a08dbf0f6be4e18ae9/SonLVLAPI/BitmapBits.cs) exposes separate clipped composition and priority passes. Investigate transparent versus opaque background pixels, clipping and draw order when intact decoded art disappears or covers another layer. Do not assume one transparency rule applies to every plane or bitmap mode.

For the selected screen derive a local resource graph: art stream, decompression, pixel format, palette writes, map/pieces, destinations, visibility and state updates. Preserve original glyphs. Distinguish source width, framebuffer stride, visible origin, native pixel grid and display aspect. A source-faithful logo at the wrong origin still fails composition.

For geometry, determine whether records are vertices, commands, faces or instances. Stateful continuation can reorder/reuse vertices; in-range indices and correct counts cannot prove topology. Trace material/palette selection independently. Keep unknown scene identity unknown.

## Sound: measure timing and pitch separately

The inspected [libvgm player](https://github.com/ValleyBell/libvgm/blob/a6eed945ecf4e5a25cf82004779c6f7e4fd5c319/player/vgmplayer.cpp) separates log ticks, output samples and device rendering. Its [PWM core](https://github.com/ValleyBell/libvgm/blob/a6eed945ecf4e5a25cf82004779c6f7e4fd5c319/emu/cores/pwm.c) also contains a playback-rate default described as typical. Do not promote a player/core default into a fact about the cartridge. Identify each clock and derive the target's scheduling before comparing PCM or tuning pitch. Inspect individual core licenses before reuse; no core is bundled here.

Sample playback, tone synthesis, envelopes and sequence events may use distinct clocks. Correct speech does not validate synthesized music. For the same phrase compare event onsets, duration, fundamental frequencies and timbre separately. Similar duration with shifted notes suggests a different investigation from an early phrase ending; neither diagnoses a cause by itself.

Derive sample encoding/rate, loops or instrument/event timing from local evidence. Use actual output sample rate and retain fractional scheduling where needed. Do not advance musical events by render callbacks or change whole-game speed to tune pitch. A generated WAV preview does not prove live output; capture the running target and preserve honest capture-source details. Never substitute new tones when original audio is required.

## Presentation and controls after the original baseline

Preserve source-space composition before widening it. Expand world projection deliberately, scale overlays uniformly and anchor them by role. A stretched finished image is not widescreen rendering. Inspect newly exposed world edges, culling, sky and all relevant menus/HUD states. Keep authored extensions separate from original comparisons.

Use shared actions for keyboard/controller, distinct press edges and held values, verified mappings and releases on disconnect/focus loss. Exercise the actual menu-to-play-to-restart flow through the gamepad path. Enumeration proves connection only. Record whether evidence used physical input, an OS-level virtual device or a mock; mocked/internal state changes cannot prove public gameplay.
