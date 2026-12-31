# When to fill a field

This observation applies the [FormSpec change process](../../CONTRIBUTE.MD#proposing-a-formspec-change) to the [rule definition in #46](https://github.com/globalforms/toolkit/issues/46#issuecomment-8088143561) and its [section clarification](https://github.com/globalforms/toolkit/issues/46#issuecomment-8139513444). A rule says when a field must be filled, must be left blank or may be left blank. **Status: experimental.** This change covers how rules are written in the FormSpec. It does not score them.

It ships in [#49](https://github.com/globalforms/toolkit/pull/49) with the [named bounds](cardinality-bounds.md) and [attachment fields](attachment-fields.md) it uses.

## Observation

![A policy change form with the condition behind each answer](images/rules.png)

Each arrow runs from what a rule reads to the field it acts on. The form is synthetic. It is the [rules fixture](../../fixtures/rules/review.json).

| The form prints | Rule |
| --- | --- |
| Full name (required) | `if true: fill(name)` |
| New address (complete only if you ticked Address) | `if not Address: not_fill(new_address)` |
| Fax (optional) | `if true: optional(fax)` |
| Give this if the policy owner is a company and you ticked Beneficiary. | `if company and Beneficiary: fill(resolution_number)` |
| If you give a direct debit account number, enclose a voided check. | `if debit_account exists: fill(voided_check)` |
| If Yes to bank proof, enclose a cancelled cheque or a bank statement. If No, do not enclose one. | `if Yes: fill(bank_proof)` and `if No: not_fill(bank_proof)` |
| If the policy owner is a company, enclose: … | `if company: fill(company_search, signatory_id)` |

The last three rows are examples 1, 2 and 5 of [#47](https://github.com/globalforms/toolkit/issues/47).

**Counterexample.** "Complete only if you ticked Address" does not say the address is required once Address is ticked. Writing `if Address: fill(new_address)` adds an instruction the form does not print.

## What the pilot does now

Checked on `pilot-2`.

| Check | Result |
| --- | --- |
| Rows of the table it can hold | Two of the seven: the new address and the bank proof conditions. The bank proof itself is not a field before `pilot-3`. |
| Conditions | One option of one choice. No presence check, printed fact, unconditional instruction or joined condition. |
| A tick on Address and Payment | The old equality test compares the whole answer with one option, so "is Address ticked?" is false. |

## Corpus evidence

Rules were annotated on 26 corpus forms of 12 to 20 pages and restated in this format. Claude agents annotated them and a second agent checked each form. They have not been systematically reviewed by a person, and wording in other languages has not been checked by fluent readers. Forms and excerpts stay in restricted notes.

| Measure | Result |
| --- | ---: |
| Forms with at least one rule | 22 of 26 |
| Rules | 488 |
| Rules a `pilot-2` condition can hold | 167 |
| `fill` / `not_fill` / `optional` | 366 / 120 / 2 |
| Rules with a printed `else` | 1 |
| Rules that depend on a printed fact | 154 |
| Rules that use a number or age comparison | 0 |
| Instructions flagged because the format could not hold them or their meaning was unclear | 64 |

484 rules fit the format as annotated. The other four compare a text or number box with a value. The validator rejects them until the condition is rewritten as a printed fact.

## Known, inferred and unresolved

- **Known:** the three actions, field-level rules, sections as shorthand, no inheritance, and dropping `iff`.
- **Inferred:**
  - `eq` means the option is ticked, alone or among others. `ne` means it is not.
  - A blank choice leaves `eq` and `ne` unknown. A lone tick box has no other option, so blank means not ticked.
  - Two rules with the same action on one field are alternatives: either can fire.
- **Unresolved:**
  - How prescriptive the wording of printed facts must be for predictions to match them reliably.
  - A declaration that contradicts the documents. If proof is always required, "No" with proof attached satisfies `if true: fill(bank_proof)` and nothing reports the mismatch. Add `not_fill` on "No" only if the form prints it. The two rules then clash, and both are kept.
  - "At least one of these fields" has no form here. Flag it.
  - Number and age comparisons. FormSpec has no number type. Write the condition as a printed fact.
  - Rules inside repeated records, which wait for [#44](https://github.com/globalforms/toolkit/issues/44).

## Proposed change

| Today (`pilot-2`) | Proposed (`pilot-3`) |
| --- | --- |
| `{"effect": "required", "controller": "proof", "op": "eq", "option": "Yes", "fields": ["bank_proof"]}` | `{"if": {"field": "proof", "op": "eq", "value": "Yes"}, "then": "fill", "fields": ["bank_proof"], "evidenceIds": ["proof_line"]}` |
| `{"effect": "applicable", "controller": "changes", "op": "eq", "option": "Address", "fields": ["new_address"]}` | `{"if": {"not": {"field": "changes", "op": "eq", "value": "Address"}}, "then": "not_fill", "fields": ["new_address"], "evidenceIds": ["address_line"]}` |
| no way to record a condition that no box asks | `"facts": {"company_owner": {"text": "The policy owner is a company", "evidenceIds": ["owner_line"]}}` and `{"fact": "company_owner"}` |

- **Conditions.** `true`, `{"field", "op": "eq" or "ne", "value"}` on a printed option of a choice, `{"field", "op": "exists"}` on any field or attachment, `{"fact"}`, and `all`, `any` and `not`.
- **Targets.** Fields, or a section as shorthand for the same action on every field inside, including nested sections.
- **Evidence.** Every rule and every printed fact cites the printed text.
- **Else.** A printed else branch is a second rule with the condition negated.
- **Old records.** `pilot-0` to `pilot-2` keep their rules and scores. `pilot-3` accepts only the new format. The producer contract stays `pilot-2` and its JSON schema is unchanged.
- **Affected parts:** the schema reader, the overlays and notebook text, and the attachments fixture, whose rules are restated.
- **Unaffected parts:** prompts, the producer contract, and every score for earlier versions.

## Not in this change

Scoring. Track A skips `pilot-3` rules, so a prediction earns and loses nothing for them, and the requiredness diagnostic for document requests is empty until they are scored. Which actions to rank, how to compare two wordings of one rule, and how Track B checks a submission are separate decisions for [#46](https://github.com/globalforms/toolkit/issues/46).

## Earlier proposals

- [Rules, five pages](rules-5-pages.md) has synthetic cases for the same questions.
- The [#34 rules brief](https://github.com/globalforms/toolkit/pull/34) uses an earlier encoding.
