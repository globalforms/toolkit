# Dates in the Republic of China calendar

This observation applies the [FormSpec change process](../../CONTRIBUTE.MD#proposing-a-formspec-change). Many Taiwan forms print 中華民國 in the date area, so 1912 is year 1. This affects reading the form (Track A) and filling it (Track B).

## Observation

![A refund receipt that ends with an ROC date line](images/roc-date.png)

**Coloured boxes:** blue: the printed calendar; green: the date area. Redrawn from a real Taiwan form in our own wording.

| The form prints | 1 May 2024 is written | A mistake |
| --- | --- | --- |
| 中華民國＿年＿月＿日 | 113 / 5 / 1 | 2024 / 5 / 1 |

## What the pilot does now

Checked on `pilot-2` and `pilot-metrics-2`.

| Check | Value | Result |
| --- | --- | --- |
| `date_format`, any of the three formats | 113年5月1日 | Rejected. All three formats need a four-digit year. |
| Track B | 113年5月1日 | Wrong |
| Track B | 2024-05-01 | Correct |

The spec cannot say which calendar the form prints, and Track B rewards the date that does not fit the form.

## Corpus evidence

Of 834 blank Chinese PDF forms from Mainland China, Hong Kong, Taiwan and Macau, 36 have an ROC date area to fill. All 36 are among the 84 Taiwan forms. They come from 7 organisations and about 30 templates. None is in the 200-form pilot shortlist, which has one Taiwan form.

## Proposed change

The closest record today is a date field with no validation. The proposal adds one:

| Today | Proposed |
| --- | --- |
| `"validations": []` | `"validations": [{"kind": "date_format", "fields": ["date"], "format": "Y年M月D日", "calendar": "roc", "evidenceIds": ["calendar_label"]}]` |

- **Values.** `calendar` is `gregorian` or `roc`. Leaving it out means `gregorian`, so older specs keep their meaning.
- **Evidence.** 中華民國 or 民國 printed before the year.
- **Track A.** The calendar counts in the `validation` diagnostic and not in the ranked components.
- **Track B.** A field with the `roc` calendar expects the date as the form prints it. Other dates stay in ISO form.

| Case in [the sample](../../fixtures/roc-date/review.json) | Before | After |
| --- | --- | --- |
| Track A, calendar left out | Cannot be recorded | `validation` 0 TP, 1 FP, 1 FN. Ranked components unchanged. |
| Track B, 113年5月1日 | 3/4 | 4/4 |
| Track B, 2024-05-01 | 4/4 | 3/4 |

The change touches the schema, the prediction and completion prompts, and the Track B scorer. The annotation UI does not edit validations yet. Incident, Length and Locker keep their scores.

## Other calendars

The same parameter can take more calendars later. The corpus counts cover forms with a text layer:

| Calendar | Forms with a date area in this calendar | Forms searched | In the 200-form shortlist |
| --- | ---: | ---: | ---: |
| Japanese era | 1,087 | 2,761 | 7 |
| Thai Buddhist Era | 57 | 404 | 0 |

## Open questions

- Should Track B expect the date as the form prints it, as proposed here, or an ISO date with a separate check of the printed form ([#23](https://github.com/globalforms/toolkit/pull/23))?
- What should the next schema and scorer versions be called?
