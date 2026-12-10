# Runtime Lab

Loaded by Phase 2 (`runtime_lab_gate`) for symptoms that live in a running system rather than in a line of code: slowness, stutter, freezes, flicker, jitter, intermittent failures, or a chain of processes/devices. It adds to the Phase 2 rules; it does not replace them. Items marked **[record]** go in the matrix or the report.

## 1. Before running anything

- **Suspect the latest change first. [record]** List every change before `first_seen` with its time: user edits, updates, and everything an agent or an earlier fix attempt applied, including helpers added only to measure or mitigate. The most recent one is a mandatory hypothesis and the first to be switched off, in a reversible test. Switch off the **whole** added component, not just the part you can see: hiding a panel leaves its hooks, limiters and threads running. Only after removal helps, split its functions one by one.
- **Re-read existing telemetry by state.** For each resource in the bad interval decide: *saturated*, *waiting*, or *starved* (low load because no work arrives). Starved → stop treating that resource as overloaded and find where the work stopped arriving (producer, lock, limiter, backpressure).
- **Compare ratios, not just levels.** Work per unit (per frame, per request) equal to the good interval means "same work, less often". A different ratio means a different activity, such as a menu or an idle screen.
- **Derive a missing metric only after calibrating it** against an interval where the true value is known. Label it as an estimate.
- **Order decides cause vs consequence.** A counter that moves after the symptom started is a consequence.
- **Presence is not cause.** "Resource X is full/hot" also has to be absent, or different, when the symptom is absent.
- Read sticky/cumulative counters before and after, never once.

## 2. Reproduce without the user

Look for an unattended path before asking the user to repeat anything: benchmark/demo mode, CLI flag, replay, synthetic load, API call, test endpoint. Ask the user only when none exists, and then for one run that captures everything.

## 3. Experiment

- One variable per arm. If a candidate fix both removes A and adds B, include the arm with **neither**.
- Interleave the arms (A B B A) so drift does not look like an effect.
- Intermittent symptom: one clean run proves nothing. Set a run budget up front. Aim for 3 failures in the failing arm and at least as many runs, under the same load and duration, in the fixed arm. Budget spent without that → report inconclusive.
- Judge by tail, worst case and runs of identical abnormal values. Averages hide stalls.
- **Record the suspected-but-innocent resources in every run. [record]** Equal values in good and bad arms are what rule them out.
- A run with a wrong setup is discarded and declared, not averaged in.

## 4. Can the instrument see the symptom? [record]

Write two points: where the metric is taken, and where the user perceives the problem. Everything between them is unmeasured. A clean metric with a persisting complaint means a blind instrument or a second defect, never "fixed".

Probes disturb and miss events. When a probe shows something unexpected, confirm it with a lighter probe before reporting it as real.

## 5. Isolate the mechanism

When the mechanism can be isolated, reproduce it in the smallest standalone program that uses the same API path as the real consumer, and run it without and with the proposed fix. The split must be clearly outside the noise. When it cannot be isolated (real load, hardware state, external service), record why and rely on section 3.

## 6. Choose the fix

For each option write: who else consumes the changed behaviour, latency added, what happens on timeout/fallback, and how to undo it. Prefer the option that repairs the contract at its source over one that teaches each consumer to wait.

## 7. Confirm on the real system

- Check what the **running process** loaded, not what is on disk. State plainly when a restart or new login is still pending.
- Repeat the failing arm's test on the final configuration.
- Go through the user's original symptom words one by one: gone / still there / not measurable by me. Leftovers are reported, with numbers, even when small.

If other models review the conclusion (skill `model-debate`), agreement without new data is not evidence. Run the test the reviewers ask for before claiming consensus.
