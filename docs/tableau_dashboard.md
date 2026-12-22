# Building the LiftLab dashboards in Tableau Public

This is the complete, paint-by-numbers guide to building **four** Tableau Public
workbooks from LiftLab's CSV extracts, plus a step-by-step publishing and
sign-in walkthrough.

> **Publishing is your manual step.** Everything up to the moment you press
> *Save to Tableau Public* is prepared here. Signing in and publishing happen
> through **your** Tableau Public account — LiftLab never signs in for you and
> never claims a dashboard is published. When you have published, send me the
> public URL and I will record it in the README.

Tableau Public is free. Workbooks saved there are **public**. That is fine for
LiftLab: both datasets are public research datasets (Hillstrom 2008, Criteo
2018), the Criteo features are anonymized (`f0…f11`), and the extracts contain
**no personal data** — only aggregates and model outputs.

---

## 0. The extracts

Run `make run` (or `python scripts/run_pipeline.py`) to regenerate these from the
warehouse. They are written to `exports/` and are deterministic — the same
pipeline run always produces the same numbers.

| File | Feeds workbook | Contents |
|---|---|---|
| `arm_summary.csv` | 1, 4 | Hillstrom: customers, visit/conversion rate, spend per customer, by arm |
| `readout_results.csv` | 1, 2 | Lift + 95% CI for each arm × metric (Welch + bootstrap) |
| `readout_segments.csv` | 2 | Lift by prior-spend segment, with raw and Holm-adjusted p |
| `readout_guardrail.csv` | 2 | Spend-per-buyer guardrail: diff, CI, pass/fail |
| `campaign_cube.csv` | 2 | Conversion/spend by arm × segment × zip × channel, with subtotals |
| `segment_lift.csv` | 2 | Conversion/spend lift by prior-spend segment (compact) |
| `criteo_arm_summary.csv` | 1 | Criteo: users, visit/conversion rate, by treatment |
| `uplift_models.csv` | 3 | Per-model Qini AUC, top-30% vs random extra visits |
| `uplift_qini.csv` | 3 | Qini curve points (users targeted → incremental visits) per model |
| `uplift_deciles.csv` | 3 | Observed visit lift by decile of predicted uplift, per model |
| `peeking_simulation.csv` | 4 | False-positive rate + power + stop day per stopping rule |
| `data_quality_checks.csv` | 4 | The 7 SLA checks (name, pass/FAIL, detail) |

In Tableau: **Connect → To a File → Text file**, open each CSV you need, and keep
each file as its **own data source** (do not join them). Tableau reads the header
row as field names automatically.

---

## 1. The colour system (use these exact hex values)

These are LiftLab's validated palette — the same colours the web app uses, so the
Tableau workbooks match the product. Categorical colours are assigned in fixed
order; never let Tableau auto-cycle.

| Role | Hex | Used for |
|---|---|---|
| Series 1 (blue) | `#257DE0` | Men's email · treatment · S-learner · primary |
| Series 2 (orange) | `#F47230` | Women's email · women's segment · T-learner |
| Series 3 (aqua) | `#00B894` | X-learner · third series |
| Series 4 (yellow) | `#F2A600` | Treatment-only model · fourth series |
| Series 5 (pink) | `#EE7FAC` | fifth series if needed |
| Baseline grey | `#C2C2C2` | Control arm · random-targeting baseline · reference |
| Status good | `#0AAC23` | check passed |
| Status critical | `#DC3C3D` | check failed |
| Sequential ramp | `#CCE3FD → #6AABF1 → #257DE0 → #1757AC` | magnitude / deciles |

To set a categorical colour: double-click the colour legend → click each member →
pick the hex above. Text (labels, titles, axis) stays in the default dark ink —
never colour the numbers to match the marks.

---

## 2. Reusable calculated fields

Create these once per data source that needs them (right-click in the Data pane →
**Create → Calculated Field**):

```
// readout_results / readout_segments — show lift in percentage points
Lift (pts)        =  [Abs Lift] * 100          // readout_results
CI low (pts)      =  [Ci Low]   * 100
CI high (pts)     =  [Ci High]  * 100

// readout_segments uses [Lift], [Ci Low], [Ci High] directly (already in points? no —
// they are proportions; multiply by 100 the same way):
Seg Lift (pts)    =  [Lift] * 100

// arm_summary — rates as percentages
Conv %            =  [Conversion Rate] * 100
Visit %           =  [Visit Rate] * 100

// arm_summary — arm share, for the SRM view (workbook 4)
Arm share         =  SUM([Customers]) / TOTAL(SUM([Customers]))

// criteo_arm_summary
Criteo Visit %    =  [Visit Rate] * 100

// readout_results / segments — significance flag for colour or shape
Significant       =  IIF([Ci Low] > 0 OR [Ci High] < 0, "Significant", "Not significant")
```

