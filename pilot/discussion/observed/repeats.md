# Repeating blocks

## Problem

Many forms print the same block of questions several times: beneficiary 1, 2 and 3; a table with one row per owner;
one block per child. Often the form also says how many copies are allowed ("up to 5"), that more may be added ("use
an extra sheet"), or that the order matters ("in order of priority"). In a random sample of 60 forms from the corpus,
19 (32%) print at least one repeating block, with 2 to 16 printed copies.

Pilot-2 has no way to say "this is one block, printed several times". The same question has to be written once per
printed copy, as `b1_name`, `b2_name`, `b3_name`. So pilot-2 cannot write down:

- that these fields are the same question. (A pilot-2 field may own several boxes, but they then hold one answer:
  Track B takes one value per field.)
- how many copies are allowed, or that more may be added. A copy beyond the printed ones has no field to go in.
- whether the order of the copies matters.
- a total across copies, such as "the shares must add up to 100%". Pilot-2's validations (`date_format`, `length`,
  `character_set`, `checksum`) each test one answer on its own.

Why it matters:

- **Track A** (reading the blank form into a FormSpec): no score looks at the count, the order, or whether fields are copies of one question. A model
  that sees "more may be added" and one that misses it get the same score.
- **Track B** (filling the form in for a person): a 4th beneficiary, which the form allows, has no field. A model that
  writes it submits an unknown field, which counts as an extra entry and fails the case. When the form does not care
  about order, two copies written in swapped order are scored as two wrong answers.

## Examples

### 1. Three beneficiary blocks, more allowed on extra copies (US, retirement benefit form)

![Three beneficiary blocks, more allowed on extra copies](images/repeats-1.png)

**[Field rendering proposal](field-rendering.md).** “Option (tick one)” and “Tick if” give the benefit option
and trust declaration `"renderAs": "tick"`. The membership question (`ben_member`) has no such direction.

**Coloured boxes:** blue: copy 1 of the beneficiary block (name and the Yes / No tick boxes); orange: the printed
words that ask for at least one copy and allow more. Copies 2 and 3 are on the next page and are not drawn.

**What the form says:** Name at least one beneficiary. The block is printed three times over two pages. To name more than three
beneficiaries, the member fills in extra copies of the form.

**What goes wrong today:** Pilot-2 writes the name three times (`b1_name`, `b2_name`, `b3_name`) and the Yes / No
tick three times, with nothing joining them. A 4th beneficiary on an extra copy has no field, so in Track B it is an
unknown field and the case fails.

### 2. An owners table where rows may be added (Kuwait, bank licence application)

![An owners table where rows may be added](images/repeats-2.png)

**Coloured boxes:** blue: row 1 (copy 1); green: row 2 (copy 2); orange: the printed words that allow more rows.

**What the form says:** List the main owners and their equity stake, one per row. Two rows are printed, and more rows
may be added.

**What goes wrong today:** The two rows become `owner1_name` and `owner2_name`. A third owner has no field. If the
two owners are written in the other row order, Track B marks both rows wrong, though the form gives no order.

### 3. Three transfers printed, up to five, in priority order (Hong Kong, personal loan application)

![Three transfers printed, up to five, in priority order](images/repeats-3.png)

**Coloured boxes:** blue: transfer (1) (copy 1); green: transfers (2) and (3); orange: the printed words that set the
maximum and the order.

**What the form says:** List the debts to transfer, at most five, in the order they should be settled. Three are
printed; each has a lender's name, a tick box for the kind of credit, and an amount.

**What goes wrong today:** Pilot-2 cannot record "at most five" or "in priority order". Transfers 4 and 5 are allowed
but have no field, so writing them counts as unknown fields. The order is enforced only because each row is a
separate field, and the same scoring punishes swaps where the order does not matter (example 2).

### 4. Four nominee rows, at most four, shares total 100% (India, bank deposit nomination form)

![Four nominee rows, at most four, shares total 100%](images/repeats-4.png)

**Coloured boxes:** blue: row 1 (copy 1: name, age, share); green: rows 2 to 4; orange: the printed words that set
the maximum, the order, the total, and when the total applies.

**What the form says:** Name up to four nominees, one per row. The order of the names is the order of priority. For
a deposit, fill in either the priority column (G) or the share column (H); the shares in column (H) must add up to
100%. (The real headings are in English and Punjabi; the picture shows only the English.)

**What goes wrong today:** Here the maximum equals the printed rows, so a 5th nominee is rejected today, but only
because it has no field. The same mechanism rejects the valid 4th beneficiary in example 1, so the scorer cannot tell
the two cases apart. Pilot-2 has no check that the shares add up to 100%.

