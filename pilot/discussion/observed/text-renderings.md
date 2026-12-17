# Text with several correct spellings

## Problem

Forms ask for names, addresses, nationalities and relationships in free text. The same answer can be written in several
correct ways: an address on three lines or with commas, "St." for "Street", "Kenya" for "Kenyan", "Spouse" for
"Husband". About 52% of forms have a name or address box, and about 12% ask for a nationality, country or relationship.

What pilot-2 cannot write down or score:

- **One answer per field.** An expected answer holds exactly one `value`. There is no way to say that other spellings
  are also correct.
- **A near-exact text comparison.** For a text field, the scorer only lowers the case and collapses runs of spaces and
  line breaks before it compares. A different comma, an abbreviation, full-width digits (３), a missing space in a
  Japanese name, a code ("F" for "Female") or another word for the same thing all count as wrong.

Why it matters: this is a Track B problem (filling the form in for a person). A model that fills in a correct address in
another correct style gets the field wrong, exactly as if it had written the wrong postal code. The score cannot tell a
harmless style difference from a real mistake, so it measures formatting habits as much as correctness.

## Examples

### 1. Name and full address in one box (Canada, college enrolment-letter request)

![Name and full address in one box](images/text-renderings-1.png)

**[Field rendering proposal](field-rendering.md).** “HOW TO SEND THE LETTER - tick one” gives the delivery
choice `"renderAs": "tick"`. The name and address field (`mail_to`) stays unchanged.

**Coloured boxes:** blue: one box for the name, street, city, province and postal code; orange: its caption; green: the
same name asked in two parts above.

**What the form says:** One way to receive the letter is by post; the person ticks it and writes the name and the
complete address in the one box below. The same name is also asked above, split into family name and given name(s).

**What goes wrong today:** The address is one text answer. Written on three lines without commas, or with "St." for
"Street", it counts wrong, the same as an address with a wrong postal code.

### 2. Nationality and sex written in words (Kenya, savings co-operative membership form)

![Nationality and sex written in words](images/text-renderings-2.png)

**Coloured boxes:** blue: the Sex and Nationality blanks; red: the email address blank.

**What the form says:** Every answer goes on a dotted line. Sex and nationality are blanks to write in, not tick boxes.

**What goes wrong today:** With "Kenyan" and "Female" in the answer key, a model that writes "Kenya" or "F" gets the
field wrong, the same as a model that writes "Tanzanian". An email address with "_" in place of "." is a real error and
must stay wrong.

### 3. The form prints the name order (US, specialty pharmacy enrolment form)

![The form prints the name order](images/text-renderings-3.png)

**Coloured boxes:** blue: the caregiver's name; orange: the printed order "(Last, First)"; green: the relationship to the
patient.

**What the form says:** One line asks for the name of the patient's parent, caregiver or guardian, last name first, then
first name. Next to it, a line asks how this person is related to the patient.

**What goes wrong today:** With "Smith, Daniel" in the answer key, "Smith Daniel" counts wrong because of the missing
comma, although it keeps the printed order. "Spouse" for "Husband" counts wrong too.

### 4. An address cell in a table of people (Germany, church office form)

![An address cell in a table of people](images/text-renderings-4.png)

**Coloured boxes:** blue: the home address (Wohnanschrift) of the first person; purple: the given name(s) (Vorname(n))
of the first person.

**What the form says:** A table with one row per person: family name, given name(s), date of birth, home address and a
signature column.

**What goes wrong today:** The address cell is one text answer. "Ahornstr.", the usual short form of "Ahornstraße",
counts wrong, the same as a wrong house number. So does the address written on two lines instead of with a comma.
("ss" in place of "ß" already counts right: the case clean-up turns "ß" into "ss".)

### 5. Name and address in Japanese (Japan, disability pension claim)

![Name and address in Japanese](images/text-renderings-5.png)

**Coloured boxes:** blue: the claimant's address (住所) and name (氏名); green: the relationship to the claimant (続柄) in the
first row.

**What the form says:** The top box lists the spouse and children the claimant supports: name, date of birth,
relationship to the claimant and whether they have a disability. Below it, the claimant writes their address and name in
two large boxes.

**What goes wrong today:** A name written without the space between family name and given name counts wrong, and so
does an address with full-width digits (３ for 3), which are common in Japanese writing. 配偶者 (spouse) for 妻 (wife)
counts wrong too.

## Solution

**An LLM judge decides when the answer does not match the answer key.** The scorer first compares text as it does today.
Only if that comparison fails, the judge gets three things: the field's label from the FormSpec, the expected answer and
the model's answer. It says *same* or *different*.

*Same* means the same fact, just as precise, in the order the form asks for:

- **The same fact:** the same person, place, country or relationship. "Kenya" and "Kenyan" name the same country.
- **Just as precise:** the answer still points to one thing only. For a patient's husband, "Spouse" points to the same
  one person; "Relative" could be many people, so it is *different*.
