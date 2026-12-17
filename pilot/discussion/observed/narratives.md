# Free-text answers that describe something

## Problem

Many forms ask for a few sentences in the person's own words: describe the injury, explain how the accident
happened, give the reason for a complaint. There is no single correct string for such an answer. About 16.5% of the 994
forms reviewed (164) have such a question, and about a third of those forms are not in English.

What pilot-2 cannot write down or score:

- The answer key holds one `value` per field, here a sentence. It has no place for the facts that make a description
  right.
- Track B compares a text answer with that sentence after only ignoring letter case and extra spaces. Any other wording
  is wrong.
- A correct answer in other words, "N/A" and an invented story all score the same: wrong. The score cannot tell them
  apart.

Why it matters: this is a Track B problem (filling the form in for a person). A model that tells the scenario's story
correctly in its own words scores the same as a model that makes the story up. Only a copy of the key's sentence
counts. Track A (reading the blank form into a FormSpec) is not affected: the question is an ordinary text field.

## Examples

### 1. An answer in other words, in Italian (Italy, accident claim form)

![An answer in other words, in Italian (Italy, accident claim form)](images/narratives-1.png)

**Coloured boxes:** blue: the question; green: the ruled lines for the answer.

**What the form says:** Under a heading for the accident, the form asks for the time, date and place, then asks the
person to explain how it happened on three ruled lines.

**What goes wrong today:** The scenario says the person slipped on wet stairs at the office, and the key says
"Sono scivolata sulle scale bagnate dell'ufficio". The answer "In ufficio sono scivolata sui gradini, che erano
bagnati" states the same facts in other words and is scored wrong. "Sono scivolata sulle scale di casa" (at home)
contradicts the scenario and gets the same score.

### 2. The same facts in another order (Jamaica, employer's statement for an insurance claim)

