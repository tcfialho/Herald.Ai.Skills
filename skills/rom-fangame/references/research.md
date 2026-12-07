# Prepare the investigation

The outputs of this stage are a concrete task, a short reference inventory and a tool decision. Do not start building a generic game before understanding the target.

## Visual and audio orientation

Search with the verified title AND platform AND requested state. Useful query shapes:

- `"<title>" "<platform>" boot logo title screen gameplay`
- `"<title>" "<platform>" menu character course select screenshot`
- `"<title>" "<region/revision>" longplay opening sound`

Inspect the page/video to check platform, actual in-game content and sequence context. Exclude box art, promotional renders, fan art, remasters, arcade versions and similarly named ports. Search thumbnails and generated captions can misidentify all of these. Refine queries with the missing state and exclusions instead of accepting the first attractive result.

Record URL, credited source, platform/version, depicted state, timestamp for video, and uncertainty. Identify the visual components expected in that state: logo shape, original lettering, background layers, menu choices, highlight and transitions. This inventory detects a completely wrong direction early; it does not supply recovered asset bytes or numerical layout values.

Keep orientation references separate from acceptance evidence and runtime assets. Web images may be cropped, stretched, filtered or captured from another region. They cannot justify exact colors, coordinates or timing. Use a matched original-runtime comparison for acceptance, respecting workspace restrictions. Never trace/download a logo into the game as a substitute for ROM investigation. Do not bundle reference media in the skill.

## Find the missing capability

State the question first, then search official repositories with queries such as:

| Need | Search shape | Check before choosing |
|---|---|---|
| Code references/loader | `<processor> disassembler github`, `<platform> ghidra loader github` | Exact CPU variant, endianness, raw-image mapping, relocation/banks, headless export. |
| Unknown packed art | `<platform> tile viewer github`, `<format> graphics decoder github` | Packed versus planar, bit depth, palette import, map/sprite assembly, transparency. |
| Suspected compression | `<format> decompressor github` | Confirmed format/variant, consumed input, output size, module alignment, termination and malformed input. |
| Audio investigation | `<chip> <format> player analyzer github` | Event stream versus samples, supported chip/version, clocks, dump and PCM export. |
| Original comparison | `<platform> emulator deterministic input screenshot audio github` | Correct platform support, reproducible reset/input, native capture, audio capture and permitted use. |

Read README limitations, relevant CLI/help and the implementation of the operation you need. Marketing support lists are insufficient. A tile viewer may not decompress anything; a sprite editor may expect extracted resources and game-specific mappings; a loader for a sibling console may map memory incorrectly. A processor constant in a Python package does not prove the installed backend works. Check the actual installed version and a known bounded instruction sample.

For each selected tool record official repository, exact revision/release, license, relevant operation, dependencies, local location and observed capability. Prefer a portable build or local environment over global setup. Verify downloaded artifacts against upstream hashes when available. Preserve license notices; do not copy code into the skill merely because the repository is public. If no runtime tool is needed, record the inspected source section and distill the format/workflow facts in your own words.

## Read for method, not for a ready-made solution

Inspect the smallest path implementing import/decode/composition/export. Extract answers to:

1. What distinct inputs does the tool require besides raw bytes?
2. What state survives between records, frames or channels?
3. How are size, termination, transparency, priority and invalid data handled?
4. Which assumptions are platform facts, format variants or game-specific settings?
5. What observable output could independently check this interpretation?

Record a short local decision: question, source/revision/section, insight, how to verify it on this ROM. Then perform that bounded probe. Do not copy a proprietary routine, licensed implementation or another game's address catalog into an independent decoder. Public tool output can check a format interpretation; the target's loader must still establish where and how that format is used.

Stop researching tools once the next probe is supported. Build a small contact sheet from locally decoded candidates when useful, labeled by source span and proposed format. Recognizable fragments suggest a hypothesis; loader references establish their role. Never choose the prettiest output among arbitrary decoders as proof.
