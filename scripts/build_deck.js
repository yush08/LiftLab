// Build reports/liftlab_deck.pptx from reports/deck_data.json.
//   python scripts/deck_data.py && node scripts/build_deck.js   (needs: npm install pptxgenjs)
const path = require("path");
const fs = require("fs");
const pptxgen = require("pptxgenjs");
// Theme colors are written by an apply-theme helper (path in APPLY_THEME); without it the
// deck still builds, with Office's stock theme colors.
let applyTheme = async () => console.warn("APPLY_THEME not set: theme colors not applied");
if (process.env.APPLY_THEME) ({ applyTheme } = require(process.env.APPLY_THEME));

const ROOT = path.resolve(__dirname, "..");
const D = JSON.parse(fs.readFileSync(path.join(ROOT, "reports", "deck_data.json")));
const OUT = path.join(ROOT, "reports", "liftlab_deck.pptx");

const THEME = {
  name: "LiftLab", headFontFace: "Cambria", bodyFontFace: "Calibri",
  colors: { dk1: "1B1F2A", lt1: "FFFFFF", dk2: "1E2761", lt2: "EEF2F8",
            accent1: "257DE0", accent2: "F47230", accent3: "00B894", accent4: "F2A600",
            accent5: "6A4CE2", accent6: "9C9C9C", hlink: "257DE0", folHlink: "6A4CE2" },
};
const HEX = { blue: "257DE0", orange: "F47230", gray: "9C9C9C", grid: "E6E6E6", ink2: "666666" };
const pct = (v, d = 2) => `${(v * 100).toFixed(d)}%`;

