# Units of a value

## Problem

Many forms print the unit or currency of an answer near the box instead of in the question: a note in a corner says
every figure is in millimetres, a column header says the amounts are in New Zealand dollars, or "kgs" follows the blank.
About 14% of the 994 forms reviewed (about 135) print a unit or currency for an answer.

Pilot-2 has no place to write this down:

- its checks on answers (`validations`) cover only date format, length, digits and a checksum, not units;
- a field has no unit key, so the unit of a box, or the currency behind a bare "$", is never part of the answer key.

Why it matters:

- **Track A** (reading the blank form into a FormSpec): a model that reads centimetres where the form says millimetres,
  or US dollars on a Jamaican loan, writes the same pilot-2 spec as a model that reads it right, so both get the same
  score.
- **Track B** (filling the form in for a person): a person's facts may come in another unit, such as a weight in pounds.
  The spec does not say which unit the box expects, so a test that checks the conversion has nothing in the spec to
  ground it.

## Examples

### 1. One note gives the unit for eight boxes (Germany, sail measurement sheet)

![One note gives the unit for eight boxes](images/units-1.png)

**Coloured boxes:** blue: the printed unit (one note in the corner); green: the 8 boxes it applies to.

**What the form says:** A note in the top corner says that all measurements are in mm. The rows ask for sail lengths,
two from the boat's papers and six measured by the owner, and none of the row captions names a unit.

**What goes wrong today:** Pilot-2 can record the eight boxes but not the note. A model that takes the numbers as
centimetres writes the same spec as one that takes them as millimetres.

### 2. The currency is in the column header; each box shows only "$" (New Zealand, cargo claim form)

![The currency is in the column header; each box shows only "$"](images/units-2.png)

**Coloured boxes:** blue: the printed currency (header and total); green: the 7 row amounts and the total.

**What the form says:** The last column is headed "Amount", with "NZ$" under it. Each row's box shows only "$", and
the total row says "NZ$" again.

**What goes wrong today:** The currency cannot be recorded. A model that takes the "$" in each row as US dollars writes
the same spec as one that reads New Zealand dollars from the header.

### 3. The "$" by the box means Jamaican dollars, because the form names Jamaica (Jamaica, credit union loan agreement)

![The "$" by the box means Jamaican dollars, because the form names Jamaica](images/units-3.png)

**Coloured boxes:** blue: printed unit ($, %); purple: the country named on the form; green: answer boxes.

**What the form says:** The amount lent, the repayment terms and the sum in figures each have a "$" before the box.
The interest rate box is followed by "% a month". The bold small print says the whole loan falls due if the borrower
settles outside Jamaica without giving six months' notice.

**What goes wrong today:** "$" alone can mean many currencies, and pilot-2 cannot record which one the form means. A
model that reads the amounts as US dollars scores the same as one that reads Jamaican dollars.

### 4. The "$" by the box; a US state in the address makes it US dollars (United States, marina storage agreement)

![The "$" by the box; a US state in the address makes it US dollars](images/units-4.png)

**Coloured boxes:** blue: printed unit ($); green: answer box; purple: the business address, with a US state and ZIP
code.

**What the form says:** The payment box is labelled "Amount to charge $". The line at the top of the form gives the
business's town, the state abbreviation "NY" and a ZIP code. The form never writes "USA".

**What goes wrong today:** Pilot-2 cannot record that the "$" is US dollars, nor point to the address that settles it.
A model that leaves the currency open and one that resolves it get the same score.

### 5. "kgs" and "cm" after the blanks, and BMI with no unit (Zimbabwe, lifestyle questionnaire)

!["kgs" and "cm" after the blanks, and BMI with no unit](images/units-5.png)

**Coloured boxes:** blue: printed unit (after the blank); green: blanks with a unit; orange: a blank with no unit.

**What the form says:** Under a heading for body measurements, the weight blank is followed by "kgs" and the height
blank by "cm". The BMI blank has no unit.

**What goes wrong today:** Pilot-2 cannot record kg or cm, so it also cannot record that BMI has none. A model that
invents a unit for BMI scores the same as one that does not.

## Solution

Keep the spec as it is and add one new kind of validation, `unit`. Validations are the records pilot-2 already uses
for checks on an answer (date format, length, digits, checksum).

1. A `unit` record names the unit, lists the boxes (fields) it applies to, and points with `evidenceIds` to where the
   form prints it. One record can cover many boxes, as a note or a column header does.
2. The unit comes from a fixed list: currency codes (USD, NZD, JMD and the others), `%`, and units such as mm, cm, kg,
   mL, Cel (the standard code for degrees Celsius), years and months. Printed spellings are tidied up: "kgs" becomes
   kg, "ml" becomes mL.
3. A currency is named from the form's own text: a currency code or name, a symbol that means only one currency (€, ₹),
   or a country named on the form (a US state or ZIP code counts). When there is none of these, the record keeps the
   bare symbol (`"$"`).