### 5. Eight child blocks over two pages, more on an extra sheet (US, health insurance application in Spanish)

![Eight child blocks over two pages, more on an extra sheet](images/repeats-5.png)

**Coloured boxes:** blue: child 1 (copy 1: first name and date of birth); green: children 2 to 8; orange: the printed
words that allow more children. The labelled line marks the page break: children 1 to 4 are on page 1, children 5
to 8 on page 2. The picture draws both pages as one.

**What the form says:** One block per dependent child, printed eight times across two pages. If more than eight
children apply, add a separate sheet with the same details.

**What goes wrong today:** Pilot-2 needs eight fields per question (`child1_first_name` to `child8_first_name`) on two
pages, with nothing saying they are one question. A ninth child on the extra sheet has no field.

## Solution

Under [#44](https://github.com/globalforms/toolkit/issues/44), count distinct records independently of the number of printed rows. A third owner may be valid even when the page shows two rows. Use named bounds only when supported by instructions, and omit unstated limits. Choices count selected options and attachments count supplied documents. [PR #49](https://github.com/globalforms/toolkit/pull/49) covers those two cases. Matching repeated records across pages remains open.

### Earlier layout proposal

The examples below retain the original printed-row assumptions and null limits for comparison. They are provisional.

Keep pilot-2 as it is, and add two small things:

1. **Mark the block as repeating.** The section gets `"repeat": {"min", "max", "ordered"}`:
   - `min`: how many copies must be filled in;
   - `max`: how many copies are allowed. This is the printed number, unless the form says more may be added
     (then `null`, no limit) or prints a different maximum;
   - `ordered`: `true` only when the printed text says the order matters. Numbering the copies 1, 2, 3 is not enough.

   The section's existing `evidenceIds` point to the printed words that set these values.
2. **Write each question once, and list its boxes in copy order.** The field's `regions` list holds one box per copy:
   the 1st box is copy 1, the 2nd is copy 2, and so on. For a tick-box question, each option lists one box per copy,
   in the same order, where pilot-2 gives each option a single box.

This is the smallest change that covers all five examples. It adds no new kind of record: the copies reuse pilot-2's
sections, fields and regions. One key on the section covers more-allowed (examples 1, 2, 5), a maximum above the
printed count (3), a maximum equal to it (4), and order (3, 4). Lists in copy order work the same on one page or across
a page break (1, 5). Example 4 also needs one validation kind pilot-2 lacks, `sum`, which adds up every copy of a
field; it uses a `when` condition as defined in the [rules document](rules.md).

**How it is scored.**

- **Track A.** Each repeated field is first split into one field per copy: `ben_name[1]` owns the 1st box,
  `ben_name[2]` the 2nd, and so on (for a tick-box question, the k-th box of each option). These per-copy fields are
  matched and scored as pilot-2 fields are today. Two checks are added: (a) grouping: for each pair of matched copies,
  does the prediction agree with the reference that they are copies of the same question; (b) bounds: `min`, `max`
  and `ordered` of each reference repeat are compared with the predicted repeat that holds most of its copies.
- **Track B.** An answer to a repeated field is keyed by copy: `"ben_name[2]": {"value": "..."}`. A copy beyond the
  printed ones (no box) is accepted up to `max`, or always when `max` is `null`; above `max` it counts like an unknown
  field today. A copy is present when any of its fields is answered; fewer present copies than `min` is an error. When
  `ordered` is `false`, the copies are paired with the expected copies in the order that fits best; when `true`, by
  position.
- **Existing pilot-2 records.** A section without `repeat` and its fields are read and scored exactly as today, so no
  pilot-2 record changes meaning.

The same question, before and after:

```json
{
  "sections": {
    "beneficiary_1": {"title": "Option beneficiary 1"},
    "beneficiary_2": {"title": "Option beneficiary 2"},
    "beneficiary_3": {"title": "Option beneficiary 3"}
  },
  "fields": {
    "b1_name": {"type": "text", "label": "Beneficiary's name", "section": "beneficiary_1", "regions": ["ben_name_1"]},
    "b2_name": {"type": "text", "label": "Beneficiary's name", "section": "beneficiary_2", "regions": ["ben_name_2"]},
    "b3_name": {"type": "text", "label": "Beneficiary's name", "section": "beneficiary_3", "regions": ["ben_name_3"]}
  }
}
```

```json
{
  "sections": {
    "beneficiary": {"title": "Option beneficiary", "repeat": {"min": 1, "max": null, "ordered": false}}
  },
  "fields": {
    "ben_name": {"type": "text", "label": "Beneficiary's name", "section": "beneficiary",
                 "regions": ["ben_name_1", "ben_name_2", "ben_name_3"]}
  }
}
```

### Applied to the examples

Each spec below shows the repeating section, its fields, the boxes of copy 1 (the blue boxes) and the evidence (the
orange boxes). The boxes of the other copies are named in each field's `regions` list and sit in the same place in
their own copy; they are left out to keep the JSON short. Keys that pilot-2 requires but that do not change here
(`evidenceIds: []` on fields, `options: {}` on text fields) are also left out. All `bbox` values are in points of the
picture, page 1.

**1. Beneficiaries, more allowed on extra copies**

```json
{
  "sections": {
    "beneficiary": {"title": "Option beneficiary", "evidenceIds": ["e_min", "e_more"],
                    "repeat": {"min": 1, "max": null, "ordered": false}}
  },
  "fields": {
    "ben_name": {"type": "text", "label": "Beneficiary's name (last, first, MI)", "section": "beneficiary",
                 "regions": ["ben_name_1", "ben_name_2", "ben_name_3"]},
    "ben_member": {"type": "choice", "label": "Member of the retirement system", "section": "beneficiary",
                   "options": {"Yes": ["ben_member_yes_1", "ben_member_yes_2", "ben_member_yes_3"],
                               "No": ["ben_member_no_1", "ben_member_no_2", "ben_member_no_3"]},
                   "regions": ["ben_member_yes_1", "ben_member_no_1", "ben_member_yes_2",
                               "ben_member_no_2", "ben_member_yes_3", "ben_member_no_3"]}
  },
  "regions": {
    "ben_name_1": {"page": 1, "bbox": [12, 88, 250, 13.5]},
    "ben_member_yes_1": {"page": 1, "bbox": [148.5, 183.5, 9, 9]},
    "ben_member_no_1": {"page": 1, "bbox": [185.3, 183.5, 9, 9]}
  },
  "evidence": {
    "e_min": {"page": 1, "bbox": [10.5, 8.5, 248, 11]},
    "e_more": {"page": 1, "bbox": [10.5, 20.5, 248.9, 11]}
  }
}
```

`max: null` because the form allows extra copies, so a 4th beneficiary is `ben_name[4]` and is valid; copies 2 and 3
are on the next page, and their boxes simply continue each list (`min: 1` because the form asks for at least one
beneficiary).

**2. Owners table, rows may be added**

```json
{
  "sections": {
    "owner": {"title": "Main owners", "evidenceIds": ["e_rows"],
              "repeat": {"min": 0, "max": null, "ordered": false}}
  },
  "fields": {
    "owner_name": {"type": "text", "label": "Owner (person or company)", "section": "owner",
                   "regions": ["owner_name_1", "owner_name_2"]},
    "owner_stake": {"type": "text", "label": "Equity stake", "section": "owner",
                    "regions": ["owner_stake_1", "owner_stake_2"]}
  },
  "regions": {
    "owner_name_1": {"page": 1, "bbox": [14, 56, 236, 18]},
    "owner_stake_1": {"page": 1, "bbox": [250, 56, 256, 18]}
  },
  "evidence": {
    "e_rows": {"page": 1, "bbox": [12.5, 19.5, 104.8, 11]}
  }
}
```

Two rows are printed, so each field lists two boxes; `max: null` because rows may be added, so an owner in row 3 is
`owner_name[3]` and is valid, and `ordered: false` lets the owners be listed in any order.

**3. Balance transfers, up to five, in priority order**

```json
{
  "sections": {
    "transfer": {"title": "Balance transfer account", "evidenceIds": ["e_max_order"],
                 "repeat": {"min": 0, "max": 5, "ordered": true}}
  },
  "fields": {
    "bt_bank": {"type": "text", "label": "Lender's name", "section": "transfer",
                "regions": ["bt_bank_1", "bt_bank_2", "bt_bank_3"]},
    "bt_facility": {"type": "choice", "label": "Kind of credit", "section": "transfer",
                    "options": {"Loan": ["bt_loan_1", "bt_loan_2", "bt_loan_3"],
                                "Credit card": ["bt_card_1", "bt_card_2", "bt_card_3"],
                                "Overdraft": ["bt_od_1", "bt_od_2", "bt_od_3"]},
                    "regions": ["bt_loan_1", "bt_card_1", "bt_od_1", "bt_loan_2", "bt_card_2", "bt_od_2",
                                "bt_loan_3", "bt_card_3", "bt_od_3"]},
    "bt_amount": {"type": "text", "label": "Amount to move HK$", "section": "transfer",
                  "regions": ["bt_amount_1", "bt_amount_2", "bt_amount_3"]}
  },
  "regions": {
    "bt_bank_1": {"page": 1, "bbox": [141.7, 54, 150, 14]},
    "bt_loan_1": {"page": 1, "bbox": [110.9, 76.5, 9, 9]},
    "bt_card_1": {"page": 1, "bbox": [151.7, 76.5, 9, 9]},
    "bt_od_1": {"page": 1, "bbox": [213.8, 76.5, 9, 9]},
    "bt_amount_1": {"page": 1, "bbox": [433.5, 74, 96.5, 14]}
  },
  "evidence": {
    "e_max_order": {"page": 1, "bbox": [115.2, 24.5, 172.4, 11]}
  }
}
```

`max: 5` with three printed, so copies 4 and 5 are valid but have no box; `ordered: true` because the form says the
order is the order of paying the debts off, and each tick-box option lists one box per copy.

**4. Nominees, at most four, shares total 100%**

```json
{
  "sections": {
    "nominee": {"title": "Nominee", "evidenceIds": ["e_max", "e_order"],
                "repeat": {"min": 0, "max": 4, "ordered": true}}
  },
  "fields": {
    "nominee_name": {"type": "text", "label": "Name of nominee", "section": "nominee",
                     "regions": ["nominee_name_1", "nominee_name_2", "nominee_name_3", "nominee_name_4"]},
    "nominee_age": {"type": "text", "label": "Age (years)", "section": "nominee",
                    "regions": ["nominee_age_1", "nominee_age_2", "nominee_age_3", "nominee_age_4"]},
    "nominee_share": {"type": "text", "label": "Share of the deposit, in %", "section": "nominee",
                      "regions": ["nominee_share_1", "nominee_share_2", "nominee_share_3", "nominee_share_4"]}
  },
  "regions": {
    "nominee_name_1": {"page": 1, "bbox": [38, 74, 72, 24]},
    "nominee_age_1": {"page": 1, "bbox": [354, 74, 40, 24]},
    "nominee_share_1": {"page": 1, "bbox": [472, 74, 72, 24]}
  },
  "evidence": {
    "e_max": {"page": 1, "bbox": [163.6, 191.5, 42.6, 10.5]},
    "e_g_or_h": {"page": 1, "bbox": [26.5, 233.5, 201.4, 10.5]},
    "e_total": {"page": 1, "bbox": [169.5, 244.0, 58.9, 10.5]},
    "e_order": {"page": 1, "bbox": [26.5, 254.5, 290.2, 10.5]}
  },
  "validations": [
    {"kind": "sum", "fields": ["nominee_share"], "op": "eq", "value": 100,
     "when": {"field": "nominee_share", "op": "answered"}, "evidenceIds": ["e_total", "e_g_or_h"]}
  ]
}
```

Four rows are printed and the form says "four at most", so `max: 4`; the sum runs over every copy of
`nominee_share`, and only when column (H) is used (a condition on a repeated field holds if any copy meets it).

**5. Dependent children over two pages, more on an extra sheet**

```json
{
  "sections": {
    "child": {"title": "Hijo dependiente", "evidenceIds": ["e_more"],
              "repeat": {"min": 0, "max": null, "ordered": false}}
  },
  "fields": {
    "child_first_name": {"type": "text", "label": "Primer nombre", "section": "child",
                         "regions": ["child_first_name_1", "child_first_name_2", "child_first_name_3",
                                     "child_first_name_4", "child_first_name_5", "child_first_name_6",
                                     "child_first_name_7", "child_first_name_8"]},
    "child_dob": {"type": "date", "label": "Fecha de nacimiento (mes/día/año)", "section": "child",
                  "regions": ["child_dob_1", "child_dob_2", "child_dob_3", "child_dob_4",
                              "child_dob_5", "child_dob_6", "child_dob_7", "child_dob_8"]}
  },
  "regions": {
    "child_first_name_1": {"page": 1, "bbox": [62.6, 58, 130, 11]},
    "child_dob_1": {"page": 1, "bbox": [320, 43, 210, 11]}
  },
  "evidence": {
    "e_more": {"page": 1, "bbox": [6.5, 17.5, 302.0, 11]}
  }
}
```

Copies 1 to 4 are on page 1 and copies 5 to 8 on page 2 (below the page break in the picture, with `page: 2`): each
list simply continues across the break, and `max: null` because an extra sheet is allowed.