(async () => {
  const pres = new pptxgen();
  pres.layout = "LAYOUT_16x9";
  pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
  pres.title = "LiftLab";
  pres.author = "Kumar Ayush";
  const C = pres.SchemeColor;

  pres.defineSlideMaster({
    title: "Dark title", background: { color: C.text2 },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 1.5, w: 8.8, h: 1.2,
          fontSize: 44, bold: true, color: C.background1, valign: "bottom", align: "left" }, text: "" } },
      { placeholder: { options: { name: "body", type: "body", x: 0.6, y: 2.8, w: 8.8, h: 2.3,
          fontSize: 20, color: C.background2, valign: "top", align: "left" }, text: "" } },
    ],
  });
  pres.defineSlideMaster({
    title: "Title only", background: { color: C.background1 },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.5, y: 0.3, w: 9, h: 0.8,
          fontSize: 32, bold: true, color: C.text2, valign: "middle", align: "left" }, text: "" } },
      { text: { text: "LiftLab  |  Kumar Ayush", options: { x: 0.5, y: 5.2, w: 5, h: 0.3, fontSize: 10,
          color: C.accent6, isTextBox: true, margin: 0 } } },
    ],
    slideNumber: { x: 9.0, y: 5.2, w: 0.5, h: 0.3, fontSize: 10, color: C.accent6, align: "right" },
  });

  const chartText = { catAxisLabelColor: HEX.ink2, valAxisLabelColor: HEX.ink2, catAxisLabelFontFace: "+mn-lt",
    valAxisLabelFontFace: "+mn-lt", dataLabelFontFace: "+mn-lt", titleFontFace: "+mn-lt",
    catAxisLabelFontSize: 12, valAxisLabelFontSize: 11, dataLabelFontSize: 12, dataLabelColor: "1B1F2A",
    valGridLine: { color: HEX.grid, size: 0.75 }, catGridLine: { style: "none" } };
  const note = (s, text, y) => s.addText(text, { x: 6.1, y, w: 3.4, h: 0.9, fontSize: 14, color: C.text1,
    valign: "top", isTextBox: true, margin: 0, paraSpaceAfter: 4 });

  // 1. Title
  pres.addSection({ title: "Opening" });
  let s = pres.addSlide({ masterName: "Dark title", sectionTitle: "Opening" });
  s.addText("LiftLab", { placeholder: "title" });
  s.addText("Who to email, who to target with ads, and when to call a test. Two real randomized experiments, 14 million users.",
            { placeholder: "body" });
  s.addNotes("Two public randomized tests: Hillstrom's 64,000-customer email test and Criteo's 14 million-user ad test.");

  // 2. Three findings
  pres.addSection({ title: "Findings" });
  s = pres.addSlide({ masterName: "Title only", sectionTitle: "Findings" });
  s.addText("Three findings", { placeholder: "title" });
  const men = D.arms.find(a => a.arm === "mens_email"), ctl = D.arms.find(a => a.arm === "control");
  const naive = D.peeking.find(p => p.true_lift === 0 && p.method.startsWith("Naive"));
  const cards = [
    [`${(men.conversion_rate / ctl.conversion_rate).toFixed(1)}x`, "conversion with the men's email",
     `${pct(ctl.conversion_rate)} with no email, ${pct(men.conversion_rate)} with it`],
    [`${Math.round(D.share_of_effect_top30 * 100)}%`, "of the ad's extra visits come from the top 30% of users",
     "ranked by a predicted-uplift model"],
    [`${Math.round(naive.reject_rate * 100)}%`, "false wins when a test is checked daily",
     "versus 5% when it is read once or with a sequential boundary"],
  ];
  cards.forEach(([big, label, sub], i) => {
    const x = 0.5 + i * 3.05;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 1.4, w: 2.85, h: 3.4, rectRadius: 0.08,
      fill: { color: C.background2 }, line: { type: "none" }, objectName: `card${i + 1}` });
    s.addText(big, { x: x + 0.25, y: 1.6, w: 2.4, h: 1.1, fontSize: 54, bold: true, color: C.accent1,
      fontFace: THEME.headFontFace, isTextBox: true, margin: 0 });
    s.addText(label, { x: x + 0.25, y: 2.8, w: 2.4, h: 0.9, fontSize: 16, bold: true, color: C.text1,
      valign: "top", isTextBox: true, margin: 0 });
    s.addText(sub, { x: x + 0.25, y: 3.75, w: 2.4, h: 0.9, fontSize: 12, color: C.accent6, valign: "top",
      isTextBox: true, margin: 0 });
  });
  s.addNotes("Each card is backed by a later slide.");

  // 3. Email test
  s = pres.addSlide({ masterName: "Title only", sectionTitle: "Findings" });
  s.addText("Send the men's email to everyone", { placeholder: "title" });
  const order = ["control", "womens_email", "mens_email"], names = ["No email", "Women's email", "Men's email"];
  s.addChart(pres.charts.BAR, [{ name: "Conversion rate", labels: names,
      values: order.map(a => +(D.arms.find(x => x.arm === a).conversion_rate * 100).toFixed(2)) }], {
    x: 0.5, y: 1.3, w: 5.3, h: 3.7, barDir: "col", chartColors: [HEX.blue], barGapWidthPct: 60,
    showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: '0.00"%"', valAxisHidden: true,
    showLegend: false, showTitle: true, title: "Conversion within two weeks (64,000 customers)",
    titleFontSize: 13, titleColor: HEX.ink2, ...chartText });
  const lm = D.lift.find(r => r.arm === "mens_email"), lw = D.lift.find(r => r.arm === "womens_email");
  note(s, [
    { text: `Men's email: +${(lm.abs_lift * 100).toFixed(2)} points`, options: { bold: true, breakLine: true } },
    { text: `95% CI ${(lm.ci_low * 100).toFixed(2)} to ${(lm.ci_high * 100).toFixed(2)}. It beats the women's email (+${(lw.abs_lift * 100).toFixed(2)}) and lifts most spend bands.`, options: {} },
  ], 1.5);
  note(s, [
    { text: "Checks passed", options: { bold: true, breakLine: true } },
    { text: "Even split across the three groups, spend per buyer unchanged, Holm correction for two arms.", options: {} },
  ], 3.2);
  s.addNotes("Pre-registered primary metric: conversion. Guardrail: spend per buyer, delta method.");

  // 4. Qini
  s = pres.addSlide({ masterName: "Title only", sectionTitle: "Findings" });
  s.addText("Show ads to the top 30% only", { placeholder: "title" });
  const labels = [...Array(11).keys()].map(k => `${k * 10}%`);
  s.addChart(pres.charts.LINE, [
    { name: "Best model", labels, values: D.qini["Best model"].map(Math.round) },
    { name: "Random targeting", labels, values: D.qini["Random targeting"].map(Math.round) },
  ], { x: 0.5, y: 1.3, w: 5.3, h: 3.7, chartColors: [HEX.blue, HEX.gray], lineSize: 2, lineDataSymbolSize: 6,
       showLegend: true, legendPos: "b", legendFontFace: "+mn-lt", legendFontSize: 11, legendColor: HEX.ink2,
       showTitle: true, title: "Extra visits caused, by share of users shown the ad",
       titleFontSize: 13, titleColor: HEX.ink2, valAxisLabelFormatCode: "#,##0", ...chartText });
  note(s, [
    { text: `${(D.best.uplift_top30 * 1000).toFixed(1)} extra visits per 1,000`, options: { bold: true, breakLine: true } },
    { text: `in the top 30%, against ${(D.best.uplift_all * 1000).toFixed(1)} per 1,000 on average. Measured on 800,000 held-out users.`, options: {} },
  ], 1.5);
  note(s, [
    { text: "Most of the effect for 30% of the spend", options: { bold: true, breakLine: true } },
    { text: "The remaining 70% of users add only a sixth of the extra visits.", options: {} },
  ], 3.2);
  s.addNotes("S-learner with gradient boosting, 1.2M training rows sampled from 14M. Qini AUC 0.086 vs about 0 for random.");

  // 5. Deciles
  s = pres.addSlide({ masterName: "Title only", sectionTitle: "Findings" });
  s.addText("The effect sits in one decile", { placeholder: "title" });
  s.addChart(pres.charts.BAR, [{ name: "Observed visit lift", labels: D.deciles.map(d => `${d.decile}`),
      values: D.deciles.map(d => +(d.observed_uplift * 100).toFixed(2)) }], {
    x: 0.5, y: 1.3, w: 9, h: 3.4, barDir: "col", chartColors: [HEX.blue], barGapWidthPct: 40,
    showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.0", valAxisHidden: true,
    showLegend: false, showTitle: true, title: "Observed visit lift in points, by decile of predicted uplift (1 = highest)",
    titleFontSize: 13, titleColor: HEX.ink2, ...chartText });
  s.addText("Decile 1 is the audience worth paying for. Deciles 5 to 9 show no measurable lift.",
    { x: 0.5, y: 4.75, w: 9, h: 0.4, fontSize: 14, color: C.text1, isTextBox: true, margin: 0 });
  s.addNotes("Observed lift is treated minus control visit rate within each decile on held-out data.");

  // 6. Peeking
  s = pres.addSlide({ masterName: "Title only", sectionTitle: "Findings" });
  s.addText("Read tests with a stopping rule", { placeholder: "title" });
  const pk = ["Group sequential", "Naive", "Fixed horizon"].map(k => D.peeking.find(p => p.true_lift === 0 && p.method.startsWith(k)));
  s.addChart(pres.charts.BAR, [{ name: "False positive rate", labels: ["Sequential boundary", "Check daily", "Look once, day 28"],
      values: pk.map(p => +(p.reject_rate * 100).toFixed(1)) }], {
    x: 0.5, y: 1.3, w: 5.3, h: 3.7, barDir: "bar", chartColors: [HEX.blue], barGapWidthPct: 50,
    showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: '0.0"%"', valAxisHidden: true,
    showLegend: false, showTitle: true, title: "False wins in 10,000 simulated tests with no real effect",
    titleFontSize: 13, titleColor: HEX.ink2, ...chartText });
  const pw = ["Fixed horizon", "Group sequential"].map(k => D.peeking.find(p => p.true_lift > 0 && p.method.startsWith(k)));
  note(s, [
    { text: "Daily peeking: 27% false wins", options: { bold: true, breakLine: true } },
    { text: "More than five times the 5% the test was designed for.", options: {} },
  ], 1.5);
  note(s, [
    { text: "A boundary keeps it at 5%", options: { bold: true, breakLine: true } },
    { text: `and stops real wins early, on day ${pw[1].avg_stop_day.toFixed(0)} on average, with power ${Math.round(pw[1].reject_rate * 100)}% vs ${Math.round(pw[0].reject_rate * 100)}%.`, options: {} },
  ], 3.2);
  s.addNotes("O'Brien-Fleming style boundary c/sqrt(t), with c calibrated by simulation to hold 5% across 28 daily looks.");

  // 7. Close
  pres.addSection({ title: "Next steps" });
  s = pres.addSlide({ masterName: "Dark title", sectionTitle: "Next steps" });
  s.addText("What I would do next", { placeholder: "title" });
  s.addText([
    { text: "Send the men's email to the whole list, and retest the women's email by spend band", options: { bullet: { type: "number" }, breakLine: true } },
    { text: "Buy ads only for the top 30% by predicted uplift, and check it with a holdout", options: { bullet: { type: "number" }, breakLine: true } },
    { text: "Pre-register every test and read it once or with a sequential boundary", options: { bullet: { type: "number" } } },
  ], { placeholder: "body", fontSize: 18, paraSpaceAfter: 8 });
  s.addNotes("Code, data checks and the Tableau extracts are in the LiftLab repo.");

  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("wrote", OUT);
})();
