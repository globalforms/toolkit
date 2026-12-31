# Internal contributor guide

## Required FormSpec ledger update

Every relevant pull request must update the [FormSpec ledger](pilot/discussion/formspec-ledger.md) in the same PR before merge. This includes changes to any of the following:

- Schema, wire format, supported versions or producer requirements.
- Annotation guidance, prediction output, rendering or completion semantics.
- Track A or Track B matching, scoring, diagnostics or evaluation policy.
- A tracked proposal or decision, including new evidence that changes a conclusion.

Update the affected rows or add a row if needed. Describe the behavior that will ship with this PR, identify affected versions, link supporting tests or evidence and retain unresolved questions. Keep proposals in the pending column and label experiments explicitly. A merged discussion brief alone does not establish support.

Use the [PR template](.github/pull_request_template.md) to identify the entries changed or explain why the ledger remains accurate. Refactoring, infrastructure work and editorial corrections with no such impact are exempt from editing the ledger. Reviewers must check the entries or the no-impact explanation before approving. Request changes if a relevant update is missing.

## Proposing a FormSpec change

Use this process for changes to what FormSpec can express, how annotations use it, or how Track A and Track B score it. Discussion briefs can be accepted while their observations and proposed changes are still under review. Record the decision separately from the discussion.

### 1. Specify the observation

Describe what the form communicates, where the evidence appears relative to the answer region, and what varies between forms or scenarios. Identify the affected task: recovery, completion, or readiness to submit. Include a small synthetic example and a counterexample that separates the proposed interpretation from a plausible alternative. State what is known, inferred, and unresolved.

### 2. Establish what the pilot can already do

Record the current schema and metric versions. Show the closest valid FormSpec and run the relevant scorer or describe the missing executable evidence. Include the expected outcomes for both cases and record any difference from measured outcomes. Decide whether the observation calls for clearer annotation guidance, a contract change, a scoring change, or further evidence. A missed prediction on a representable case may be a prompt or model issue.

### 3. Check additional pilot-corpus evidence

Review relevant pilot forms across document families and languages. Record the scope searched, supporting cases, counterexamples, and gaps. Count repeated copies of one template as one family. Ask a fluent reviewer to verify wording where interpretation depends on language. Keep document identifiers, original excerpts and reviewer notes in restricted records unless cleared for publication. The public proposal can report reviewed findings in aggregate. If evidence is limited or unavailable, state that explicitly and keep the affected decision open or label it experimental.

### 4. Specify the smallest change and fixture impact

For a FormSpec change, show current and proposed representations side by side. Define the allowed values, evidence, defaults, and behavior for unknown, omitted, and legacy records. Name the affected schema, annotation UI, prompts, and scoring paths. Explain compatibility and versioning. State how the change would affect each relevant existing fixture and expected score. Keep historical fixture records and their recorded scores available under their original versions. Add a synthetic regression that isolates the intended behavior. Include an unaffected legacy case and, where useful, a cleared reviewed case.

For a scoring change, specify which track is affected, what is matched or graded, and the expected counts for a correct case, a plausible mistake, and an ambiguous case. Keep faithful scenario completion and submission readiness separate when the form creates obligations beyond the scenario.

### 5. Record the review decision

Link the observation, evidence review, compatibility assessment and fixture results in the issue. Ask the relevant annotation, FormSpec and scorer maintainers to review the portions their work owns. Record the decision as guidance, accepted change, experimental, deferred for evidence, or declined. For an accepted change, link the implementation and versioned regression work. The issue should show who reviewed the evidence and which questions remain open.

See the [discussion index](pilot/discussion/README.md) and [signature-and-stamp observation](pilot/discussion/signature-or-stamp-observation.md).