A categorical field such as `arm` or `model` goes on **Color**; a measure such as
`Lift (pts)` goes on **Columns** or **Rows**.

---

## Workbook 1 — Executive Marketing Overview

**Audience:** leadership. One screen, headline numbers first, detail below.
**Data sources:** `arm_summary`, `readout_results`, `criteo_arm_summary`, `uplift_models`.

### Sheet 1.1 — KPI tiles (four BANs)

Make four one-number worksheets (big aggregate number, "BAN"). For each: drag the
measure to **Text**, set the mark type to **Text**, hide axes/headers, and give it
a short title.

| Tile | Data source | Field on Text | Filter | Shows |
|---|---|---|---|---|
| Men's email conversion lift | readout_results | `Lift (pts)` | metric = `converted`, arm = `mens_email`, method = `welch` | **+0.68 pts** |
| Relative lift | readout_results | `Rel Lift` ×100 | same | **+119%** |
| Criteo visit-rate lift | criteo_arm_summary | computed `Criteo Visit %` for treatment=1 minus treatment=0 | — | **+1.03 pts** |
| Targeting efficiency | uplift_models | `Extra Visits Per 1000 Top30` for S-learner | model contains "S-learner" | **26.1 / 1k** |

> For the Criteo tile, either make a calc `(visit_rate when treatment=1) − (when
> treatment=0)` with a LOD, or just type the two rates on the tile subtitle — the
> values are 3.82% → 4.85%.

### Sheet 1.2 — Conversion rate by arm

- Data: `arm_summary`. **Columns:** `arm`. **Rows:** `Conv %`. Mark: **Bar**.
- **Color** by `arm`: control `#C2C2C2`, mens_email `#257DE0`, womens_email `#F47230`.
- Sort arms control → women's → men's. Label each bar with `Conv %` (1 decimal).
- **Annotation (add as a caption above the sheet):**
  *"Men's email lifts conversion from 0.57% to 1.25%; women's email to 0.88%."*

### Sheet 1.3 — Email lift with confidence interval (the headline)

- Data: `readout_results`, filter `method = welch`, `metric = converted`.
- **Rows:** `arm` (mens_email, womens_email). **Columns:** `Lift (pts)`. Mark: **Circle**.
- Add the CI: drag `CI low (pts)` and `CI high (pts)` to **Detail**, then add a
  reference band (Analytics pane → Reference Band, per cell, from `CI low (pts)` to
  `CI high (pts)`), or use a Gantt/line mark spanning the two. Add a constant
  reference line at **0**.
- Colour the circles blue `#257DE0`.
- **Annotation:** *"Men's email: +0.68 pts, 95% CI [0.50, 0.86] — clear of zero,
  so significant."*

### Sheet 1.4 — Criteo advertising effect

- Data: `criteo_arm_summary`. **Columns:** `treatment` (relabel 0 = "No ad", 1 = "Ad").
  **Rows:** `Criteo Visit %`. Mark: **Bar**. Colour: No ad `#C2C2C2`, Ad `#257DE0`.
- **Annotation:** *"Advertising lifts visit rate from 3.82% to 4.85% (+1.03 pts)."*

### Dashboard 1

- New dashboard, size **1200 × 800** (fixed).
- Top row: the four KPI tiles side by side (each ~290 px wide).
- Middle row: 1.2 (left) and 1.3 (right).
- Bottom row: 1.4 full width (or beside a text box summarising the readout).
- Title: **"LiftLab — Executive Marketing Overview"**. Add a one-line subtitle:
  *"Randomized email and advertising experiments. Measured outcomes only."*

---

## Workbook 2 — A/B Experiment Analysis

**Audience:** analysts. **Data sources:** `readout_results`, `readout_segments`,
`readout_guardrail`, `campaign_cube`.

### Sheet 2.1 — Lift forest plot

- Data: `readout_results`, filter `method = welch`. Put `metric` on the **Filter**
  shelf set to "Show Filter" (so the viewer switches visited/converted/spend).
- **Rows:** `arm`. **Columns:** `Lift (pts)`. Mark: **Circle**.
- CI as a reference band or Gantt from `CI low (pts)` to `CI high (pts)` (see 1.3).
- Constant reference line at **0**. Colour circles by `Significant` (blue
  `#257DE0` significant, grey `#C2C2C2` not).