- **In the order the form asks for:** if the label prints an order such as "(Last, First)", an answer in another order
  is *different*. The order of a person's given names is part of the name.

The judge is fixed (same model, same prompt, temperature 0), so scores do not drift between runs.

This is the smallest change that covers all five examples. The examples need no new key in the FormSpec or in the
answer key. Listing every correct spelling in the answer key would not work: no list can hold every address layout,
abbreviation and script variant.

How it is scored: a *same* answer counts right for that field, a *different* answer counts wrong, as today. Only text
fields (type `text`) use the judge. Date and choice fields, and answers given as a status (missing, conflicting,
invalid), are compared as today. Existing pilot-2 FormSpecs and answer keys are used unchanged, and every answer that
counts right today still counts right.

| Answer key → the model writes | Today | New |
| --- | --- | --- |
| "Alex Smith, 1234 Oak Street" → "Alex Smith 1234 Oak Street" | wrong | right (judge: same) |
| "Kenyan" → "Kenya" | wrong | right (judge: same) |
| "Wife" → "Relative" | wrong | wrong (judge: different, less precise) |
| "… V6P 3E2" → "… V6P 3E3" | wrong | wrong (judge: different) |

### Applied to the examples

Each block below shows, per field, what the judge reads (`label` and `expected`, written as in pilot-2) and, under
`judge`, answers a model might write with the judge's decision. Every answer listed counts wrong today.

**1. Name and full address in one box**

```json
{
  "mail_to": {
    "label": "Post it to (write the name and the complete address)",
    "expected": {"value": "Alex Smith, 1234 Oak Street, Vancouver, BC V6P 3E2"},
    "judge": {
      "Alex Smith\n1234 Oak Street\nVancouver BC V6P 3E2": "same",
      "Alex Smith, 1234 Oak St., Vancouver, BC V6P 3E2": "same",
      "Alex Smith, 1234 Oak Street, Vancouver, BC V6P 3E3": "different: another postal code"
    }
  }
}
```

Three lines instead of commas, or "St." for "Street", is the same address; one wrong character in the postal code is
a different address.

**2. Nationality and sex written in words**

```json
{
  "nationality": {
    "label": "Nationality",
    "expected": {"value": "Kenyan"},
    "judge": {"Kenya": "same", "Tanzanian": "different: another country"}
  },
  "sex": {
    "label": "Sex",
    "expected": {"value": "Female"},
    "judge": {"F": "same"}
  },
  "email": {
    "label": "Email address",
    "expected": {"value": "wanjiru.akinyi@example.com"},
    "judge": {"wanjiru_akinyi@example.com": "different: another address"}
  }
}
```

"Kenya" and "F" say the same as "Kenyan" and "Female"; another country, or an email address with "_" for ".", is a
different answer.

**3. The form prints the name order**

```json
{
  "guardian_name": {
    "label": "Parent / caregiver / guardian name (Last, First)",
    "expected": {"value": "Smith, Daniel"},
    "judge": {"Smith Daniel": "same", "Daniel Smith": "different: not in the printed Last, First order"}
  },
  "guardian_relationship": {
    "label": "Relationship to patient",
    "expected": {"value": "Husband"},
    "judge": {"Spouse": "same", "Relative": "different: less precise"}
  }
}
```

The judge forgives the missing comma but not the wrong order, because the label prints "(Last, First)".

**4. An address cell in a table of people**

```json
{
  "address_1": {
    "label": "Wohnanschrift",
    "expected": {"value": "Ahornstraße 17, 96047 Bamberg"},
    "judge": {
      "Ahornstr. 17, 96047 Bamberg": "same",
      "Ahornstraße 17\n96047 Bamberg": "same",
      "Ahornstraße 71, 96047 Bamberg": "different: another house number"
    }
  },
  "given_names_1": {
    "label": "Vorname(n)",
    "expected": {"value": "Lena Marie"},
    "judge": {"Marie Lena": "different: given names in another order"}
  }
}
```

"Str." for "Straße", or a line break for the comma, is the same address; another house number, or the given names
swapped, is a different answer.

**5. Name and address in Japanese**

```json
{
  "claimant_name": {
    "label": "氏名",
    "expected": {"value": "中村 健一"},
    "judge": {"中村健一": "same"}
  },
  "claimant_address": {
    "label": "住所",
    "expected": {"value": "長野県松本市緑町3丁目8番地"},
    "judge": {"長野県松本市緑町３丁目８番地": "same"}
  },
  "spouse_relationship_1": {
    "label": "受給者との続柄",
    "expected": {"value": "妻"},
    "judge": {"配偶者": "same", "家族": "different: less precise"}
  }
}
```

A name without the space, full-width digits, and 配偶者 (spouse) for 妻 (wife) are the same answer; 家族 (family) could be
many people, so it is less precise.
