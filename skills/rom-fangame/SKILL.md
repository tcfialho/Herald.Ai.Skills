---
name: rom-fangame
description: Research a supplied game ROM and reconstruct its requested screens, scenes or playable slice as an independent high-level game. Use tool research, visual orientation, local derivation and comparison with the original. Not an emulator or a proprietary-code translation workflow.
---

# Research before reconstruction

Produce the original content and behavior requested by the user. Keep the skill generic: no bundled game data, recovered code, addresses, extractors or solution manifests. The investigation and derived content stay local.

## 1. Define the job

Read workspace instructions and inspect existing work before editing. Identify and hash the ROM; distinguish its title, platform, region and revision from similarly named ports. Write a short checklist and a local task record containing:

- the full requested deliverable and the first independently checkable milestone;
- the actual build/launch target and output workspace;
- available original-runtime checker and permitted observations;
- completion evidence for graphics, behavior, audio and controls as applicable;
- missing capabilities or facts, without invented substitutes.

A small milestone does not remove the remaining request. For a full game with a front end, one original logo/menu is usually a better first milestone than invented driving around an isolated mesh. Follow the user's selected scene when one is specified.

## 2. Prepare references and tools

Before implementing, read [research.md](references/research.md). Establish what the correct version actually looks and sounds like. Search for relevant images/video and inspect the underlying sources, not just search captions. Record which state each reference depicts and its limitations.

Investigate suitable tools on their official GitHub repositories. Inspect actual capabilities, supported formats/processors, license and installation requirements. Learn their workflow even when no executable is needed. Download/build the smallest useful tool locally when it closes a concrete capability gap; do not prohibit downloads or attempt every decoder blindly. Keep tools and their licenses outside the distributable skill. Use a pinned release/commit and record what actually ran.

Read [investigation-notes.md](references/investigation-notes.md) for practical lessons distilled from public tools. Select only the relevant branch. Third-party tools are optional aids, not mandatory dependencies or ready-made answers.

## 3. Derive one complete slice

Identify the container, mapping, processors and graphics/audio paths. Start with headers and cheap bounded probes. Follow the selected feature's loader, pointers and consumers rather than scanning until something looks plausible. Escalate to appropriate disassembly when needed, with verified address mapping and processor mode.

Keep a local evidence ledger: claim, seen/inferred/unknown, source hash/span, procedure, output and remaining uncertainty. Specify the data grammar and observable behavior independently. Do not copy or mechanically translate proprietary routines.

For each resource derive source, decoding, palette/materials, destination/placement and selection state. A logo requires its original pixels and palette; a menu additionally requires glyphs, layers, selection and transitions. For 3D, resolve topology, transforms, materials and placement, not just vertex counts. For audio, identify sample versus sequence/instrument paths and their clocks. Unknown content remains unresolved; no procedural road, replacement font or new chime credited as recovered content.

Write only the minimal independent high-level implementation needed to consume the locally derived model. Reject malformed/unsupported data explicitly. The model must be generated from authorized inputs; do not hide game-specific constants in reusable defaults or templates.

## 4. Compare before expanding

Declare matched reset/state/input conditions and acceptance limits before generation. Execute the actual target. Capture and inspect its window and native output against the original checker. For deterministic 2D, start with exact native-pixel comparison, full frame and foreground regions; document any necessary tolerance independently. Preserve the inputs, original, candidate and difference. No screenshot fitting, automatic realignment or replacement of expected outputs with candidate output.

When a case fails, use the first discrepancy to investigate its ROM dependency and repeat that case. Do not expand an invented runtime while original content still fails. Hardware calibration is an isolated diagnostic, not reconstruction acceptance.

For playable output, exercise the public start-to-play-to-finish/restart path. Capture live audio and compare the same events/phrases for timing, pitch and timbre. Exercise actual gamepad input, releases, pause and disconnect; declare physical versus OS-level virtual input. Add requested wide-display support after the original baseline, preserve world proportions, and check the complete interface. Retain an original mode for comparison. Do not force internal states and present them as normal gameplay.

## 5. Evaluate and report honestly

For AGY/another AI, use a fresh workspace/session and record actual model, prompt, skill/input hashes, tools, feedback and final completion. Provide this method and authorized raw inputs. Do not provide the existing game's engine, decoded assets, address hints or answer scripts in an independent extraction trial. Expose available original checking separately. Label trials with supplied recovered content as assisted integration.

An independent evaluator runs the candidate and determines acceptance. A model's own PASS, window opening, successful build, nonzero audio or detected controller is insufficient. Report actual comparisons, unresolved requirements and precise blockers. A single screen does not prove a game or the skill's general effectiveness.

Record provenance separately from fidelity. Viewing a reference does not authorize redistribution; ROM-derived local assets remain derived. Reused source needs its applicable license and attribution. No raw/encoded media, game-specific discoveries or third-party source belongs in this package by default. A clean scan is not legal clearance.