- **Annotation:** *"A 95% CI that clears zero means the arm beat control on that
  metric."*

### Sheet 2.2 — Segment lift (with multiple-testing control)

- Data: `readout_segments`, filter `metric = converted`.
- **Rows:** `history_segment`. **Columns:** `Seg Lift (pts)`. **Color:** `arm`
  (men's blue, women's orange). CI error bars from `ci_low`/`ci_high` ×100.
- Reference line at **0**.
- Add `p_holm` to **Tooltip** and note in the caption that Holm controls the
  family-wise error rate across the segment tests.
- **Annotation:** *"Lift is largest in the highest prior-spend segments; Holm-
  adjusted p-values guard against false positives from testing many segments."*

### Sheet 2.3 — Guardrail check

- Data: `readout_guardrail`. **Rows:** `arm`. **Columns:** `diff` (spend per
  buyer). Mark: **Bar** or **Circle** with CI band from `ci_low`/`ci_high`.
- Reference line at **0**. Colour by `passed` (green `#0AAC23`).
- **Annotation:** *"Neither email changes spend-per-buyer: both CIs span zero, so
  both guardrails pass."*

### Sheet 2.4 — Cube explorer

- Data: `campaign_cube`. Put `grouping_id` on **Filter → Show Filter** (15 = grand
  total, 0 = full detail). Add `history_segment`, `zip_type`, `purchase_channel`
  as **Show Filter** too.
- **Columns:** `arm`. **Rows:** computed `conversions / customers` (conversion
  rate). Mark: **Bar**. Use the `ALL` rows for subtotals.
- **Annotation:** *"Slice the experiment by segment, zip type and channel; the
  lift holds across slices."*

### Dashboard 2

- 1200 × 800. Top: 2.1 (left) + 2.3 (right). Middle: 2.2 full width. Bottom: 2.4.
- Title: **"LiftLab — A/B Experiment Analysis"**. Keep the `metric` filter visible.

---

## Workbook 3 — Uplift & Customer Segmentation

**Audience:** data science / marketing ops. **Data sources:** `uplift_qini`,
`uplift_deciles`, `uplift_models`.

> **Caption this workbook with the causal caveat** (it matters for interview
> defensibility): *"These models **rank** customers by predicted responsiveness
> on held-out data. Ranking is predictive, not causal; a feature that ranks well
> is not proven to cause the treatment response. The treatment-only baseline is
> competitive here, so the business case for a complex model is modest."*

### Sheet 3.1 — Qini curves

- Data: `uplift_qini`. **Columns:** `users_targeted`. **Rows:** `incremental_visits`.
  **Color:** `model`. Mark: **Line**.
- Assign model colours in fixed order: S-learner `#257DE0`, T-learner `#F47230`,
  X-learner `#00B894`, Treatment-only `#F2A600`, Random `#C2C2C2`.
- The Random line is the diagonal baseline — leave it grey and label it at its end.
- **Annotation:** *"Higher curve = better ranking. All learners beat random; they
  sit close together."*

### Sheet 3.2 — Model comparison (Qini AUC)

- Data: `uplift_models`. **Rows:** `model` (sorted by AUC descending). **Columns:**
  `qini_auc`. Mark: **Bar**, coloured per the fixed order above. Label with AUC (3 dp).
- **Annotation:** *"Qini AUC: Treatment-only 0.078, S-learner 0.077, X-learner
  0.076, T-learner 0.072, Random −0.002. The baseline edges the learners — expected
  when responders and visitors overlap."*

### Sheet 3.3 — Uplift by decile

- Data: `uplift_deciles`, filter `model` to the **S-learner**. **Columns:** `decile`.
  **Rows:** `observed_uplift`. Mark: **Bar**, sequential ramp by `observed_uplift`.
- **Annotation:** *"Observed visit lift falls monotonically from the top decile —
  the ranking separates responders from non-responders on held-out data."*

### Sheet 3.4 — Targeting efficiency

- Data: `uplift_models`. **Rows:** `model`. **Columns:** Measure Values with
  `extra_visits_per_1000_top30` and `extra_visits_per_1000_random` side by side
  (or a dumbbell). Colour top-30% blue, random grey.
- **Annotation:** *"Targeting the top 30% by S-learner score yields 26.1 extra
  visits per 1,000 vs 9.5 for random — about 2.7× more efficient."*

### Dashboard 3

- 1200 × 800. Top: 3.1 (left, large) + 3.2 (right). Bottom: 3.3 (left) + 3.4 (right).
- Title: **"LiftLab — Uplift & Customer Segmentation"**. Put the causal-caveat
  caption in a text box at the bottom.

