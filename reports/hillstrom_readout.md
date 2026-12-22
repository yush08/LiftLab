# Hillstrom email test: readout

- Customers: 64,000
- Sample ratio check: p = 0.904 (OK)
- Control conversion: 0.573%; smallest lift this test could detect at 80% power: 0.205% points

| Arm | Metric | Method | Control | Treatment | Lift | 95% CI | p | p (Holm) |
|---|---|---|---|---|---|---|---|---|
| mens_email | Site visit rate | welch | 10.617% | 18.276% | 7.659% | [6.995%, 8.323%] | 1.4e-112 |  |
| mens_email | Conversion rate | welch | 0.573% | 1.253% | 0.681% | [0.500%, 0.861%] | 1.5e-13 | 3e-13 |
| mens_email | Spend per customer ($) | welch | 0.653 | 1.423 | 0.770 | [0.485, 1.055] | 1.2e-07 |  |
| mens_email | Spend per customer ($) | bootstrap | 0.653 | 1.423 | 0.770 | [0.482, 1.041] | 1.2e-07 |  |
| mens_email | Spend per customer ($) | cuped (theta=0.0012) | 0.654 | 1.421 | 0.767 | [0.483, 1.052] | 1.3e-07 |  |
| womens_email | Site visit rate | welch | 10.617% | 15.140% | 4.523% | [3.889%, 5.157%] | 2.4e-44 |  |
| womens_email | Conversion rate | welch | 0.573% | 0.884% | 0.311% | [0.150%, 0.472%] | 0.00016 | 0.00016 |
| womens_email | Spend per customer ($) | welch | 0.653 | 1.077 | 0.424 | [0.169, 0.680] | 0.0011 |  |
| womens_email | Spend per customer ($) | bootstrap | 0.653 | 1.077 | 0.424 | [0.173, 0.680] | 0.0011 |  |
| womens_email | Spend per customer ($) | cuped (theta=0.0010) | 0.654 | 1.076 | 0.423 | [0.167, 0.678] | 0.0012 |  |

- CUPED on spend for mens_email cut variance by 0.0%.
- CUPED on spend for womens_email cut variance by 0.0%.

## Guardrail: spend per buyer

| Arm | Control | Treatment | Difference | 95% CI | Passed |
|---|---|---|---|---|---|
| mens_email | $114.00 | $113.53 | $-0.48 | [$-23.07, $22.11] | yes |
| womens_email | $114.00 | $121.89 | $7.89 | [$-15.72, $31.51] | yes |

## Conversion lift by prior-year spend segment

| Arm | Segment | Lift | 95% CI | p (Holm, 28 tests) |
|---|---|---|---|---|
| mens_email | 1) $0 - $100 | 0.50% | [0.24%, 0.76%] | 0.0042 |
| mens_email | 2) $100 - $200 | 0.48% | [0.16%, 0.81%] | 0.087 |
| mens_email | 3) $200 - $350 | 0.85% | [0.39%, 1.30%] | 0.0072 |
| mens_email | 4) $350 - $500 | 0.87% | [0.12%, 1.62%] | 0.32 |
| mens_email | 5) $500 - $750 | 0.83% | [0.16%, 1.51%] | 0.26 |
| mens_email | 6) $750 - $1,000 | 2.00% | [0.68%, 3.32%] | 0.076 |
| mens_email | 7) $1,000 + | 0.93% | [-0.87%, 2.73%] | 1 |
| womens_email | 1) $0 - $100 | 0.38% | [0.13%, 0.63%] | 0.069 |
| womens_email | 2) $100 - $200 | 0.37% | [0.06%, 0.68%] | 0.29 |
| womens_email | 3) $200 - $350 | -0.07% | [-0.42%, 0.28%] | 1 |
| womens_email | 4) $350 - $500 | -0.22% | [-0.82%, 0.39%] | 1 |
| womens_email | 5) $500 - $750 | 1.02% | [0.32%, 1.71%] | 0.093 |
| womens_email | 6) $750 - $1,000 | 0.87% | [-0.21%, 1.95%] | 1 |
| womens_email | 7) $1,000 + | 1.13% | [-0.76%, 3.02%] | 1 |
