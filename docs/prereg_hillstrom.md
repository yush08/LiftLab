# Pre-registration: Hillstrom email test

Written before reading results, the way a marketing analytics team would.

- **Question:** does a merchandise email in the next two weeks raise purchases, and which email (men's or women's) works better?
- **Unit and split:** customer; randomized 1:1:1 into men's email, women's email, no email.
- **Primary metric:** conversion within two weeks.
- **Secondary metrics:** site visit rate, spend per customer.
- **Guardrail:** spend per buyer should not fall (an email should not just pull forward small orders).
- **Validity check:** sample ratio check against a 1/3 split; stop if p < 0.001.
- **Analysis:** Welch difference in means with 95% CI; bootstrap CI for spend; CUPED with prior-year spend; Holm correction across the two arms on the primary metric.
- **Decision rule:** send the arm with the larger significant conversion lift, if its guardrail holds.
