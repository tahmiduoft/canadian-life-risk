"""Generate printable, self-contained HTML from measured outputs."""

import base64, io, json
from html import escape
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

STYLE = """*{box-sizing:border-box}body{margin:auto;max-width:940px;background:#eaece9;color:#172d33;font:16px/1.5 system-ui,sans-serif}section{background:white;margin:22px 0;padding:32px 42px;border-top:5px solid #17675f}h1,h2{font-family:Georgia,serif;line-height:1.12}h1{font-size:34px}h2{font-size:28px}h3{font-size:18px;color:#17675f}p{margin:10px 0}small{color:#42646a}table{width:100%;border-collapse:collapse;font-size:13px;margin:14px 0}th{text-align:left;background:#edf3f1}td,th{padding:5px;border-bottom:1px solid #d2dbda}img{max-width:100%;width:100%}a{color:#14625d}strong{color:#174d49}@page{size:letter;margin:12mm}@media print{body{background:white;font-size:10.5pt;max-width:none}section{margin:0;padding:6mm 3mm;break-after:page}section:last-child{break-after:auto}img{max-height:83mm;object-fit:contain}table{font-size:9pt}}"""


def html(title, sections):
    blocks = "".join(
        f"<section><small>CANADIAN LIFE INSURANCE · RESEARCH WORKBENCH</small><h2>{h}</h2>{b}</section>"
        for h, b in sections
    )
    return f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{title}</title><style>{STYLE}</style><main>{blocks}</main></html>'


def table(frame):
    return frame.to_html(index=False, float_format=lambda x: f"{x:,.3f}", border=0)


def money(x):
    return f"−${abs(x):,.0f}" if x < 0 else f"${x:,.0f}"


def figure(out, name, draw, description):
    fig, ax = plt.subplots(figsize=(8.5, 3.2), layout="constrained")
    draw(ax)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="x", alpha=0.15)
    fig.savefig(out / (name + ".png"), dpi=140)
    b = io.BytesIO()
    fig.savefig(b, format="png", dpi=125)
    plt.close(fig)
    return f'<img alt="{escape(description)}" src="data:image/png;base64,{base64.b64encode(b.getvalue()).decode()}">'