---

## Workbook 4 — Experiment Health & Data Quality

**Audience:** ops / reviewers. **Data sources:** `data_quality_checks`,
`peeking_simulation`, `arm_summary`.

### Sheet 4.1 — Data-quality checks

- Data: `data_quality_checks`. **Rows:** `check`. **Columns:** nothing (text table).
  Put `status` and `detail` on **Text**. **Color** by `passed` (green `#0AAC23`
  true, red `#DC3C3D` false) and add a shape (✔/✖) so state is not colour-alone.
- **Annotation:** *"All 7 SLA checks pass: row counts, uniqueness, nulls, spend
  integrity, cube reconciliation, freshness and arm balance."*

### Sheet 4.2 — Arm allocation (SRM)

- Data: `arm_summary`. **Columns:** `arm`. **Rows:** `Arm share`. Mark: **Bar**.
  Add a constant reference line at **0.3333**. Label bars with `Arm share` (%).
- Colour control grey, men's blue, women's orange (consistent with workbook 1).
- **Annotation:** *"Each arm holds ~33% of customers; the sample-ratio-mismatch
  check passes (max deviation under 1 point)."*

### Sheet 4.3 — Peeking false-positive rate

- Data: `peeking_simulation`, filter `true_lift = 0`. **Rows:** `method`.
  **Columns:** `reject_rate`. Mark: **Bar**. Constant reference line at **0.05**.
- Colour the naive-peeking bar red `#DC3C3D`, the two valid rules grey/blue.
- **Annotation:** *"Peeking daily and stopping at the first significant result
  gives a 27.6% false-positive rate — 5½× the nominal 5%. A single fixed look
  (4.85%) or an O'Brien-Fleming sequential boundary (4.93%) stays at 5%."*

### Sheet 4.4 — Power & stopping day (optional)

- Data: `peeking_simulation`, filter `true_lift = 0.01`. Show `reject_rate` (power)
  and `avg_stop_day` per `method`. **Annotation:** *"The sequential rule keeps
  power while stopping earlier on average than the fixed look."*

### Dashboard 4

- 1200 × 800. Top: 4.1 (left) + 4.2 (right). Bottom: 4.3 (left) + 4.4 (right).
- Title: **"LiftLab — Experiment Health & Data Quality"**.

---

## 3. Publishing to Tableau Public (your manual steps)

I cannot sign in or publish for you — that needs your Tableau account and your
credentials, which only you should enter. Here is exactly what to do.

1. **Get a free account.** Go to <https://public.tableau.com> → *Sign Up*. Confirm
   your email. (Skip if you already have one.)
2. **Install Tableau Public Desktop** (free, Windows):
   <https://public.tableau.com/en-us/s/download>. Install and open it.
3. **Connect the data.** *Connect → To a File → Text file* → open the CSV(s) for the
   workbook you are building, from `D:\PROJECTS\liftlab\exports\`. Repeat per data
   source.
4. **Build** the sheets and dashboard for that workbook per the sections above.
5. **Publish.** Menu **File → Save to Tableau Public As…** (older builds: *Server →
   Tableau Public → Save to Tableau Public*). A sign-in dialog appears — **you**
   enter your Tableau Public email and password there. Give the workbook a name
   (e.g. `LiftLab — Executive Marketing Overview`) and save.
6. Tableau opens your browser at the **public URL** of the workbook. That URL is
   what you share.
7. Repeat for all four workbooks. You can also arrange all four dashboards as tabs
   in one workbook and publish once — your choice.

**Privacy reminder:** Tableau Public is fully public and Tableau may index it.
That is acceptable here because the extracts are public-dataset aggregates with no
personal data. Do not upload the raw DuckDB file or any file outside `exports/`.

**When you have published:** send me the public URL(s). I will add them to the
README and `DASHBOARD_GUIDE.md`. I will not describe any dashboard as published
until you confirm it is live.

---

## 4. Refresh workflow

Tableau Public does not refresh CSV extracts on its own. To update after a data
change:

1. `python scripts/run_pipeline.py` — regenerates all 12 extracts in `exports/`
   deterministically (and re-runs the SLA checks).
2. In each workbook: *Data → Refresh* (or *Data → [source] → Edit Connection* if the
   path changed), confirm the data looks right, then **Save to Tableau Public**
   again to overwrite the published version.

Every pipeline run also stamps the extracts' provenance into
`reports/manifest.json` and `marts.{dataset,model}_versions`, so a published
dashboard can always be traced to the exact dataset and model versions behind it.
