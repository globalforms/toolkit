# Metric pilot migration inventory

## Resolution and current layout

- PR #17 merged as discussion material; #18 closed as superseded by its synthetic signature-and-stamp observation.
- PR #13 merged as the Gateway example. The native Gemini adapter is tracked separately in [Form2Agent #338](https://github.com/Jordy-VL/form2agent/issues/338).
- PR #5 merged as the teaching notebook.
- PR #21 moved both notebooks and the discussion into [pilot/](./). The shared package, fixture identifiers, imports, and scorer entry points are unchanged.

The [annotation and translation area](../apps/annotation/README.md), [starter entry point](../starter/README.md), and [experiment guide](../experiments/README.md) distinguish current material from later implementation. The repository cutover and remaining reorganization are tracked in [Form2Agent #339](https://github.com/Jordy-VL/form2agent/issues/339).

## Initial inventory

This snapshot records the initial review of the pilot at `41e98c2` on 11 December 2026. Branch and draft status below reflect that review.

| Source | Relationship to main | Disposition before file moves |
| --- | --- | --- |
| Main | Ships FormSpec, both scorers, the fixture notebook, review loaders and fixture bundles. PR #11 is already merged. | Use main as the base. Preserve historical fixture IDs, review status, published counts and the existing Python imports. |
| Form2Agent submodule checkout, `codex/aetna-draft-fixture` at `b79b4b4` | Dirty worktree at the Aetna fixture commit. Adds flat and AcroForm fixture work, native Gemini prediction and replay, an AI SDK example, prompt and tests, plus README and notebook changes. | Preserve this checkout. Review fixture provenance and portability in a dedicated fixture change. Compare provider paths and prompts with #13 before unifying the prediction entry point. Carry the independent cache, replay and geometry checks forward for review. |
| Local `codex/local-pdf-review` worktree at `239a4b1` | Dirty prototype with an AI SDK example, local review UI work, and edits to shared alignment, notebook and PDF code. The local branch tip is reachable from #13's published head, while the working-tree edits are local. | Compare the local reviewer and alignment changes separately against current main and #13. Bring reviewed behavior over through focused diffs. |
| [PR #13](https://github.com/globalforms/toolkit/pull/13), head `1ca45ca` | Draft Python Gateway example and scorer commands. It and the dirty Aetna checkout both introduce `PredictFormSpec` and preserve `PredictionFormSpec` as an alias. They add different optional dependencies and examples. The local track-a-starter branch is three commits behind the published head. | Use the published PR head for comparison. Resolve the common model boundary once, evaluate provider adapters and prompts together, then agree on one credential-free baseline before packaging a participant starter. |
| [PR #17](https://github.com/globalforms/toolkit/pull/17), head `3b9304d` | Draft Markdown consolidation of FormSpec and evaluation proposals. | Preserve it as the discussion thread and coordinate any later path changes with its authors. |
| [PR #18](https://github.com/globalforms/toolkit/pull/18), head `b29e337` | Draft signature/stamp guidance. | Review alongside #17 and coordinate where the final guidance belongs before moving the discussion docs. |
| [PR #5](https://github.com/globalforms/toolkit/pull/5), head `9012bbc` | Draft participant teaching notebook separate from the maintainer fixture walkthrough on main. | Review the two walkthroughs for shared examples. Use the existing maintainer notebook as the contributor reference while the participant material is reviewed. |

## Annotation and translation sources

- The private GlobalForms competition repository contains annotation schemas, guidelines, examples and validation code. Confirm the authoritative version and public-use clearance before importing any material.
- Form2Agent contains a compact annotation reviewer and template-translation code. Inventory their runtime dependencies and exported data before deciding what can run within Toolkit. The fixture notebook is the current onboarding entry point for annotation review.
