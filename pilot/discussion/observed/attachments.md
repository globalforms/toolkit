# Documents to attach

## Problem

Most long forms ask the person to send documents with the form: a voided check; a cancelled cheque, a bank statement
or a passbook; two passport-size photos. In the survey behind these notes, 78% of the forms ask for at least one
document.

Pilot-2 has three field types, `text`, `date` and `choice`, and every field must own at least one answer box
(`regions` cannot be empty). So pilot-2 cannot write down:

- a document to enclose. It is not typed or ticked, and there is usually no box for it on the page.
- a list of accepted alternatives, such as "cheque **or** statement **or** passbook".
- a count, such as "**two** photos". Pilot-2 has `cardinality` only on choice fields, where it counts ticked options.
- a rule that makes a document required. A pilot-2 rule can only point at fields and sections, and a document is
  neither.

Why it matters:

- **Track A** (reading the blank form into a FormSpec): a model that lists every requested document has no valid way
  to write it, and a model that misses them all loses nothing.
- **Track B** (filling the form in for a person): only fields can have expected answers. A filler that leaves out every
  document scores the same as one that sends all the right ones.

## Examples

### 1. A voided check, asked for in one line inside the checking part (US, direct deposit form)

![A voided check, asked for in one line inside the checking part](images/attachments-1.png)

**Coloured boxes:** blue: the line that asks for the document (its evidence); green: the checking account number.

**What the form says:** Fill in either the checking part or the savings part. Inside the checking part: the numbers are on
the bottom of a check, and one voided check is to be sent with the form.

**What goes wrong today:** The voided check has no box, so pilot-2 cannot write it as a field. The condition "once a
checking account is given" cannot be written either: a pilot-2 rule needs a choice field to test, and the account
number is a text field.

### 2. A checklist row that accepts any one of three documents (India, life insurance death claim)

![A checklist row that accepts any one of three documents](images/attachments-2.png)

**Coloured boxes:** blue: the line that names the documents (its evidence); green: the Yes / No answers.

**What the form says:** A list of documents to submit, each with Yes / No. The last row asks for a copy of a cancelled
cheque, a bank statement or a bank passbook that shows the claimant's name and account number.

**What goes wrong today:** Pilot-2 can write the Yes / No as a choice field, but not the document itself. A filler that
marks "Yes" and sends nothing gets full credit for this row.

### 3. One photo ID out of three, and two photos (United Kingdom, licence application)

![One photo ID out of three, and two photos](images/attachments-3.png)

**[Field rendering proposal](field-rendering.md).** Both applicant choices, the ID group and the photos tick,
would get `"renderAs": "tick"` from “Enclosed (please tick)”. The office column and the two attachment fields
below get no rendering property.

**Coloured boxes:** blue: the three rows for the photo ID, joined by "Or"; purple: the photos, joined by "And", two
needed.

**What the form says:** Enclose a passport, or a photo driving licence, or another document with your photo. And enclose
two passport-size photos (50 by 40 mm).

**What goes wrong today:** Pilot-2 cannot say that the three "Or" rows are one document with three accepted kinds, or
that the "And" row is a second document. It cannot say "two" photos: `cardinality` exists only on choice fields.

### 4. Which document depends on the account type (Namibia, disability claim)

![Which document depends on the account type](images/attachments-4.png)

**Coloured boxes:** blue: the sentence that names both documents (their evidence); green: the account type tick boxes.

**What the form says:** To be paid into a bank account, send a cancelled cheque, or a certified deposit slip if it is a
savings account, and fill in the bank details.

**What goes wrong today:** Pilot-2 can test the account type tick box, but a rule has nothing to point at: neither
document can be a field. So a filler that sends the cheque for a savings account, or no document at all, is not
penalised.

### 5. Two documents, only when the policy owner is a company (Singapore, policy assignment form)

![Two documents, only when the policy owner is a company](images/attachments-5.png)

**Coloured boxes:** red: the condition, which the form never asks as a question; blue: the two documents (their
evidence).