A `unit` record does not limit what is typed in the box: the box holds the number, and the record says what it is
measured in. This is the smallest change that covers all five examples: one record shape handles a shared note
(example 1), a column header (2), a symbol made clear by the country (3, 4) and a unit after the blank (5), and a box
with no printed unit simply gets no record (BMI in 5).

**Scoring.** In Track A, `unit` records are scored like the other validations, in the diagnostic `validation`
component: each pair (box, unit) is one claim. The model is right for a box only if it gives the same unit for it.
A missing unit counts as missed, an extra unit (such as one for BMI) counts as extra, and a wrong unit counts as both.
In Track B, a test can give a fact in another unit and expect the converted number in the box (154 lb gives 69.9 in
the kg box); the `unit` record is what grounds that expected answer.

**Existing pilot-2 records** stay valid as they are. They contain no `unit` records, so they say nothing about units.
A reference spec needs its units added before unit claims are scored against it; otherwise every unit a model writes
would count as extra.

The same box written both ways (example 5, the weight):

```json
{
  "pilot-2": {
    "validations": []
  },
  "new": {
    "validations": [
      {"kind": "unit", "unit": "kg", "fields": ["weight"], "evidenceIds": ["e_kgs"]}
    ]
  }
}
```

### Applied to the examples

**1. One note for eight boxes**

```json
{
  "evidence": {
    "e_mm": {"page": 1, "bbox": [435.5, 14, 51.5, 12]}
  },
  "validations": [
    {
      "kind": "unit",
      "unit": "mm",
      "fields": ["p", "e", "g1", "g2", "g3", "g4", "g5", "keder"],
      "evidenceIds": ["e_mm"]
    }
  ]
}
```

One record covers all eight boxes and points to the note in the corner; the boxes themselves are written as before.

**2. Currency in the column header**

```json
{
  "evidence": {
    "e_nzd_col": {"page": 1, "bbox": [470.4, 25.5, 19.1, 11]},
    "e_nzd_total": {"page": 1, "bbox": [434, 171.5, 19.1, 11]}
  },
  "validations": [
    {
      "kind": "unit",
      "unit": "NZD",
      "fields": ["amount", "total"],
      "evidenceIds": ["e_nzd_col", "e_nzd_total"]
    }
  ]
}
```

The seven rows are copies of one row; the [repeating blocks document](repeats.md) shows how to mark them as copies.
Here only the unit matters, so the record names the rows' amount field once, plus the total. The currency is NZD,
not the bare "$" in each box.

**3. "$" made clear by the country**

```json
{
  "evidence": {
    "e_dollar1": {"page": 1, "bbox": [46.8, 10.5, 6.4, 11]},
    "e_dollar2": {"page": 1, "bbox": [37.9, 30.5, 6.4, 11]},
    "e_dollar3": {"page": 1, "bbox": [406.0, 126.5, 6.4, 11]},
    "e_jamaica": {"page": 1, "bbox": [11, 248.5, 33.6, 11]},
    "e_pct": {"page": 1, "bbox": [344.0, 198.5, 9.1, 11]}
  },
  "validations": [
    {
      "kind": "unit",
      "unit": "JMD",
      "fields": ["borrowed", "terms", "sum_figures"],
      "evidenceIds": ["e_dollar1", "e_dollar2", "e_dollar3", "e_jamaica"]
    },
    {
      "kind": "unit",
      "unit": "%",
      "fields": ["rate"],
      "evidenceIds": ["e_pct"]
    }
  ]
}
```

The "$" becomes Jamaican dollars because the form names Jamaica, and the record points to that word as well as to each
"$"; the rate gets `%`, and "a month" stays in the question's label.

**4. "$" made clear by a US address**

```json
{
  "evidence": {
    "e_dollar": {"page": 1, "bbox": [93.0, 170.5, 7.0, 12]},
    "e_ny": {"page": 1, "bbox": [124.9, 10, 272.1, 13]}
  },
  "validations": [
    {
      "kind": "unit",
      "unit": "USD",
      "fields": ["paid"],
      "evidenceIds": ["e_dollar", "e_ny"]
    }
  ]
}
```

A US state and ZIP code count as naming the country, so the "$" is US dollars; with no such cue the record would keep
`"$"`.

**5. Units after the blanks**

```json
{
  "evidence": {
    "e_kgs": {"page": 1, "bbox": [99.0, 42.5, 18.0, 12]},
    "e_cm": {"page": 1, "bbox": [216.0, 42.5, 16.0, 12]}
  },
  "validations": [
    {"kind": "unit", "unit": "kg", "fields": ["weight"], "evidenceIds": ["e_kgs"]},
    {"kind": "unit", "unit": "cm", "fields": ["height"], "evidenceIds": ["e_cm"]}
  ]
}
```

The printed "kgs" is written as the standard code kg; BMI has no printed unit, so it gets no record, and a model that
adds one is counted wrong for it.
