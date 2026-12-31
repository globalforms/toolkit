# Labels compared character by character

## Problem

Every field has a label: the caption printed next to its box. Many captions can be copied down in more than one
faithful way. A caption may carry a printed hint such as "(DD/MM/YYYY)", be printed in two languages, start with a
question number, or not exist as one line at all, as with a table cell named by its row and its column. About 22% of
forms have such a caption (an estimate of about 217 of 994 sampled forms).

What pilot-2 cannot score:

- **Near misses.** The scorer compares labels after only two clean-ups: capitals become small letters, and runs of
  spaces become one space. One missing space, a dash for a slash or an added colon makes the label wrong.
- **How wrong a label is.** A label is either right or wrong. A missing space counts the same as a caption copied from
  the wrong box.
- **A right field with a slightly different label.** A field counts as right only if its boxes, type, options,
  cardinality and label are all right. A label off by one character turns a correct field into one wrong
  prediction and one missed field.

Why it matters: in Track A (reading the blank form into a FormSpec), a model that finds every box and type correctly
but writes "Date of birth/Fecha de nacimiento" instead of "Date of birth / Fecha de nacimiento" gets no credit for
that field: it counts as one wrong prediction and one missed field, which costs more than leaving the field out. The score then measures how a caption was typed, not whether the model read
the right caption. Track B (filling the form in) does not compare labels, so it is not affected.

## Examples

### 1. One caption in two languages (US, food bank client form, English / Spanish)

![One caption in two languages](images/labels-1.png)

**Coloured boxes:** blue: the printed caption, English and Spanish; green: the answer line.

**What the form says:** Each caption is printed in English, then a slash, then in Spanish. The date of birth line
reads "Date of birth / Fecha de nacimiento", followed by a blank line.

**What goes wrong today:** The answer key keeps both halves. A model that writes "Date of birth/Fecha de nacimiento"
(no spaces around the slash) or "date of birth - fecha de nacimiento" gets the field wrong, exactly as if it had
written "Date of birth" and left out the Spanish half.

### 2. A date format printed in the caption (Australia, health fund authority form)

![A date format printed in the caption](images/labels-2.png)

**Coloured boxes:** blue: the caption; orange: the printed format hint; green: the answer box.

**What the form says:** A row of the member details table asks for the date of birth and prints the format
"(DD/MM/YYYY)" right after the caption, followed by a colon.

**What goes wrong today:** The answer key keeps the hint and drops the colon: "Date of birth (DD/MM/YYYY)". A model
that also copies the colon gets the field wrong. So does a model that leaves out the hint, and the score cannot tell
these two apart.

### 3. A question number in front of the caption (Hong Kong, health insurance proposal, English / Chinese)

![A question number in front of the caption](images/labels-3.png)

**Coloured boxes:** orange: the question number "5." and the item letter "(a)"; blue: the caption, English and
Chinese; green: the Yes / No tick boxes.

**What the form says:** A list of health questions, each with a number, an item letter, an English caption and the
same caption in Chinese below it. Each item has a Yes and a No tick box.

**What goes wrong today:** The answer key is "5. (a) Heart disease or stroke 心臟病或中風". A model that leaves out
"5.", or the whole number, gets the field wrong. So does a model that leaves out the Chinese half, which loses much
more of the caption.

### 4. A table cell named by its row and its column (Canada, physician statement)

![A table cell named by its row and its column](images/labels-4.png)

**Coloured boxes:** blue: the row header; purple: the column header; green: the cell.

**What the form says:** A table lists daily activities in its rows. The last column asks for the date help was first
needed, in the format MMM/DD/YYYY. Each cell is an answer box.

**What goes wrong today:** No printed line names the cell, so the answer key has to pick one way to write it. Here it
is "row / column": "Bathing / Date help was first needed (MMM/DD/YYYY)". A model that writes the same two headers with
a dash, or in the other order, gets the field wrong, the same as a model that gives only the column header.

### 5. Short labels, and a label from the wrong box (Malaysia, takaful declaration, English / Malay)

![Short labels, and a label from the wrong box](images/labels-5.png)

**Coloured boxes:** blue: the date caption; green: the date box; teal: the identity card caption; purple: the
identity card box.

**What the form says:** Each caption is printed in English, then a slash, then in Malay in grey italics, then a colon:
"Date / Tarikh :" and "IC number / No. kad pengenalan :".

**What goes wrong today:** A model that writes "Date/Tarikh :" on the date box gets the field wrong. A model that
swaps the two captions also gets the fields wrong, and pilot-2 counts both mistakes the same way.

## Solution

Score labels with a **text edit distance** instead of an exact match. The edit distance is the smallest number of
single characters to add, remove or replace to turn one label into the other.

**label score = 1 − (edit distance) / (length of the longer label)**

Both labels first get today's clean-up (small letters, single spaces). A label that matches the answer key scores 1.
A small difference costs a little. A missing half of the caption or the wrong caption costs a lot.

The label score is reported on its own, for each matched field. Whether a field is right no longer depends on its
label: the field check keeps its boxes, type, options and cardinality, as today. So one missing space can no longer
make a whole field wrong.

This is the smallest change that covers all five examples. It needs no new key and no change to the FormSpec format:
the `label` string stays as it is. It does not need a rule for each kind of caption (hint, two languages, question
number, row and column). Existing pilot-2 answer keys stay valid as they are. Their field scores can only stay the
same or go up, because one check is taken out of the field test.

| Answer key: "Date of birth / Fecha de nacimiento". The model writes… | Today | New score |
| --- | --- | --- |
| "Date of birth/Fecha de nacimiento" | wrong | 0.94 |
| "Date of birth" | wrong | 0.37 |

