# Numbers compared as text

## Problem

Many forms ask for an amount, a count, a weight or a percentage: about a quarter of the 994 forms reviewed (about
250). Often the form prints part of the number, or what it is counted in: a decimal comma between boxes, ".00" after
a dollar blank, "000円" after the boxes, or "(%)" after the label.

In pilot-2 every entry field has type `text` or `date`, and the Track B scorer compares a filled-in value with the
answer key as text: for a text field it turns both into strings, ignores case and extra spaces, and checks they are
equal. So:

- the same number written two ways counts as wrong: against a key of 2450.5, the answer "2450.50" is wrong, and against
  a key of 25, the answer 25.0 is wrong;
- when the form prints part of the number ("000円", ".00"), nothing says whether the answer key holds what the person
  writes in the boxes (500) or the amount the form means (500000).

This matters for Track B (filling in a form for a person). A model that writes the right number can score the same as
a model that writes a wrong one, depending only on how it formats the number. Track A (reading the blank form into a
FormSpec) is not affected.

## Examples

### 1. A printed comma before the cents (Belgium, income statement in Dutch)

![A printed comma before the cents](images/numbers-1.png)

**Coloured boxes:** blue: label; green: the boxes (one answer region); orange: the printed decimal comma.

**What the form says:** The total income in euros goes in eight boxes, then a printed comma, then two boxes for the
cents.

**What goes wrong today:** The person writes 2450 before the comma and 50 after it, so the amount is 2450.5. With
2450.5 as the key, the answer "2450.50" counts as wrong, the same as a truly wrong answer such as 245050 (the comma
ignored). The Belgian way of writing it, "2.450,50", is also wrong.

### 2. Printed ".00" after a dollar blank (likely US, orthotics deposit agreement)

![Printed ".00" after a dollar blank](images/numbers-2.png)

**Coloured boxes:** blue: label and "$"; green: the blank (answer region); orange: the printed ".00".

**What the form says:** The person pays a $159.00 deposit today and can choose to pay the $75.00 mould and fitting
fee now instead of billing it to insurance. The total paid when the moulds are taken goes in a blank between "$" and a
printed ".00".

**What goes wrong today:** If the person pays the deposit and the fitting fee, the total is 234. With 234 as the
key, only "234" or 234 count as right; "234.00" and 234.0 count as wrong although they are the same number.

### 3. Printed "000円" after the boxes (Japan, savings withdrawal form)

![Printed "000円" after the boxes](images/numbers-3.png)

**Coloured boxes:** blue: label ("amount"); green: the boxes to write in; orange: the printed "000"; purple: "円" (yen).

**What the form says:** The amount boxes are followed by a printed "0 0 0 円", so the boxes hold thousands of yen. The
form's own sample (printed in red on the form, grey here) fills the boxes with 5 0 0, meaning ¥500,000.

**What goes wrong today:** pilot-2 does not say whether the key should hold 500 (what goes in the boxes) or 500000 (the
amount the form means). A model that answers 500000 is right against one key and wrong against the other, and
"500,000" is wrong against both.

### 4. A percentage (Botswana, business know-your-customer form)

![A percentage](images/numbers-4.png)

**Coloured boxes:** blue: label with "(%)"; green: the short blank (answer region).

**What the form says:** Each owner of the business gives their share of ownership in per cent, in a small box after
the label.

**What goes wrong today:** If the owner holds a quarter of the business, the key is 25. The answer "25" counts as right
but 25.0 counts as wrong. Nothing says whether the key should hold 25 or 0.25.

### 5. A printed decimal comma inside a weight box (South Africa, medical scheme wellness form)

![A printed decimal comma inside a weight box](images/numbers-5.png)

**Coloured boxes:** blue: label; green: the box (answer region); orange: the printed decimal comma.

**What the form says:** "Weight", then one box with a comma already printed in it; the person writes the kilograms
before the comma and the decimal after it.

**What goes wrong today:** For 72,5 kg the key is 72.5. The answer "72.50" counts as wrong, the same as a model that
ignores the comma (725) or moves it (7.25), which are wrong numbers.

## Solution

Keep the FormSpec as it is. Change two things, both in Track B:

1. **The answer key stores the number itself, as the full amount the form means.** The key is a JSON number: 2450.5
   for the income total, 234 for "$\_\_\_.00", 500000 for "\_\_\_000円", 25 for "(%)". Account, phone and policy
   numbers are not amounts: their keys stay text (JSON strings).
2. **When the key is a JSON number, the scorer compares numbers, not text.** An answer counts as a plain number if it
   is a JSON number, or a string made only of digits with an optional leading minus and an optional "." before the
   decimals (spaces around it are ignored). "2450.50" and 2450.5 are the same number, so the answer counts as right.
   "$234.00", "25%", "500,000" and "2.450,50" are not plain numbers, so they stay wrong. A different number, such as
   725 for 72.5, is simply wrong.

This is the smallest change that covers all five examples. The number comparison covers the same number written in
different ways (examples 1, 2, 4 and 5). The rule for the key settles which number the key holds when the form prints
part of it (examples 3 and 4). Nothing is added to the FormSpec, so Track A and the field types stay as they are.

Existing pilot-2 records keep working. Keys stored as strings are still compared as text, exactly as today. Some keys
on main already hold JSON numbers (for example the charges in the bundled annotated claim fixture, such as 120). For
those, every answer that counts as right today ("120" or 120) still counts as right, and "120.00" or 120.0 now count
as right too.

The same answer key for example 3, before and after. In pilot-2 the key could be written as "500", "500000" or
"500,000", and each one accepts different answers:

```json
{"expected": {"amount": {"value": "500"}}}
```

With the change, the key is the full amount as a number, and 500000 or 500000.0 both count as right:

```json
{"expected": {"amount": {"value": 500000}}}
```

### Applied to the examples

The JSON below shows only the field, its answer region and its answer key (`expected`, which sits in the Track B
reference next to the FormSpec). Boxes are in points on page 1 of each picture.

**1. A printed comma before the cents**

```json
{
  "fields": {"tot": {"type": "text", "label": "Total income: EUR", "regions": ["r_tot"]}},
  "regions": {"r_tot": {"page": 1, "bbox": [310, 116, 148, 16]}},
  "expected": {"tot": {"value": 2450.5}}
}
```

"2450.50" and 2450.5 now count as right; "2.450,50" is not a plain number and 245050 is a different number, so both
stay wrong.

**2. Printed ".00" after a dollar blank**

```json
{
  "fields": {"deposit": {"type": "text", "label": "AMOUNT PAID WHEN MOULDS ARE TAKEN: $", "regions": ["r_deposit"]}},
  "regions": {"r_deposit": {"page": 1, "bbox": [213, 149, 50, 14]}},
  "expected": {"deposit": {"value": 234}}
}
```

The ".00" is printed, so the key is simply 234; "234.00" and 234.0 now count as right, and "$234.00" stays wrong.

**3. Printed "000円" after the boxes**

```json
{
  "fields": {"amount": {"type": "text", "label": "金額", "regions": ["r_amount"]}},
  "regions": {"r_amount": {"page": 1, "bbox": [170, 36, 110, 28]}},
  "expected": {"amount": {"value": 500000}}
}
```

The key holds the amount the form means, 500000, not the 500 written in the boxes; an answer of 500 copied the boxes
and is wrong.

**4. A percentage**

```json
{
  "fields": {"own_pct": {"type": "text", "label": "Ownership share (%)", "regions": ["r_own_pct"]}},
  "regions": {"r_own_pct": {"page": 1, "bbox": [470, 96, 24, 13]}},
  "expected": {"own_pct": {"value": 25}}
}
```

The key holds 25, the number written next to "(%)"; "25" and 25.0 now count as right, while "25%" and 0.25 stay wrong.

**5. A printed decimal comma inside a weight box**

```json
{
  "fields": {"weight": {"type": "text", "label": "Weight:", "regions": ["r_weight"]}},
  "regions": {"r_weight": {"page": 1, "bbox": [60, 10, 150, 24]}},
  "expected": {"weight": {"value": 72.5}}
}
```

"72.50" now counts as right; 725 (comma ignored) and 7.25 (comma moved) are different numbers and stay wrong.