**What the form says:** Under a heading for an owner that is a company: a company registry search or a Certificate of
Incumbency (no more than 6 months old); and a copy of the ID of the person who signs for the company.

**What goes wrong today:** Pilot-2 cannot write either document. The condition cannot be written either: no question on
the form asks whether the owner is a person or a company, and a pilot-2 rule can only test a choice field.

## Solution

[PR #49](https://github.com/globalforms/toolkit/pull/49) proposes an `attachment` field for a document request. Its `options` list names acceptable document types. Its `regions` list is empty. The printed request is located through `evidenceIds`. A separate Yes/No declaration keeps its own choice field.

Named bounds count supplied documents. For two or more photos, use `{"min": 2}` even though there is only one acceptable type. Omit an unstated maximum. Rules decide when the request applies.

**Track A** uses a separate diagnostic for examples 3 and 4. It matches requests by evidence and leaves ambiguous pairs uncredited. In example 4, cite each clause separately to distinguish the two requests. The shared sentence below illustrates the ambiguity.

**Track B** attachment completion and the conditions in examples 1, 2 and 5 still depend on [#46](https://github.com/globalforms/toolkit/issues/46). The rule fragments below illustrate the original scenarios. Their syntax is provisional. The pilot-2 producer contract stays unchanged.

The new field in general form (pilot-2 has no "before" for this; the document cannot be written at all):

```json
{
  "voided_check": {
    "type": "attachment",
    "label": "Copy of a voided check",
    "section": "checking",
    "options": ["Voided check"],
    "regions": [],
    "evidenceIds": ["ev_voided_check"]
  }
}
```

### Applied to the examples

**1. Voided check, required once a checking account is given**

```json
{
  "fields": {
    "chk_account": {
      "type": "text",
      "label": "Account number",
      "regions": ["chk_account_box"],
      "evidenceIds": []
    },
    "voided_check": {
      "type": "attachment",
      "label": "Copy of a voided check",
      "options": ["Voided check"],
      "regions": [],
      "evidenceIds": ["ev_voided_check"]
    }
  },
  "regions": {"chk_account_box": {"page": 1, "bbox": [264, 133, 237, 12]}},
  "evidence": {"ev_voided_check": {"page": 1, "bbox": [98.4, 52.5, 323.2, 11.0]}},
  "rules": [
    {
      "effect": "required",
      "when": {"field": "chk_account", "op": "answered"},
      "fields": ["voided_check"],
      "evidenceIds": ["ev_voided_check"]
    }
  ]
}
```

The document has no box, so `regions` is empty and the field is found by the printed line that asks for it.

**2. Checklist row with three accepted documents**

```json
{
  "fields": {
    "bank_proof": {
      "type": "attachment",
      "label": "Copy of a cancelled cheque / bank statement / bank passbook",
      "options": ["Cancelled cheque", "Bank statement", "Bank passbook"],
      "regions": [],
      "evidenceIds": ["ev_bank_proof"]
    },
    "bank_proof_submitted": {
      "type": "choice",
      "label": "Bank proof submitted",
      "options": {"Yes": "bank_proof_yes", "No": "bank_proof_no"},
      "regions": ["bank_proof_yes", "bank_proof_no"],
      "evidenceIds": []
    }
  },
  "regions": {
    "bank_proof_yes": {"page": 1, "bbox": [399.1, 120.5, 16.8, 11.0]},
    "bank_proof_no": {"page": 1, "bbox": [465.9, 120.5, 13.2, 11.0]}
  },
  "evidence": {"ev_bank_proof": {"page": 1, "bbox": [17.5, 114.5, 260.5, 21.0]}}
}
```

"Cheque / statement / passbook" means any one of them, so all three go in `options`; the Yes / No stays a pilot-2
choice field next to the attachment.

**3. One photo ID out of three, and two photos**

```json
{
  "fields": {
    "photo_id": {
      "type": "attachment",
      "label": "Photo ID",
      "options": ["Passport", "Photo driving licence", "Other photo document"],
      "regions": [],
      "evidenceIds": ["ev_passport", "ev_licence", "ev_other"]
    },
    "photos": {
      "type": "attachment",
      "label": "Passport-size photos (50 by 40 mm)",
      "options": ["Passport-size photo"],
      "cardinality": {"min": 2},
      "regions": [],
      "evidenceIds": ["ev_photos"]
    }
  },
  "evidence": {
    "ev_passport": {"page": 1, "bbox": [17.5, 80.5, 34.6, 11.0]},
    "ev_licence": {"page": 1, "bbox": [17.5, 96.5, 87.0, 11.0]},
    "ev_other": {"page": 1, "bbox": [17.5, 112.5, 136.4, 11.0]},
    "ev_photos": {"page": 1, "bbox": [17.5, 128.5, 163.0, 11.0]}
  }
}
```

The "Or" rows are one document with three accepted kinds; the "And" row is a second document, and "two" sets
`cardinality: {"min": 2}` (at least two).

**4. Which document depends on the account type**

```json
{
  "fields": {
    "account_type": {
      "type": "choice",
      "label": "Type of account",
      "options": {"Cheque/current": "acct_cheque", "Savings": "acct_savings", "Transmission": "acct_transmission"},
      "regions": ["acct_cheque", "acct_savings", "acct_transmission"],
      "evidenceIds": []
    },
    "cancelled_cheque": {
      "type": "attachment",
      "label": "Cancelled cheque",
      "options": ["Cancelled cheque"],
      "regions": [],
      "evidenceIds": ["ev_bank_doc"]
    },
    "deposit_slip": {
      "type": "attachment",
      "label": "Certified deposit slip",
      "options": ["Certified deposit slip"],
      "regions": [],
      "evidenceIds": ["ev_bank_doc"]
    }
  },
  "regions": {
    "acct_cheque": {"page": 1, "bbox": [150.1, 76.5, 9, 9]},
    "acct_savings": {"page": 1, "bbox": [213.6, 76.5, 9, 9]},
    "acct_transmission": {"page": 1, "bbox": [296.2, 76.5, 9, 9]}
  },
  "evidence": {"ev_bank_doc": {"page": 1, "bbox": [13.5, 8.5, 336.3, 21.0]}},
  "rules": [
    {
      "effect": "required",
      "when": {"field": "account_type", "op": "ne", "value": "Savings"},
      "fields": ["cancelled_cheque"],
      "evidenceIds": ["ev_bank_doc"]
    },
    {
      "effect": "required",
      "when": {"field": "account_type", "op": "eq", "value": "Savings"},
      "fields": ["deposit_slip"],
      "evidenceIds": ["ev_bank_doc"]
    }
  ]
}
```

This "or" is not a free choice: the deposit slip is for a savings account and the cheque for any other, so these are
two attachment fields, each required by a rule on the account type, and both cite the same sentence.

**5. Two documents, only when the policy owner is a company**

```json
{
  "fields": {
    "company_search": {
      "type": "attachment",
      "label": "Company registry search or Certificate of Incumbency",
      "options": ["Company registry search", "Certificate of Incumbency"],
      "regions": [],
      "evidenceIds": ["ev_company_search"]
    },
    "signatory_id": {
      "type": "attachment",
      "label": "Copy of the ID of the company's authorised signer",
      "options": ["ID of the authorised signatory"],
      "regions": [],
      "evidenceIds": ["ev_signatory_id"]
    }
  },
  "evidence": {
    "ev_entity": {"page": 1, "bbox": [13.5, 62.5, 122.6, 11.0]},
    "ev_company_search": {"page": 1, "bbox": [25.5, 74.5, 193.7, 11.0]},
    "ev_signatory_id": {"page": 1, "bbox": [25.5, 86.5, 322.9, 21.0]}
  },
  "rules": [
    {
      "effect": "required",
      "when": {"printed": "the current policy owner is a company"},
      "fields": ["company_search", "signatory_id"],
      "evidenceIds": ["ev_entity"]
    }
  ]
}
```

"; and" joins two separate documents and "or" inside a line gives alternatives; the condition is `printed` because the
form never asks it, and "not older than 6 months" describes the document, which is out of scope here.