In the tables below, "Today" is the result of the pilot-2 scorer on main for the field, with everything else right.
"New score" is the label score defined above.

### Applied to the examples

**1. One caption in two languages**

```json
{
  "fields": {
    "dob": {
      "type": "date",
      "label": "Date of birth / Fecha de nacimiento",
      "regions": ["r_dob"],
      "evidenceIds": ["e_dob"]
    }
  },
  "regions": {"r_dob": {"page": 1, "bbox": [162.1, 104.0, 80.0, 12.0]}},
  "evidence": {"e_dob": {"page": 1, "bbox": [14.5, 104.5, 143.1, 12.0]}}
}
```

| The model writes | Today | New score |
| --- | --- | --- |
| "Date of birth / Fecha de nacimiento" | right | 1.00 |
| "Date of birth/Fecha de nacimiento" | wrong | 0.94 |
| "date of birth - fecha de nacimiento" | wrong | 0.97 |
| "Date of birth" | wrong | 0.37 |

Small differences (missing spaces, a dash for a slash, small letters) cost a few points; leaving out the Spanish half
loses most of the score.

**2. A date format printed in the caption**

```json
{
  "fields": {
    "dob": {
      "type": "date",
      "label": "Date of birth (DD/MM/YYYY)",
      "regions": ["r_dob"],
      "evidenceIds": ["e_dob"]
    }
  },
  "regions": {"r_dob": {"page": 1, "bbox": [141.5, 53.0, 364.5, 16.0]}},
  "evidence": {"e_dob": {"page": 1, "bbox": [15.0, 56.0, 119.5, 11.0]}}
}
```

| The model writes | Today | New score |
| --- | --- | --- |
| "Date of birth (DD/MM/YYYY)" | right | 1.00 |
| "Date of birth (DD/MM/YYYY):" | wrong | 0.96 |
| "Date of birth" | wrong | 0.50 |

An added colon costs almost nothing; leaving out the printed hint "(DD/MM/YYYY)" loses half the score.

**3. A question number in front of the caption**

```json
{
  "fields": {
    "q5a": {
      "type": "choice",
      "label": "5. (a) Heart disease or stroke 心臟病或中風",
      "options": {"Yes 有": "r_yes", "No 否": "r_no"},
      "regions": ["r_yes", "r_no"],
      "evidenceIds": ["e_5a"]
    }
  },
  "regions": {
    "r_yes": {"page": 1, "bbox": [443.0, 53.0, 9.0, 9.0]},
    "r_no": {"page": 1, "bbox": [478.0, 53.0, 9.0, 9.0]}
  },
  "evidence": {"e_5a": {"page": 1, "bbox": [12.8, 48.5, 131.7, 24.0]}}
}
```

| The model writes | Today | New score |
| --- | --- | --- |
| "5. (a) Heart disease or stroke 心臟病或中風" | right | 1.00 |
| "(a) Heart disease or stroke 心臟病或中風" | wrong | 0.92 |
| "Heart disease or stroke 心臟病或中風" | wrong | 0.81 |
| "Heart disease or stroke" | wrong | 0.62 |

Leaving out the question number costs a little; leaving out the Chinese half of the caption costs much more.

**4. A table cell named by its row and its column**

```json
{
  "fields": {
    "bathing_date": {
      "type": "date",
      "label": "Bathing / Date help was first needed (MMM/DD/YYYY)",
      "regions": ["r_bathing"],
      "evidenceIds": ["e_row", "e_col"]
    }
  },
  "regions": {"r_bathing": {"page": 1, "bbox": [415.5, 49.5, 115.0, 11.0]}},
  "evidence": {
    "e_row": {"page": 1, "bbox": [10.8, 50.3, 29.5, 10.4]},
    "e_col": {"page": 1, "bbox": [416.5, 10.5, 57.8, 31.0]}
  }
}
```

| The model writes | Today | New score |
| --- | --- | --- |
| "Bathing / Date help was first needed (MMM/DD/YYYY)" | right | 1.00 |
| "Bathing - Date help was first needed (MMM/DD/YYYY)" | wrong | 0.98 |
| "Date help was first needed (MMM/DD/YYYY)" | wrong | 0.80 |
| "Date help was first needed (MMM/DD/YYYY) / Bathing" | wrong | 0.60 |

The answer key picks "row / column". A dash instead of the slash costs almost nothing. Leaving out the row header
loses a fifth of the score. Writing the column header first loses 40%, because edit distance compares characters in
order, but it still scores well above 0.

**5. Short labels, and a label from the wrong box**

```json
{
  "fields": {
    "date": {
      "type": "date",
      "label": "Date / Tarikh",
      "regions": ["r_date"],
      "evidenceIds": ["e_date"]
    },
    "ic_number": {
      "type": "text",
      "label": "IC number / No. kad pengenalan",
      "regions": ["r_ic"],
      "evidenceIds": ["e_ic"]
    }
  },
  "regions": {
    "r_date": {"page": 1, "bbox": [300.0, 35.0, 186.0, 16.0]},
    "r_ic": {"page": 1, "bbox": [300.0, 59.0, 186.0, 16.0]}
  },
  "evidence": {
    "e_date": {"page": 1, "bbox": [10.5, 38.5, 59.0, 12.0]},
    "e_ic": {"page": 1, "bbox": [10.5, 62.5, 137.6, 12.0]}
  }
}
```

| The model writes on the date box | Today | New score |
| --- | --- | --- |
| "Date/Tarikh :" | wrong | 0.69 |
| "Date" | wrong | 0.31 |
| "IC number / No. kad pengenalan" (the two captions swapped) | wrong | 0.17 |

A short label loses more for the same small change ("Date/Tarikh :" differs in 4 of 13 characters), and a caption
from another box scores close to 0.
