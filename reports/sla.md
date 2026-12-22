# Data checks

| Check | Result | Detail |
|---|---|---|
| staging row count | pass | 64,000 rows (expect about 64,000) |
| customer_id unique | pass | 0 duplicates |
| no nulls in key columns | pass | 0 null rows |
| spend only for buyers | pass | 0 rows with spend but no conversion |
| cube grand total matches staging | pass | cube 64,000 vs staging 64,000 |
| readout freshness | pass | built 0.1 h ago (limit 168 h) |
| arm split near 1/3 each | pass | max deviation under 1 point |
