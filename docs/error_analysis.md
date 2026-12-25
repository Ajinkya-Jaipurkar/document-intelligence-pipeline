# Error analysis

The mistakes below come from the single test run (`a3961ead`). Nothing was changed after reading
them, because then the test score would no longer be a fair one. To list them all:
`uv run python -m evaluation.errors a3961ead`

## 1. Expiration dates: the length is right there, the start is not

Recall is 77%, the lowest of all fields. In all 10 missed dates the LLM did find the clause and a
term length. In 9 it gave no usable start date, so our code could not compute the end.

- **Vitalibis hosting agreement.** One year from the effective date, which is "the later of the dates
  shown by the signatures". The LLM quoted both clauses but did not read the signature dates.
- **Turnkey Capital.** "The term of this Agreement is twenty-four (24) months", with no start named.
  CUAD counts from the agreement date. We return null, which follows the rule "never guess".

## 2. One mistake is our own check

**Neoforma.** The contract runs until "the day prior to the second anniversary of the Effective
Date". The LLM answered two years, which is right. Our unit check saw the word "day" but not "year"
in the quote and rejected it. The check was added after a dev mistake, and "anniversary" was not
considered.

## 3. Agreement dates: a rule that helped on dev and hurt on test

Prompt v2 says to use the latest signing date when nothing else is given. On test, all 5 wrong
values are another date in the contract, such as a signature date.

- **Xencor.** CUAD: 10 February 2012. Ours: 16 February 2012, the date beside a signature.

## 4. Termination for convenience: the hardest field to define

F1 is 81%, the lowest. Some mistakes are ours and some come from a broad label.

- **Ours, Xencor.** We said yes, but the right depends on the project failing "for scientific,
  technical or business reasons".
- **Ours, Garrett Motion.** We missed "may be terminated by Honeywell at any time, in its sole
  discretion".
- **Label, Paratek.** CUAD says yes, but the labelled sentence ends a scope of work "without
  terminating this Agreement".

## 5. Right answers scored as wrong

The matching rules were fixed before any LLM ran, so these stay counted as mistakes.

- **Governing law.** All 3 wrong values are wording: "Swiss" for Switzerland, "English" for England,
  "United States of America" for United States.
- **Parties.** Some labels contain an entry that is not a party, such as "Parties" or "FDIC". Others
  differ slightly from the contract: CUAD wrote "SIMPLY HERBAL", the contract says "SIMPLY HERBALS".

## 6. Quotes the LLM changed

In 13 of the 26 retried contracts, the first answer had a quote that is not in the contract. Most
were corrected on a retry. In 3 contracts the liability cap quote still failed after three attempts,
so the value became null.

## What to try next, on dev only

1. If the term has no stated start, return its length instead of losing it.
2. Accept "anniversary" as years in the unit check.
3. Map adjectives such as "Swiss" to country names.
4. Read signature dates in a separate step.
