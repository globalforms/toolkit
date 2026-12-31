# Section titles: whose data is this?

## Problem

Many forms ask the same questions twice, under two headings. "Name" and "Address" appear once under the applicant's
heading and again under the heading for the person submitting the form. "Full name" appears under the client and
again under the deceased. The captions are the same; only the heading says whose data each block holds. About 8% of
the forms in the corpus (82 of 994) have blocks like this.

What pilot-2 cannot write down or score:

- The Track A score never reads a section's `title`. The `sections` score only checks which fields share a section.
- The pilot-2 prompt asks the model to copy section titles in the form's language, but nothing checks that it did.
  An answer key can also hold a shortened or made-up title, and nothing would notice.
- A section's optional `role` does not fill the gap. The README calls it the completion role: who fills the part in.
  That is not whose data it is. On the tombstone form in example 3, the client fills in the deceased person's block.

Why it matters: in Track A (reading the blank form into a FormSpec), a model that swaps the two headings gets the same
score as one that gets them right, as long as it groups the fields correctly. The two blocks then look identical: a
"Name" field in a section of unknown meaning. Track B (filling the form in for a person) already marks a name written
in the wrong block as a wrong value, because it checks each field's value. Track A, which should catch the cause,
does not.

## Examples

### 1. Same captions, only the heading says whose they are (Samoa, bank international draft application)

![Same captions, only the heading says whose they are](images/section-titles-1.png)

**Coloured boxes:** blue: heading of Part A; orange: heading of Part B; green: the same caption "Name" in both blocks.

**What the form says:** Part A asks for the applicant's details (when payment is made in cash). Part B asks for the
details of the person who submits the form. Both parts ask for Name, Address, customer number and two phone
numbers.

**What goes wrong today:** A model that writes Part B's heading on Part A and Part A's heading on Part B gets the same
Track A score as the correct answer. The title is never read, and the fields are grouped the same way.

### 2. Two headings that differ only in the person named (Belgium, cohabitant declaration in French)

![Two headings that differ only in the person named](images/section-titles-2.png)

**Coloured boxes:** blue: heading of Volet 1; orange: heading of Volet 2; green: the "Prénom" boxes, one row per
person.

**What the form says:** Volet 1 asks for details of the household member, Volet 2 for details of the cohabitant. Each
has the same instruction and the same boxes: first name, surname, identification number and health insurance fund.

**What goes wrong today:** A model that writes the household member's heading on the cohabitant's block scores the
same as one that copies the right heading. Nothing in the score says that the second "Prénom" belongs to the
cohabitant.

### 3. A vague title that fits both blocks (country not recorded, tombstone order form)

![A vague title that fits both blocks](images/section-titles-3.png)

**Coloured boxes:** blue: heading of the client block; orange: heading of the deceased block; green: the same caption
"Full name:" in both blocks.

**What the form says:** One table asks for the client's particulars (name, ID number, phone, email, address). The next
asks for the deceased person's particulars (name, dates of birth and death, cemetery, plot number).

**What goes wrong today:** A model can title both blocks "Particulars" and lose nothing. The title no longer says
whose "Full name" each block holds, and the score does not notice.

### 4. Customer and dealer blocks in Japanese (Japan, calibration and repair request)

![Customer and dealer blocks in Japanese](images/section-titles-4.png)

**Coloured boxes:** blue: heading of the customer block ([ご利用者情報], "user information"); orange: heading of the
dealer block ([取次店], "intermediary dealer"); green: the same caption 所属部署 ("department") in both blocks.

**What the form says:** The first table asks for the end user's company, site, department, contact person, address,
phone and fax. The second asks for the same details of the dealer the request goes through.

**What goes wrong today:** A model that writes [取次店] on the customer block, or the customer heading on both, scores
the same as the correct answer.

### 5. A box with no heading (Germany, social insurance contribution refund application)

![A box with no heading](images/section-titles-5.png)

**Coloured boxes:** red: a box with no printed heading; blue: heading of the employee block; green: the employee's
"Name" box.

**What the form says:** A box at the top asks for the employer's establishment number or contribution account number;
no heading is printed above it. Lower down, a heading introduces the employee's details: name, first name, birth name
and date of birth.