def render(out, dest):
    dest.mkdir(parents=True, exist_ok=True)
    read = lambda name: pd.read_csv(out / (name + ".csv"))
    load = lambda name: json.loads((out / (name + ".json")).read_text())
    meta = load("run")
    study = meta["observations"]
    full = meta["mode"] == "full"
    title = "Canadian Life Insurance Pricing, Valuation &amp; Risk Analytics"
    qa, support, metrics = (
        read("source_qa"),
        read("split_support"),
        read("model_metrics"),
    )
    test = metrics[metrics.split == "test"]
    chosen = load("selection")["selected"]
    w = load("worked")
    q, v = w["quote"], w["valuation"]
    stress = read("stresses")
    worst = stress.loc[stress.delta_liability.idxmax()]
    base = stress.iloc[0]
    tail = read("tail_metrics")
    gross, net = tail.iloc[0], tail.iloc[1]
    paths = read("simulation_paths")
    ctl, treaty = load("simulation_control"), load("treaty")
    dist = (
        read("experience_by_class")
        .groupby("year")[["expected", "deaths", "exposure"]]
        .sum()
    )

    def plot_ae(ax):
        ax.plot(dist.index, dist.deaths / dist.expected, "o-", color="#146964")
        ax.axhline(1, color="#505e63", ls="--")
        ax.set(
            xlabel="Start of policy year",
            ylabel="Observed / expected deaths",
            title=study,
        )

    ae_chart = figure(
        out, "experience", plot_ae, "Annual aggregate actual to expected deaths"
    )

    def plot_stress(ax):
        s = stress[~stress.scenario.isin(["Base", "Combined adverse"])].sort_values(
            "delta_liability"
        )
        ax.barh(
            s.scenario,
            s.delta_liability / 1e6,
            color=["#247468" if x < 0 else "#ae5236" for x in s.delta_liability],
        )
        ax.axvline(0, color="black", lw=0.8)
        ax.set_xlabel("Change in prospective liability · CAD millions")

    tornado = figure(out, "tornado", plot_stress, "One-factor liability sensitivity")

    def plot_tail(ax):
        a = paths.gross_loss / 1e6
        edges = np.histogram_bin_edges(a, bins=40)
        ax.hist(a, bins=edges, color="#80aca5")
        ax.hist(a[a >= gross.var95 / 1e6], bins=edges, color="#af5537")
        for val, label, color in [
            (gross.var95, "95% VaR", "#893918"),
            (gross.es95, "95% ES", "#172d33"),
        ]:
            ax.axvline(val / 1e6, label=f"{label}  {val/1e6:.2f}m", color=color)
        ax.legend()
        ax.set(xlabel="Lifetime gross PV loss · CAD millions", ylabel="Paths")

    histogram = figure(
        out, "loss", plot_tail, "Distribution with upper loss tail highlighted"
    )
    provenance = (
        f"The official CIA database supplies {qa.physical_rows.sum():,} physical annual records in the 13 comparable files. "
        f"The import repairs one documented split per year. It excludes {qa.outside_scope.sum():,} out-of-scope source cells and "
        f"{qa.excluded_invalid.sum():,} in-scope cells with unusable counts or offsets, including {qa.nonpositive_exposure.sum():,} with nonpositive count exposure. "
        f"Excluded in-scope cells account for {qa.excluded_DthCnt.sum():g} death terminations. Missing or suppressed in-scope records total {qa.missing_or_suppressed.sum():,}. Annual death totals match the description files. "
        f"The largest exposure difference is {qa.exposure_difference.abs().max():.3f} exposed policies and the largest expected-death difference is {qa.expected_difference.abs().max():.4f}, consistent with published rounding."
        if full
        else "This smoke run uses wholly synthetic experience cells and an illustrative mortality curve. Its metrics describe only the fixture."
    )
    selection_text = (
        f"The validation rule selects {chosen}. The training years end in 2018–19, validation ends in 2021–22, and 2022–23 and 2023–24 form the locked test."
        if full
        else "All model metrics on this page are synthetic fixture checks."
    )
    case = f"A synthetic age-40 male non-smoker buys CAD 250,000 for 20 years. The level annual premium is <strong>{money(q['premium'])}</strong> ({q['premium']:.4f} before rounding). Conditional on being active before the sixth payment, the base liability is <strong>{money(v['liability'])}</strong> ({v['liability']:.4f})."
    sections = [
        (
            title,
            f"<h3>Decision summary · lifetime CAD, synthetic book</h3><p>{case}</p><p>The portfolio contains {meta['policies']:,} synthetic contracts in {meta['cohorts']} homogeneous cohorts. Base prospective liability just after acquisition and before the first premium is {money(base.liability)}. The largest scenario, {worst.scenario.lower()}, increases it by {money(worst.delta_liability)}.</p><p>Across {meta['paths']:,} paths the mean gross loss is {money(gross['mean'])}. The worst 5% average {money(gross.es95)}. A 30% quota share lowers that tail measure by {money(treaty['es_reduction'])} at a paired mean cost of {money(treaty['paired_mean_cost'])}.</p>{histogram}<p><strong>Decision.</strong> Obtain treaty quotes and compare the cost with the insurer’s explicit risk appetite before committing. Mortality and cost shocks are illustrative. Product cash flows exclude assets, taxes, statutory capital and counterparty default.</p>",
        ),
        (
            "Experience and reconciliation",
            f"<p>{provenance}</p><p>{study}. The analytical slice contains {support.exposure.sum():,.1f} exposed-policy units, {support.deaths.sum():,.1f} death terminations and {support.expected.sum():,.2f} expected death terminations. Aggregate A/E is {support.deaths.sum()/support.expected.sum():.3f}.</p>{ae_chart}<p>We use base T20 only, age at issue 20–65, known sex and smoking, policy years 1–20. Preferred classes and face bands pool into each analytical cell. Source dimensions remain disjoint. The archive’s multi-year and joint-life tables would overlap or change population. Annual databases before 2011–12 lack a comparable T20 code.</p><p>Count exposure is the publisher’s q-compatible policies exposed. A death is a policy termination. A person can hold multiple policies. No company identifiers are available. Approximate 95% Poisson intervals in experience_by_class.csv ignore dependence and treat the expected basis as fixed. Fractional counts receive a gamma-based approximation.</p>",
        ),
        (
            "Historical model comparison",
            f"<p>{selection_text} We choose the simplest candidate within 1% of the lowest validation count deviance. All candidates predict deaths for exactly the same cells. The flat rate is total training deaths divided by training exposure.</p>{table(test[['model','cells','deaths','predicted','ae','count_deviance','weighted_rate_mae_per_1000']])}<p>The GLM models a multiplier on expected counts through log(expected deaths). Age and duration bands, sex and smoking are known before deaths occur. XGBoost uses 60 depth-two Poisson trees with the same log offset for training and every prediction. Doubling expected counts must double predictions. No outcome, identifier or future-year mean enters the features.</p><p>Deviance sums the Poisson discrepancy over counts. Weighted absolute rate error equals 1,000 times total absolute count error divided by exposure. These measure different aspects of fit. Low-expectation cells total {int(support.cells_under_5_expected.sum()):,} of {int(support.model_cells.sum()):,}. See test_calibration.csv for support by sex and smoking.</p><p>CIA2014 was constructed using 2009–19 experience, overlapping training. The two test periods postdate that basis. Calendar shocks, shifts within age bands and changing company mix limit interpretation. Duration had the greatest tree split gain in the full study, followed by smoking class. Tree gain describes split usage. No classifier effect is causal and no historical fit is projected into future calendar years.</p>",
        ),
        (
            "Pricing and conditional valuation",
            f"<p>{case} Mortality basis: {escape(meta['basis'])}. Issue age advances one attained year per contract anniversary. All 20 contract years fall in the select period. No future mortality trend is assumed.</p><p>Charge premium, 6% variable expense and CAD 45 maintenance at the beginning of each active year. Pay face plus CAD 300 per death at year-end. Apply a 4% lapse probability to survivors. At issue pay CAD 200 once. Discount at 3.5% effective annually.</p><p>Starting active probability S produces Sq deaths and S(1−q)×0.04 lapses. The end-of-year discount factor equals the opening factor divided by 1.035. The pricing numerator is {money(q['pv_benefits'])} in benefits plus {money(q['pv_fixed'])} in fixed expenses. Divide by the premium annuity {q['annuity']:.6f} times (1−0.06−0.05). Expected PV profit is {money(q['pv_profit'])}, or 5% of PV gross premiums.</p><p>To reproduce the reserve, reset active probability to one at duration five, retain the issued premium and project only years 6–20. Exclude sunk acquisition and the pricing profit provision. Subtract PV premiums from PV future benefits plus fixed and variable expenses. A negative liability is allowed.</p>{table(pd.DataFrame([dict(stage='Issue pricing',**{k:q[k] for k in ['pv_benefits','pv_fixed','pv_variable','pv_premiums','liability']}),dict(stage='Duration 5',**{k:v[k] for k in ['pv_benefits','pv_fixed','pv_variable','pv_premiums','liability']})]))}<p>Independent check: a one-year CAD 1,000 contract with q=10%, interest=10%, acquisition=5, maintenance=10, claim expense=20, variable=2% and margin=3% costs (15+102/1.10)/0.95 = CAD 113.40 (rounded). The multi-year test uses backward recursion and a root solver, independent of the forward annuity implementation.</p>",
        ),
        (
            "Sensitivity to prospective assumptions",
            f"<p>Freeze issued terms and premium for all {meta['policies']:,} in-force contracts. Loss and liability share the same perspective at inception after acquisition. A positive change reduces lifetime PV profit by the same amount.</p>{tornado}{table(stress[['scenario','delta_liability','expected_deaths']])}<p>Relative mortality and lapse shocks multiply annual probabilities. Discount shifts are absolute percentage points. Expense inflation compounds from valuation with end-year claim expenses receiving one additional increase. The combined stress applies +20% mortality, −50% lapse, +15% fixed expense level and 2% annual expense inflation, with interest down one point. Slower lapse retains both margin and future claim exposure. Lower interest gives later cash flows more weight. The net signs follow their timing. The first combined-stress row of segment_sensitivity.csv identifies the largest cohort increase.</p>",
        ),
        (
            "Lifetime loss, mitigation and controls",
            f"<p>Each path applies four independent uniform, persistent shocks common to every cohort: mortality ±25%, lapse ±45%, fixed expense ±15% and discount ±125 basis points. Bounds keep annual probabilities valid. This uses an identity correlation matrix with unit eigenvalues. It omits correlated catastrophe and asset scenarios. Draw deaths from active lives and lapses from survivors, each binomial. Discount realized flows using that path’s rate. Separate random streams drive shocks, deaths and lapses.</p>{table(tail[['treatment','mean','sd','p50','p90','var95','es95']])}<p>VaR uses the empirical inverse CDF. Expected shortfall averages the upper 5% of loss mass. Gross mean standard error is {money(gross.se_mean)}. Tail estimates are less precise; convergence.csv gives nested path counts. With common shocks disabled, mean loss {money(ctl['mean'])} differs from analytical {money(ctl['analytical'])} by {ctl['z_score']:.2f} standard errors (acceptance ±4).</p><p>The treaty cedes 30% of premiums and face claims. Commission returns 12% of ceded premiums. The insurer retains all expenses. Using the same deaths, lapses and rates, the treaty costs {money(treaty['paired_mean_cost'])} on average (paired SE {money(treaty['se_cost'])}) and reduces ES by {money(treaty['es_reduction'])}. Cash-flow loss already includes claims; no reserve movement is added.</p><p>Scope includes only the synthetic mix, annual timing and the stated mortality basis. Results are educational. No insurer-specific underwriting, Canadian statutory reserve, IFRS 17 measurement or LICAT calculation is represented.</p><p>Source materials: <a href='https://www.cia-ica.ca/publications/226068de/'>CIA experience archive</a> · <a href='https://www.cia-ica.ca/publications/rp222040t1e/'>CIA2014 table</a> · <a href='https://www.cia-ica.ca/publications/rp222040e/'>construction report</a>.</p>",
        ),
    ]
    (dest / "actuarial-report.html").write_text(
        html("Actuarial technical report", sections)
    )
    review = load("risk_review")
    memo = [
        (
            "Risk review · December 2026",
            f"<h3>For the Risk Director · fictional insurer</h3><p>On the {meta['policies']:,}-policy synthetic book, the combined adverse scenario consumes {money(worst.delta_liability)} of expected lifetime value. Base PV profit after acquisition is {money(base.pv_profit)}. The year-by-year cash-flow extract identifies when claims drive that change.</p>{tornado}<p><strong>Tail decision.</strong> Gross lifetime loss at the 95th percentile is {money(gross.var95)}. The worst 5% average {money(gross.es95)}. Ceding 30% reduces average tail loss to {money(net.es95)}. Expected retained loss rises by {money(treaty['paired_mean_cost'])}. Obtain a priced treaty offer, decide how much tail relief is required, and re-run the same paths using offered terms.</p><p><strong>Controls and owners.</strong> The Chief Actuary owns mortality drift and the treaty review. Treasury should quantify the asset offset to falling rates. Operations should verify unit expenses. The model steward closed the source-unit check after comparing workbooks. At the December 28 example review, {len(review['overdue'])} action is overdue and {len(review['escalate'])} risk meets the escalation threshold. Check the live register for subsequent edits.</p><p><strong>Decision boundary.</strong> Shock ranges are judgmental. Reassess correlated mortality and expense stress, treaty counterparty exposure, and uncertainty in sparse classes before a real purchase. These figures cover 20 years from issue after acquisition in CAD.</p>",
        )
    ]
    (dest / "risk-briefing.html").write_text(html("Risk management briefing", memo))
