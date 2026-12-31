# Documents to enclose

This observation applies the [FormSpec change process](../../CONTRIBUTE.MD#proposing-a-formspec-change) to the attachment field in [#47](https://github.com/globalforms/toolkit/issues/47). Many forms ask the applicant to send documents with the form: a photo ID, two photos, a deposit slip. This change covers reading those requests from the form (Track A). **Status: experimental.** The way requests are matched (below) has not been reviewed yet.

It builds on the named bounds in [#48](https://github.com/globalforms/toolkit/pull/48).

## Scope

| #47 asks for | In this change |
| --- | --- |
| The attachment field: document types, no answer box, a count of documents | Yes |
| Track A: find each request, its document types and its bounds | Yes, as a diagnostic |
| Examples 3 (photo ID and two photos) and 4 (account type decides the document) | Yes |
| Examples 1, 2 and 5 | No. They need [#46](https://github.com/globalforms/toolkit/issues/46) conditions such as "if an account number is given" and "if the owner is a company". The [rules fixture](rules-engine.md) writes them. |
| Track B: check the documents a submission supplies | No. Whether a document is required or allowed comes from #46 rules. Checking supplied documents also needs a reviewed list of the documents in each scenario. |

## Observation

![An account form with four document requests](images/attachments.png)

Each request is a printed sentence under "Documents to enclose". There is no box to write in. The request is the same for every applicant. Which bank document applies depends on the ticked account type.

**Coloured boxes:**
- **blue:** the printed requests
- **green:** the account type tick boxes that decide the bank document

The form is synthetic. It is the [attachments fixture](../../fixtures/attachments/review.json).

| The form prints | Request | Document types | Count |
| --- | --- | --- | --- |
| Enclose a photo ID: passport, photo driving licence or other photo document. | `photo_id` | Passport, Photo driving licence, Other photo document | not stated |
| Enclose two passport-size photos. | `photos` | Passport-size photo | at least 2 |
| Savings account: enclose a certified deposit slip. | `deposit_slip` | Certified deposit slip | not stated |
| Cheque account: enclose a cancelled cheque. | `cancelled_cheque` | Cancelled cheque | not stated |

**Counterexample.** A tick box "Photos enclosed ☐" records what the applicant declared, not which documents were supplied. One tick cannot show that two photos were sent. Under #47 such a box is a separate choice field.

## What the pilot does now

Checked on `pilot-2` and `pilot-metrics-2`.

| Check | Result |
| --- | --- |
| Write a request as a field | Not possible. A field must be text, date or choice, and must own an answer box. |
| Closest valid `pilot-2` spec of this form | Full name and account type only. The four requests cannot be recorded. |
| Track A, a prediction that finds no documents | Full marks on every component (geometry 3, fields 2, sections 2, roles 2). |

## Corpus evidence

Searched the text of the 994 random-stratum forms (at most two per organisation), plus the 120 long forms separately. Patterns were in English, French, Spanish, German, Italian, Portuguese and Dutch. The non-English wording was not checked by fluent speakers. For each pattern a random sample of 25 candidate forms was opened to check precision.

| The form | Candidate forms (random) | Organisations | Countries | Sample precision | Long forms |
| --- | ---: | ---: | ---: | ---: | ---: |
| asks for a document to be attached, enclosed or submitted | 227 / 994 | 211 | 65 | 19 / 25 | 75 / 120 |
| states how many documents ("two photos", "2 copies") | 25 / 994 | 24 | 13 | 20 / 25 | 11 / 120 |
| accepts one of several document types | 36 / 994 | 35 | 18 | 20 / 25 | 18 / 120 |
| makes a document depend on an answer ("if savings, enclose…") | 44 / 994 | 43 | 23 | 20 / 25 | 27 / 120 |

So roughly one form in six asks for documents (about 170 of 994 after precision), and long forms ask far more often. A stated count, alternatives and answer-dependent requests each appear in about 2–4% of forms. The counts are likely low: lists of documents without an instruction verb are only partly found, and other languages were not searched. The false matches were mostly fields asking for an ID *number*, and instructions to print or sign copies of the form itself. Document identifiers and excerpts stay in restricted notes.

## Known, inferred and unresolved

- **Known:**
  - The field contract in #47: document types as a list, grounding through `evidenceIds`, `regions: []`, #44's bounds counting supplied documents.
  - "Two passport-size photos" is `{"min": 2}`. #47 says to use the minimum and to "Require evidence before adding a maximum".
  - The counts above.
- **Inferred:**
  - A request owns no answer box. #47 allows `regions: []` and gives a Yes/No box to the declaration field. All five #47 examples have no box, so this change requires `[]`.
  - Requests are matched by the overlap of their printed request. #47 asks for "a separate one-to-one alignment diagnostic" but does not say how.
- **Unresolved:**
  - "Provide two different forms of identification", which counts distinct document types, not documents. A uniqueness constraint was suggested in [#44](https://github.com/globalforms/toolkit/issues/44) and is not decided.
  - Everything listed as not in this change in the scope table.

## Proposed change

| Today (`pilot-2`) | Proposed (`pilot-3`) |
| --- | --- |
| no way to record a request | `{"type": "attachment", "label": "Passport-size photos", "options": ["Passport-size photo"], "regions": [], "evidenceIds": ["photos_line"], "cardinality": {"min": 2}}` |
| a choice for a declaration tick | unchanged: a declaration tick stays a choice field |

- **Values.**
  - `options`: at least one document type. Types are distinct, ignoring case and spaces, and not blank.
  - `regions`: always empty.
  - `evidenceIds`: at least one, citing the printed request.
  - `cardinality`: #48's named bounds, counting documents. Bounds may exceed the number of types: two photos of one type is `{"min": 2}`.
  - A request can be the target of a rule, as in example 4. A rule can also test whether it was supplied. It carries no validation.
- **Old records.** `pilot-0` to `pilot-2` cannot hold a request. The producer contract stays `pilot-2`, and its JSON schema is unchanged.
- **Track A.**
  - The ranked components leave requests and their rule targets out, so every published score is unchanged.
  - The new diagnostic `attachment_requests` matches requests one to one when their printed-request boxes overlap. A pair counts only if every largest matching uses it. The other candidates are reported as ambiguous and earn nothing. Document types are never used to decide a match, because they are what is scored.
  - For each matched pair it scores the request as a whole, the label, the role, each document type, and each bound. Rules that target a request are written in the [new format](rules-engine.md) and are not scored yet.
- **Affected parts:**
  - the schema reader
  - Track A
  - the notebook pictures, which mark a request on its printed text
- **Unaffected parts:**
  - The prompts don't change, because the producer contract doesn't.
  - Track B. A supplied document is not drawn on the page.
  - The draft annotation editor ([#22](https://github.com/globalforms/toolkit/pull/22)) only moves answer boxes, so it cannot show or create a request yet.

**Track A, in [the sample](../../fixtures/attachments/review.json)**

| Case | Requests | Document types | Bounds | Matched |
| --- | --- | --- | --- | --- |
| Correct: every request found | 4 TP | 6 TP | min 1 TP | 4 of 4 |
| Mistake: photo ID and photos merged into one request | 2 TP, 1 FP, 2 FN | 2 TP, 4 FP, 4 FN | min 1 FN | 2 of 4 |
| Mistake: "Other photo document" left out | 3 TP, 1 FP, 1 FN | 5 TP, 1 FN | min 1 TP | 4 of 4 |
| Mistake: a maximum of two photos added | 3 TP, 1 FP, 1 FN | 6 TP | min 1 TP, max 1 FP | 4 of 4 |
| Mistake: account branches swapped (rules, not scored yet) | 4 TP | 6 TP | min 1 TP | 4 of 4 |
| Ambiguous: both bank documents cite the whole line | 2 TP, 2 FP, 2 FN | 4 TP, 2 FP, 2 FN | min 1 TP | 2 of 4 |

The ambiguous case is the one #47 points to in example 4: two requests grounded on the same printed text. Matching by evidence cannot tell them apart, so neither is credited. The reference cites each clause separately, and a prediction that does the same is matched.

Incident, Length, Locker and Cardinality keep their scores.

## Earlier proposals

- [Attachments, five pages](attachments-5-pages.md) has synthetic cases for the same questions.
- [Supporting documents](supporting-documents.md) proposed a separate `attachmentRequests` block with document parts. #47 puts requests in `fields` instead.
- #47 replaces the `accepts` and positional examples in the [#34 attachment brief](https://github.com/globalforms/toolkit/blob/5900c2f724939b89de9e75fea986da1217081587/pilot/discussion/observed/attachments.md).