**What goes wrong today:** A model that titles the employee block "Daten des Arbeitgebers" (the employer's details)
scores the same as one that copies the printed heading. The box at the top needs no title: the pilot-2 prompt already
asks for `"section": null` when no heading applies.

## Solution

Keep the pilot-2 schema as it is: no new keys. Change what `title` holds, and score it.

1. **The title is the printed heading, word for word,** in the form's own language. The section's `evidenceIds` point
   at where the heading is printed. A field under no printed heading keeps `"section": null`, as the pilot-2 prompt
   already asks. If a block has no printed heading but the answer key still needs it as a section (for example, a rule
   targets it), its title is `""`.
2. **Check each block's title.** Blocks are paired the same way the grouping score pairs them: by the fields they share.
   Both titles are split into words at spaces and punctuation, after Unicode normalisation (NFKC) and ignoring case.
   A title counts as right when:
   - its words and the heading's words are the same, or one set contains the other; and
   - it fits its own block's heading strictly better than any other block's heading (an exact match fits better than
     a partial one).

   For a nested block, the headings of the blocks around it count as its own. A block whose answer-key title is `""`
   is not checked. The result is reported as its own number next to the grouping score, together with a count of
   swaps: blocks whose title fits another block's heading better than its own.

This is the smallest change that covers all five examples. Examples 1, 2 and 4 need the title to be checked against
the printed heading. Example 3 needs the "fits better than any other block" condition, so a title that fits every
block earns nothing. Example 5 shows that a box with no heading adds nothing to check. Allowing a shortened heading keeps
reasonable answers right without any judgement about meaning.

How fields are grouped is scored exactly as before. Existing pilot-2 records still load, since no key changes. Before
their titles are scored, a reviewer checks each title against the printed heading and points its `evidenceIds` at it.

Before (a pilot-2 answer key may hold any title, with no evidence):

```json
{
  "sections": {
    "part_a": {"title": "Applicant", "evidenceIds": []},
    "part_b": {"title": "Other person", "evidenceIds": []}
  }
}
```

After (the printed headings, pointing at where they are printed):

```json
{
  "sections": {
    "part_a": {"title": "Part A  About the applicant (if paying in cash)", "evidenceIds": ["ev_part_a"]},
    "part_b": {"title": "Part B  About the person submitting this form", "evidenceIds": ["ev_part_b"]}
  },
  "evidence": {
    "ev_part_a": {"page": 1, "bbox": [10.5, 8.5, 193.0, 12]},
    "ev_part_b": {"page": 1, "bbox": [10.5, 106.5, 198.5, 12]}
  }
}
```

### Applied to the examples

**1. Applicant and person submitting the form**

```json
{
  "sections": {
    "part_a": {"title": "Part A  About the applicant (if paying in cash)", "evidenceIds": ["ev_part_a"]},
    "part_b": {"title": "Part B  About the person submitting this form", "evidenceIds": ["ev_part_b"]}
  },
  "evidence": {
    "ev_part_a": {"page": 1, "bbox": [10.5, 8.5, 193.0, 12]},
    "ev_part_b": {"page": 1, "bbox": [10.5, 106.5, 198.5, 12]}
  },
  "fields": {
    "a_name": {"label": "Name", "section": "part_a"},
    "a_address": {"label": "Address", "section": "part_a"},
    "b_name": {"label": "Name", "section": "part_b"},
    "b_address": {"label": "Address", "section": "part_b"}
  }
}
```

The shortened title "About the applicant" on Part A is right. The same words on Part B, or the two headings swapped,
are wrong, because each fits the other block's heading better.

**2. Household member and cohabitant**

```json
{
  "sections": {
    "volet1": {"title": "Volet 1 : Renseignements sur le membre du ménage", "evidenceIds": ["ev_volet1"]},
    "volet2": {"title": "Volet 2 : Renseignements sur le cohabitant", "evidenceIds": ["ev_volet2"]}
  },
  "evidence": {
    "ev_volet1": {"page": 1, "bbox": [12.5, 8.5, 226.6, 12]},
    "ev_volet2": {"page": 1, "bbox": [12.5, 144.5, 187.0, 12]}
  },
  "fields": {
    "m_prenom": {"label": "Prénom :", "section": "volet1"},
    "m_nom": {"label": "Nom :", "section": "volet1"},
    "c_prenom": {"label": "Prénom :", "section": "volet2"},
    "c_nom": {"label": "Nom :", "section": "volet2"}
  }
}
```

"Renseignements sur le cohabitant" on Volet 2 is right; "Renseignements sur le membre du ménage" on Volet 2 is wrong,
since it fits Volet 1's heading and not Volet 2's.

**3. Client and deceased**

```json
{
  "sections": {
    "client": {"title": "Client particulars", "evidenceIds": ["ev_client"]},
    "deceased": {"title": "Deceased particulars", "evidenceIds": ["ev_deceased"]}
  },
  "evidence": {
    "ev_client": {"page": 1, "bbox": [12.5, 8.5, 76.5, 12]},
    "ev_deceased": {"page": 1, "bbox": [12.5, 132.5, 93.5, 12]}
  },
  "fields": {
    "c_full_name": {"label": "Full name:", "section": "client"},
    "c_id_number": {"label": "ID number:", "section": "client"},
    "d_full_name": {"label": "Full name:", "section": "deceased"},
    "d_death": {"label": "Date of death:", "section": "deceased"}
  }
}
```

"Particulars" and "Client / deceased particulars" each fit both headings equally well, so on the client block both
are wrong: neither says whose "Full name" this is.

**4. Customer and dealer (Japanese)**

```json
{
  "sections": {
    "customer": {"title": "[ご利用者情報]", "evidenceIds": ["ev_customer"]},
    "dealer": {"title": "[取次店]", "evidenceIds": ["ev_dealer"]}
  },
  "evidence": {
    "ev_customer": {"page": 1, "bbox": [10.5, 8.5, 62.5, 12]},
    "ev_dealer": {"page": 1, "bbox": [10.5, 134.5, 35.5, 12]}
  },
  "fields": {
    "u_company": {"label": "会社名(最終使用者)", "section": "customer"},
    "u_dept": {"label": "所属部署", "section": "customer"},
    "d_company": {"label": "販売店名", "section": "dealer"},
    "d_dept": {"label": "所属部署", "section": "dealer"}
  }
}
```

On the customer block, "ご利用者情報" without brackets is right and "[取次店]" is wrong; but Japanese writes no spaces
between words, so "ご利用者情報欄" (one extra character) and "ユーザー情報" (same meaning, other words) are also counted
wrong, which shows the check under-counts paraphrases.

**5. A box with no heading**

```json
{
  "sections": {
    "employee": {"title": "Daten des Arbeitnehmers", "evidenceIds": ["ev_employee"]}
  },
  "evidence": {
    "ev_employee": {"page": 1, "bbox": [12.5, 152.5, 112.0, 12]}
  },
  "fields": {
    "account_no": {"label": "Nummer des Betriebs / Nummer des Beitragskontos", "section": null},
    "e_name": {"label": "Name", "section": "employee"},
    "e_vorname": {"label": "Vorname", "section": "employee"}
  }
}
```

The top box has no heading, so its field has no section and no title is checked for it; on the employee block,
"Daten des Arbeitgebers" names the other party and is wrong.