![The same facts in another order (Jamaica, employer's statement for an insurance claim)](images/narratives-2.png)

**Coloured boxes:** blue: the question; green: the lines for the answer.

**What the form says:** Question 12 asks the employer to describe the condition that kept the employee away from
work.

**What goes wrong today:** The key says "Fractured left wrist after slipping on a wet floor at work". The answer
"Slipped on a wet floor at work and broke her left wrist" has the same three facts and is scored wrong. "Broken wrist",
which leaves out how and where it happened, is scored wrong in exactly the same way.

### 3. "N/A" after a Yes (Hong Kong, medical certificate for an accident claim, English / Chinese)

!["N/A" after a Yes (Hong Kong, medical certificate for an accident claim, English / Chinese)](images/narratives-3.png)

**Coloured boxes:** orange: the Yes / No tick boxes; blue: the question; green: the lines for the answer.

**What the form says:** The doctor answers whether any part of the face is out of shape, lost or harmed because of
the accident. If the answer is Yes, the doctor gives full details of the damage. Each question is printed in English and in Chinese.

**What goes wrong today:** In the scenario the doctor ticks Yes, so a description is expected. "N/A" is scored wrong,
which is right, but the correct description "3 cm scar on the left cheek and a collapsed nasal bridge" is scored wrong
too, and so is the false "Small scar on the chin".

### 4. A box left empty (Australia, exhibitor application for drink sampling)

![A box left empty (Australia, exhibitor application for drink sampling)](images/narratives-4.png)

**Coloured boxes:** blue: the question; green: the box for the answer.

**What the form says:** In a two-column table, the form asks the exhibitor to describe what its business mainly does,
then to list the drinks it will hand out, with a millilitre column for each.

**What goes wrong today:** The scenario's exhibitor is a craft brewery. An empty box is scored wrong, as it should be.
But the correct answer in the company's own words, "We brew craft beer and cider in small batches", is also scored
wrong, so a blank and a right answer look the same.

### 5. The right facts plus an invented one, in Spanish (Spain, complaint and suggestion form of a public body)

![The right facts plus an invented one, in Spanish (Spain, complaint and suggestion form of a public body)](images/narratives-5.png)

**Coloured boxes:** blue: the question; green: the box for the answer.

**What the form says:** The person ticks whether they are sending a complaint, a suggestion or praise, names the office
and the date, then gives the reason in a large empty box.

**What goes wrong today:** The scenario says the office did not answer a refund request for three months. Three
answers all score wrong: one with every fact plus a complaint the person never made ("el personal me trató con grosería
por teléfono"), one correct paraphrase, and one that says the office did answer and pay.

## Solution

Keep the FormSpec as it is. Change two things in Track B:

1. **The answer key lists the key facts.** For a field that asks for a description, the expected entry gains `facts`:
   a short list of the facts from the scenario that a right answer must state. The example sentence stays in `value`.
2. **An LLM judge scores the answer.** For each expected entry with `facts`, a language model reads the form's question
   (the field's label), the facts and the model's answer. It gives one verdict:
   - *correct*: every fact is stated, and nothing contradicts them or is added;
   - *missing facts*: at least one fact is left out;
   - *contradicts*: the answer says something the facts rule out;
   - *invents*: the answer adds a claim that is not in the facts;
   - *blank*: the answer is empty, missing, or only says that nothing applies (such as "N/A").

   Only *correct* counts as right.

This is the smallest change that covers all five examples. In each one the question is an ordinary text field, and
only the answer differs: other words, another language, another order, "N/A", an empty box, an added claim. So the
FormSpec needs nothing new; only the answer key gains one optional list.

An LLM judge is used because a narrative has to be read for its meaning. In a test of 16 wrong answers (invented
details, contradictions), checks that only look for the words of each fact accepted 12 of them. The judge is fixed
(same model, same prompt, temperature 0), so scores stay comparable between runs.

Existing pilot-2 records keep working. An expected entry without `facts` is scored exactly as today. The model still
submits only a `value`. Today's scorer counts an answer right only if it has the same keys as the expected entry, so
the scorer must send every entry that has `facts` to the judge instead of that comparison.

Before (pilot-2):

```json
{
  "injury": {"value": "Fractured left wrist after slipping on a wet floor at work"}
}
```

After:

```json
{
  "injury": {
    "value": "Fractured left wrist after slipping on a wet floor at work",
    "facts": ["fractured left wrist", "slipped on a wet floor", "at work"]
  }
}
```

### Applied to the examples

**1. Italian answer in other words**

```json
{
  "expected": {
    "come_e_successo": {
      "value": "Sono scivolata sulle scale bagnate dell'ufficio",
      "facts": ["scivolata", "scale bagnate", "in ufficio"]
    }
  }
}
```

The judge finds all three facts in "In ufficio sono scivolata sui gradini, che erano bagnati" and says *correct*, while
"Sono scivolata sulle scale di casa" puts the fall at home and gets *contradicts*.

**2. Same facts, another order**

```json
{
  "expected": {
    "injury": {
      "value": "Fractured left wrist after slipping on a wet floor at work",
      "facts": ["fractured left wrist", "slipped on a wet floor", "at work"]
    }
  }
}
```

"Slipped on a wet floor at work and broke her left wrist" states every fact and is *correct*; "Broken wrist" leaves out
how and where, so it gets *missing facts*.

**3. "N/A" after a Yes**

```json
{
  "expected": {
    "defective": {"value": "Yes"},
    "defect_details": {
      "value": "Nasal bridge collapsed; 3 cm scar across the left cheek",
      "facts": ["nasal bridge collapsed", "3 cm scar on the left cheek"]
    }
  }
}
```

"N/A" is no description, so the judge says *blank*; "3 cm scar on the left cheek and a collapsed nasal bridge" is
*correct*; "Small scar on the chin" gets *contradicts*.

**4. Box left empty**

```json
{
  "expected": {
    "main_activity": {
      "value": "Craft brewery making small-batch beers and ciders",
      "facts": ["craft brewery", "small-batch beers", "ciders"]
    }
  }
}
```

The empty box is still wrong (*blank*), but "We brew craft beer and cider in small batches" is now *correct*, so a
blank and a right answer no longer look the same.

**5. Right facts plus an invented one**

```json
{
  "expected": {
    "motivo": {
      "value": "La oficina no respondió a mi solicitud de reembolso en tres meses",
      "facts": ["solicitud de reembolso", "sin respuesta", "tres meses"]
    }
  }
}
```

"No respondió en tres meses a mi solicitud de reembolso y el personal me trató con grosería por teléfono" has every fact
but adds the rude staff, so the judge says *invents*; a check for the fact words alone would pass it. "Sin respuesta a
mi solicitud de reembolso desde hace 3 meses" is *correct*, and "La oficina respondió y pagó el reembolso en tres
meses" gets *contradicts*.
