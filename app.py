from pathlib import Path
import io
import json
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from streamlit_local_storage import LocalStorage
from shale_gas_analysis_shmin_grad import identify_sweet_intervals, plot_logs

ROOT = Path(__file__).resolve().parent
DATA_FILE = ROOT / "DataFrame_for_Ranking.xlsx"
st.set_page_config(page_title="Sweet Interval Ranking", page_icon="🪨", layout="wide")
st.markdown("""
<style>
.block-container {padding-top: 1.7rem; padding-bottom: 2.5rem;}
[data-testid="stMetric"] {background:#f5f7fa;border:1px solid #e5eaf0;padding:12px 16px;border-radius:12px;}
[data-testid="stDataFrame"] {width:100% !important; min-width:0 !important;}
[data-testid="stDataFrame"] [role="grid"] {width:100% !important;}
</style>
""", unsafe_allow_html=True)

@st.cache_data
def load_data():
    if not DATA_FILE.exists():
        raise FileNotFoundError("The bundled DataFrame_for_Ranking.xlsx is missing.")
    return pd.read_excel(DATA_FILE)

try:
    df = load_data()
except Exception as e:
    st.error(f"Dataset loading failed: {e}")
    st.stop()

st.title("Shale Gas Sweet Interval Ranking")
st.caption("Sweet interval identification, scoring and ranking from pre-loaded well-log and laboratory data.")
st.sidebar.header("Analysis settings")

# Saved settings live in this browser's local storage, not on the Streamlit server.
# They are restored automatically when the same browser opens the app again.
# Use a fresh component namespace to avoid stale/corrupt state left by the earlier
# component instance. The browser storage item itself is versioned as well.
try:
    local_storage = LocalStorage(key="sweet_interval_parameters_v2")
    stored_items = local_storage.getAll()
    if not isinstance(stored_items, dict):
        stored_items = {}
    saved_parameters_raw = stored_items.get("sweet_interval_ranking_parameters_v2")
except Exception:
    local_storage = None
    saved_parameters_raw = None
try:
    if isinstance(saved_parameters_raw, str):
        saved_parameters = json.loads(saved_parameters_raw)
    elif isinstance(saved_parameters_raw, dict):
        saved_parameters = saved_parameters_raw
    else:
        saved_parameters = {}
    if not isinstance(saved_parameters, dict):
        saved_parameters = {}
except (TypeError, ValueError, json.JSONDecodeError):
    saved_parameters = {}

def parameter_default(name, default, minimum, maximum, integer=False):
    try:
        value = saved_parameters.get(name, default)
        value = int(value) if integer else float(value)
        return max(minimum, min(maximum, value))
    except (TypeError, ValueError):
        return default

with st.sidebar.expander("Interval Identification Criteria", expanded=False):
    st.caption("These criteria control sample qualification and interval construction.")
    toc_threshold = st.number_input("TOC cut-off (wt. %)", 0.01, 100.0, parameter_default("toc_threshold", 5.0, 0.01, 100.0), 0.1, key="param_toc_threshold")
    vro_threshold = st.number_input("Vro cut-off (%)", 0.01, 100.0, parameter_default("vro_threshold", 1.0, 0.01, 100.0), 0.05, key="param_vro_threshold")
    gas_threshold = st.number_input("Total gas cut-off (m³/t)", 0.01, 100.0, parameter_default("gas_threshold", 2.0, 0.01, 100.0), 0.1, key="param_gas_threshold")
    fi_threshold = st.number_input("Fracability index cut-off", 0.01, 1.0, parameter_default("fi_threshold", 0.5, 0.01, 1.0), 0.01, key="param_fi_threshold")
    min_thickness = st.number_input("Minimum thickness (m)", 0.0, 500.0, parameter_default("min_thickness", 5.0, 0.0, 500.0), 0.5, key="param_min_thickness")
    gap_threshold = st.number_input("Gap threshold (m)", 0.0, 100.0, parameter_default("gap_threshold", 4.0, 0.0, 100.0), 0.5, key="param_gap_threshold")
with st.sidebar.expander("Overall score weights", expanded=False):
    st.caption("Must total 100%.")
    qw = st.number_input("Quality (%)", 0, 100, parameter_default("qw", 80, 0, 100, True), key="param_qw")
    tw = st.number_input("Thickness (%)", 0, 100, parameter_default("tw", 15, 0, 100, True), key="param_tw")
    dw = st.number_input("Depth (%)", 0, 100, parameter_default("dw", 5, 0, 100, True), key="param_dw")
    total_overall = qw + tw + dw
    st.caption(f"Total: {total_overall}% {'✓' if total_overall == 100 else '· adjust to 100%'}")
with st.sidebar.expander("Quality Scoring Parameters", expanded=False):
    st.caption("Quality component weights. Must total 100%.")
    tocw = st.number_input("TOC (%)", 0, 100, parameter_default("tocw", 20, 0, 100, True), key="param_tocw")
    vrow = st.number_input("Vro (%)", 0, 100, parameter_default("vrow", 20, 0, 100, True), key="param_vrow")
    gasw = st.number_input("Gas (%)", 0, 100, parameter_default("gasw", 20, 0, 100, True), key="param_gasw")
    fiw = st.number_input("FI (%)", 0, 100, parameter_default("fiw", 20, 0, 100, True), key="param_fiw")
    shw = st.number_input("Shmin (%)", 0, 100, parameter_default("shw", 20, 0, 100, True), key="param_shw")
    total_quality = tocw + vrow + gasw + fiw + shw
    st.caption(f"Total: {total_quality}% {'✓' if total_quality == 100 else '· adjust to 100%'}")
    score_cap_multiplier = st.number_input(
        "Score cap multiplier", 0.1, 5.0,
        parameter_default("score_cap_multiplier", 2.0, 0.1, 5.0),
        0.1, format="%.1f", key="param_score_cap_multiplier",
        help="TOC, Vro, GC and FI component scores reach 1.0 at this multiple of their respective cut-offs."
    )
    shmin_contrast_cap = st.number_input(
        "Shmin contrast for full score (psi/ft)", 0.001, 0.200,
        parameter_default("shmin_contrast_cap", 0.050, 0.001, 0.200),
        0.005, format="%.3f", key="param_shmin_contrast_cap"
    )

current_parameters = {
    "toc_threshold": toc_threshold,
    "vro_threshold": vro_threshold,
    "gas_threshold": gas_threshold,
    "fi_threshold": fi_threshold,
    "min_thickness": min_thickness,
    "gap_threshold": gap_threshold,
    "qw": qw, "tw": tw, "dw": dw,
    "tocw": tocw, "vrow": vrow, "gasw": gasw, "fiw": fiw, "shw": shw,
    "shmin_contrast_cap": shmin_contrast_cap,
    "score_cap_multiplier": score_cap_multiplier,
}
if st.sidebar.button("Save parameter set", use_container_width=True):
    if local_storage is None:
        st.sidebar.error("Browser storage could not be initialized. Refresh the page and try again.")
    else:
        local_storage.setItem("sweet_interval_ranking_parameters_v2", current_parameters, key="save_sweet_interval_parameters_v2")
        st.sidebar.success("Saved in this browser. These settings will be restored next time.")

run = st.sidebar.button("Run ranking", type="primary", use_container_width=True)

if "result" not in st.session_state:
    st.session_state.result = None
    st.session_state.settings = {}
if run:
    if (total_overall, total_quality) != (100, 100):
        st.error("Each weight group must add up to 100% before ranking.")
    else:
        try:
            analysis_parameters = dict(
                depth_col="MD", min_depth=1965.0,
                gap_threshold=gap_threshold, smooth_window=5,
                toc_threshold=toc_threshold, vro_threshold=vro_threshold,
                gas_threshold=gas_threshold, fi_threshold=fi_threshold,
                quality_weight=qw/100, thickness_weight=tw/100, depth_weight=dw/100,
                toc_weight=tocw/100, vro_weight=vrow/100, gas_weight=gasw/100,
                fi_weight=fiw/100, shmin_weight=shw/100,
                shmin_col="Sh_min_cal_grad", shmin_adjacent_thickness=5.0,
                shmin_contrast_cap=shmin_contrast_cap, log_weight=0.3,
                lab_weight=0.7, score_cap_multiplier=score_cap_multiplier
            )
            # Official ranking applies the selected minimum thickness.
            res = identify_sweet_intervals(
                df, min_thickness=min_thickness, **analysis_parameters
            )
            # A second pass retains otherwise-qualified intervals rejected only
            # by thickness, so potentially important near-miss candidates remain visible.
            all_parameter_qualified = identify_sweet_intervals(
                df, min_thickness=0.0, **analysis_parameters
            )
            st.session_state.subthreshold_candidates = all_parameter_qualified
            st.session_state.result = res
            st.session_state.settings = {
                "Overall": f"Quality {qw}%, Thickness {tw}%, Depth {dw}%",
                "Quality": f"TOC {tocw}%, Vro {vrow}%, GC {gasw}%, FI {fiw}%, Shmin {shw}%",
                "Data contribution": "Logs 30%, Lab 70%",
                "Shmin contrast for full score (psi/ft)": shmin_contrast_cap,
                "quality_weight_value": qw/100,
                "thickness_weight_value": tw/100,
                "depth_weight_value": dw/100,
                "toc_weight_value": tocw/100,
                "vro_weight_value": vrow/100,
                "gas_weight_value": gasw/100,
                "fi_weight_value": fiw/100,
                "shmin_weight_value": shw/100,
                "toc_threshold_value": toc_threshold,
                "vro_threshold_value": vro_threshold,
                "gas_threshold_value": gas_threshold,
                "fi_threshold_value": fi_threshold,
                "log_weight_value": 0.3,
                "lab_weight_value": 0.7,
                "score_cap_multiplier_value": score_cap_multiplier,
                "min_thickness_value": min_thickness,
                "gap_threshold_value": gap_threshold
            }
        except Exception as e:
            st.error(f"Ranking failed: {e}")

res = st.session_state.result

st.subheader("How the overall score is calculated")
fig_flow, ax_flow = plt.subplots(figsize=(11, 4.2))
ax_flow.set_xlim(0, 11)
ax_flow.set_ylim(0, 4.2)
ax_flow.axis("off")

from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

def add_flow_box(x, y, w, h, title, detail, facecolor):
    patch = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.08,rounding_size=0.12",
                           linewidth=1.2, edgecolor="#64748b", facecolor=facecolor)
    ax_flow.add_patch(patch)
    ax_flow.text(x + w/2, y + h*0.66, title, ha="center", va="center", fontsize=10, fontweight="bold")
    ax_flow.text(x + w/2, y + h*0.30, detail, ha="center", va="center", fontsize=8, wrap=True)

add_flow_box(0.2, 2.75, 3.0, 1.05, "Quality score", f"TOC {tocw}% · Vro {vrow}% · GC {gasw}%\nFI {fiw}% · Shmin {shw}%", "#e8f1fb")
add_flow_box(0.2, 1.45, 3.0, 0.85, "Thickness score", "Based on interval thickness", "#fff1dc")
add_flow_box(0.2, 0.25, 3.0, 0.85, "Depth score", "Based on interval depth", "#e8f5ed")
add_flow_box(7.5, 1.55, 3.1, 1.45, "Overall score", "Weighted sum of the three contributions", "#f0eafa")
for y, weight in [(3.275, qw), (1.875, tw), (0.675, dw)]:
    ax_flow.add_patch(FancyArrowPatch((3.25, y), (7.35, 2.275), arrowstyle="-|>", mutation_scale=14,
                                      linewidth=1.4, color="#64748b"))
    ax_flow.text(5.15, y + (0.15 if y > 2 else -0.2), f"× {weight}%", ha="center", va="center", fontsize=9)
fig_flow.tight_layout()
st.pyplot(fig_flow, use_container_width=True)
plt.close(fig_flow)
st.caption("Overall Score = (Quality Score × Quality weight) + (Thickness Score × Thickness weight) + (Depth Score × Depth weight). The weights are set in the sidebar and must total 100%.")

if res is None:
    st.info("Choose the analysis settings in the sidebar and click **Run ranking**.")
    st.stop()
if res.empty:
    st.warning("No qualifying intervals were identified with the current settings.")
    st.stop()

# Recalculate the two secondary scores in the app layer as well. This prevents
# an older helper-module result or a previously stored session result from
# displaying the former 0-1 min-max scores.
res = res.copy()
min_thickness_value = res["Thickness_m"].min()
max_thickness_value = res["Thickness_m"].max()
if np.isclose(max_thickness_value, min_thickness_value):
    res["Thickness_Score"] = 0.6
else:
    res["Thickness_Score"] = 0.4 + 0.4 * (
        (res["Thickness_m"] - min_thickness_value) /
        (max_thickness_value - min_thickness_value)
    )

interval_midpoint = (res["Top_MD"] + res["Base_MD"]) / 2
shallowest = interval_midpoint.min()
deepest = interval_midpoint.max()
if np.isclose(deepest, shallowest):
    res["Depth_Score"] = 0.6
else:
    res["Depth_Score"] = 0.4 + 0.4 * (
        (interval_midpoint - shallowest) / (deepest - shallowest)
    )

# Use the weights that produced the displayed results, even if sidebar controls
# have since been changed without rerunning the ranking.
used_qw = st.session_state.settings.get("quality_weight_value", 0.8)
used_tw = st.session_state.settings.get("thickness_weight_value", 0.15)
used_dw = st.session_state.settings.get("depth_weight_value", 0.05)

# Rebuild weighted contributions and the overall score from the corrected
# component scores, then refresh ranks to keep every display consistent.
res["Quality_Weighted_Score"] = res["Quality_Score"] * used_qw
res["Thickness_Weighted_Score"] = res["Thickness_Score"] * used_tw
res["Depth_Weighted_Score"] = res["Depth_Score"] * used_dw
res["Overall_Score"] = (
    res["Quality_Weighted_Score"] +
    res["Thickness_Weighted_Score"] +
    res["Depth_Weighted_Score"]
)
res = res.sort_values("Overall_Score", ascending=False).reset_index(drop=True)
res["Rank"] = np.arange(1, len(res) + 1)
st.session_state.result = res

# Identification and ranking always run on the full candidate set. This control
# only limits which ranked intervals are displayed in the tables and plots.
st.sidebar.divider()
st.sidebar.subheader("Display ranked intervals")
display_mode = st.sidebar.selectbox(
    "Intervals to display",
    ["All identified intervals", "Top N intervals"],
    index=0,
    key="display_interval_mode"
)
if display_mode == "Top N intervals":
    if "display_interval_count" in st.session_state:
        st.session_state.display_interval_count = min(
            max(1, int(st.session_state.display_interval_count)), len(res)
        )
    display_count = st.sidebar.number_input(
        "Number of top intervals", min_value=1, max_value=max(1, len(res)),
        value=min(5, len(res)), step=1, key="display_interval_count"
    )
    display_res = res.head(int(display_count)).copy()
    st.caption(f"Showing the top {len(display_res)} of {len(res)} identified and ranked intervals. All identified intervals remain available in the Excel export.")
else:
    display_res = res.copy()
    st.caption(f"Showing all {len(res)} identified and ranked intervals.")

st.subheader("Sweet Interval Assessment")
rank_columns = [
    "Rank", "Interval", "Top_MD", "Base_MD", "Thickness_m",
    "TOC_log", "TOC_lab", "TOC_Score",
    "Vro_log", "Vro_lab", "Vro_Score",
    "Gas_log", "Gas_lab", "Gas_Score",
    "FI", "FI_Score",
    "Shmin_grad_sweet", "Shmin_grad_contrast", "Shmin_Score",
    "Quality_Score", "Thickness_Score", "Depth_Score",
    "Quality_Weighted_Score", "Thickness_Weighted_Score", "Depth_Weighted_Score",
    "Overall_Score"
]
# Multi-level column headings group related measurements and their scores.
column_groups = {
    "Rank": ("Identification", "Rank"),
    "Interval": ("Identification", "Interval"),
    "Top_MD": ("Identification", "Top MD (m)"),
    "Base_MD": ("Identification", "Base MD (m)"),
    "Thickness_m": ("Identification", "Thickness (m)"),
    "TOC_log": ("TOC", "Log (wt. %)"),
    "TOC_lab": ("TOC", "Laboratory (wt. %)"),
    "TOC_Score": ("TOC", "Score"),
    "Vro_log": ("Vro", "Log (%)"),
    "Vro_lab": ("Vro", "Laboratory (%)"),
    "Vro_Score": ("Vro", "Score"),
    "Gas_log": ("Gas Content", "Log (m³/t)"),
    "Gas_lab": ("Gas Content", "Laboratory (m³/t)"),
    "Gas_Score": ("Gas Content", "Score"),
    "FI": ("Fracability", "FI"),
    "FI_Score": ("Fracability", "Score"),
    "Shmin_grad_sweet": ("Shmin", "Gradient (psi/ft)"),
    "Shmin_grad_contrast": ("Shmin", "Contrast (psi/ft)"),
    "Shmin_Score": ("Shmin", "Score"),
    "Quality_Score": ("Ranking Scores", "Quality Score"),
    "Thickness_Score": ("Ranking Scores", "Thickness Score"),
    "Depth_Score": ("Ranking Scores", "Depth Score"),
    "Quality_Weighted_Score": ("Weighted Contributions", f"Quality × {used_qw:g}"),
    "Thickness_Weighted_Score": ("Weighted Contributions", f"Thickness × {used_tw:g}"),
    "Depth_Weighted_Score": ("Weighted Contributions", f"Depth × {used_dw:g}"),
    "Overall_Score": ("Overall Ranking", "Overall Score")
}
ranked = display_res.reindex(columns=rank_columns).copy()
ranked.columns = pd.MultiIndex.from_tuples([column_groups[c] for c in rank_columns])
ranked = ranked.style.format(precision=3, na_rep="-").set_table_styles([
    {"selector": "th.col26", "props": [("min-width", "150px"), ("width", "150px")]},
])
st.dataframe(ranked, width="stretch", hide_index=True)

# Show intervals that passed all four sample-level parameter cutoffs and gap
# merging, but were excluded solely because their merged thickness is below
# the selected minimum. These remain separate from the official ranking.
all_candidates = st.session_state.get("subthreshold_candidates")
near_misses = pd.DataFrame()
candidate_columns = [
    "Candidate", "Top_MD", "Base_MD", "Thickness_m", "Thickness_Shortfall_m",
    "Quality_Score", "Thickness_Score", "Depth_Score",
    "Quality_Weighted_Score", "Thickness_Weighted_Score", "Depth_Weighted_Score",
    "Provisional_Overall_Score", "Exclusion reason"
]
used_min_thickness = st.session_state.settings.get("min_thickness_value", min_thickness)
if isinstance(all_candidates, pd.DataFrame) and not all_candidates.empty:
    near_misses = all_candidates.loc[
        all_candidates["Thickness_m"] < used_min_thickness
    ].copy()
    if not near_misses.empty:
        near_misses["Thickness_Score"] = (
            0.4 + 0.4 *
            (near_misses["Thickness_m"] - min_thickness_value) /
            (max_thickness_value - min_thickness_value)
        ) if not np.isclose(max_thickness_value, min_thickness_value) else 0.6
        candidate_midpoints = (near_misses["Top_MD"] + near_misses["Base_MD"]) / 2
        near_misses["Depth_Score"] = (
            0.4 + 0.4 * (candidate_midpoints - shallowest) / (deepest - shallowest)
        ) if not np.isclose(deepest, shallowest) else 0.6
        near_misses["Quality_Weighted_Score"] = near_misses["Quality_Score"] * used_qw
        near_misses["Thickness_Weighted_Score"] = near_misses["Thickness_Score"] * used_tw
        near_misses["Depth_Weighted_Score"] = near_misses["Depth_Score"] * used_dw
        near_misses["Provisional_Overall_Score"] = (
            near_misses["Quality_Weighted_Score"] +
            near_misses["Thickness_Weighted_Score"] +
            near_misses["Depth_Weighted_Score"]
        )
        near_misses["Thickness_Shortfall_m"] = used_min_thickness - near_misses["Thickness_m"]
        near_misses = near_misses.sort_values(
            "Provisional_Overall_Score", ascending=False
        ).reset_index(drop=True)
        near_misses.insert(0, "Candidate", [f"C-{i:02d}" for i in range(1, len(near_misses) + 1)])
        near_misses["Exclusion reason"] = (
            "Below minimum thickness by " +
            near_misses["Thickness_Shortfall_m"].map(lambda x: f"{x:.3f} m")
        )
        st.markdown("**Additional candidates below minimum thickness**")
        st.caption(
            f"These intervals pass the TOC, Vro, Gas and FI sample-level cutoffs and the gap-merging rule, "
            f"but are shorter than the {used_min_thickness:g} m minimum. They are shown for review and are not part of the official ranking."
        )
        st.dataframe(
            near_misses[candidate_columns].rename(columns={
                "Top_MD": "Top MD (m)", "Base_MD": "Base MD (m)",
                "Thickness_m": "Thickness (m)", "Thickness_Shortfall_m": "Shortfall (m)",
                "Quality_Score": "Quality Score", "Thickness_Score": "Thickness Score",
                "Depth_Score": "Depth Score", "Quality_Weighted_Score": "Quality contribution",
                "Thickness_Weighted_Score": "Thickness contribution", "Depth_Weighted_Score": "Depth contribution",
                "Provisional_Overall_Score": "Provisional Overall Score"
            }).style.format(precision=3, na_rep="-"),
            width="stretch", hide_index=True
        )

# Export with a true two-row grouped header. Group names occupy a merged row above subheaders.
ranked_export = res.reindex(columns=rank_columns).copy()
buffer = io.BytesIO()
with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
    ranked_export.to_excel(writer, index=False, header=False, startrow=2, sheet_name="Sweet Interval Ranking")
    ws = writer.sheets["Sweet Interval Ranking"]
    groups = [column_groups[c][0] for c in rank_columns]
    subheaders = [column_groups[c][1] for c in rank_columns]
    for col_idx, group in enumerate(groups, start=1):
        ws.cell(row=1, column=col_idx, value=group)
        ws.cell(row=2, column=col_idx, value=subheaders[col_idx - 1])
    # Merge adjacent columns belonging to the same group, including single-column groups as plain headers.
    start = 1
    while start <= len(groups):
        end = start
        while end < len(groups) and groups[end] == groups[start - 1]:
            end += 1
        if end > start:
            ws.merge_cells(start_row=1, start_column=start, end_row=1, end_column=end)
        start = end + 1
    from openpyxl.styles import Alignment, Font, PatternFill, Border, Side
    thin = Side(style="thin", color="808080")
    thick = Side(style="medium", color="404040")
    # Apply normal cell borders throughout, with thick separators between column groups.
    group_ends = {i for i in range(1, len(groups) + 1)
                  if i == len(groups) or groups[i - 1] != groups[i]}
    for row in ws.iter_rows(min_row=1, max_row=ws.max_row, max_col=len(rank_columns)):
        for cell in row:
            left_side = thick if cell.column == 1 else thin
            right_side = thick if cell.column in group_ends else thin
            top_side = thick if cell.row == 1 else thin
            bottom_side = thick if cell.row == 2 or cell.row == ws.max_row else thin
            cell.border = Border(left=left_side, right=right_side, top=top_side, bottom=bottom_side)
            if cell.row <= 2:
                cell.font = Font(bold=True)
                cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
                cell.fill = PatternFill("solid", fgColor="D9EAF7")
            else:
                cell.alignment = Alignment(vertical="center")
    # Practical widths and print layout for a readable workbook.
    for col_idx, subheader in enumerate(subheaders, start=1):
        letter = ws.cell(row=2, column=col_idx).column_letter
        ws.column_dimensions[letter].width = min(max(len(str(subheader)) + 3, 12), 22)
    ws.row_dimensions[1].height = 24
    ws.row_dimensions[2].height = 30
    ws.sheet_view.showGridLines = False
    ws.page_margins.left = 0.25
    ws.page_margins.right = 0.25
    ws.page_margins.top = 0.5
    ws.page_margins.bottom = 0.5
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.freeze_panes = "A3"
    ws.auto_filter.ref = f"A2:{ws.cell(row=2, column=len(rank_columns)).column_letter}{ws.max_row}"
    pd.DataFrame([{"Setting": k, "Value": v} for k, v in st.session_state.settings.items()]).to_excel(
        writer, index=False, sheet_name="Scoring Weights")
    if not near_misses.empty:
        candidate_export = near_misses[candidate_columns].rename(columns={
            "Top_MD": "Top MD (m)", "Base_MD": "Base MD (m)",
            "Thickness_m": "Thickness (m)", "Thickness_Shortfall_m": "Shortfall (m)",
            "Quality_Score": "Quality Score", "Thickness_Score": "Thickness Score",
            "Depth_Score": "Depth Score", "Quality_Weighted_Score": "Quality contribution",
            "Thickness_Weighted_Score": "Thickness contribution", "Depth_Weighted_Score": "Depth contribution",
            "Provisional_Overall_Score": "Provisional Overall Score"
        })
        candidate_export.to_excel(writer, index=False, sheet_name="Below-thickness Candidates")
buffer.seek(0)
st.download_button("Download results as Excel", buffer, file_name="Sweet_Interval_Ranking.xlsx",
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary")

st.subheader("Overall Score")
score_plot = display_res[["Interval", "Quality_Score", "Thickness_Score", "Depth_Score"]].copy()
score_plot["Quality contribution"] = display_res["Quality_Weighted_Score"]
score_plot["Thickness contribution"] = display_res["Thickness_Weighted_Score"]
score_plot["Depth contribution"] = display_res["Depth_Weighted_Score"]
fig_score = go.Figure()
score_traces = [
    ("Quality contribution", "Quality", used_qw, "#2878B5", "Quality_Score"),
    ("Thickness contribution", "Thickness", used_tw, "#E39A35", "Thickness_Score"),
    ("Depth contribution", "Depth", used_dw, "#4C9A70", "Depth_Score"),
]
for trace_order, (contribution_col, label, weight, color, raw_col) in enumerate(score_traces):
    contribution = pd.to_numeric(score_plot[contribution_col], errors="coerce").fillna(0)
    raw_score = pd.to_numeric(score_plot[raw_col], errors="coerce")
    custom = np.column_stack([raw_score.to_numpy(), contribution.to_numpy(), np.full(len(score_plot), weight)])
    fig_score.add_trace(go.Bar(
        x=contribution, y=score_plot["Interval"], name=f"{label} × {weight:g}",
        orientation="h", marker_color=color, customdata=custom, legendrank=trace_order,
        hovertemplate=("<b>%{y}</b><br>" + label + " score: %{customdata[0]:.4f}<br>" +
                       "Weighted contribution: %{customdata[1]:.4f}<br>Weight: %{customdata[2]:.1%}<extra></extra>")
    ))
fig_score.update_layout(
    barmode="stack", height=max(320, 48 * len(score_plot) + 100),
    xaxis_title=dict(text="Weighted contribution to overall score", font=dict(size=16, family="Arial Black")),
    yaxis_title=dict(text="Interval", font=dict(size=16, family="Arial Black")),
    legend=dict(orientation="h", traceorder="normal", yanchor="bottom", y=1.02, x=0, font=dict(size=14, family="Arial Black")),
    font=dict(size=14, family="Arial"),
    margin=dict(l=55, r=25, t=85, b=55), hoverlabel=dict(namelength=-1)
)
fig_score.update_xaxes(range=[0, 1], gridcolor="rgba(128,128,128,0.25)", tickfont=dict(size=14, family="Arial Black"))
fig_score.update_yaxes(autorange="reversed", tickfont=dict(size=14, family="Arial Black"))
st.plotly_chart(fig_score, use_container_width=True, config={"displayModeBar": False})

# Show how the Quality Score itself is composed from its five components.
st.subheader("Quality Score")
used_quality_weights = {
    "TOC": st.session_state.settings.get("toc_weight_value", tocw / 100),
    "Vro": st.session_state.settings.get("vro_weight_value", vrow / 100),
    "GC": st.session_state.settings.get("gas_weight_value", gasw / 100),
    "FI": st.session_state.settings.get("fi_weight_value", fiw / 100),
    "Shmin": st.session_state.settings.get("shmin_weight_value", shw / 100),
}
quality_components = [
    ("TOC_Score", "TOC", used_quality_weights["TOC"], "#2878B5"),
    ("Vro_Score", "Vro", used_quality_weights["Vro"], "#E39A35"),
    ("Gas_Score", "GC", used_quality_weights["GC"], "#4C9A70"),
    ("FI_Score", "FI", used_quality_weights["FI"], "#9467BD"),
    ("Shmin_Score", "Shmin", used_quality_weights["Shmin"], "#D65F5F"),
]
quality_plot = display_res[["Interval", "Quality_Score"]].copy()
component_scores = {}
component_contributions = {}
for score_col, label, weight, _ in quality_components:
    values = pd.to_numeric(display_res[score_col], errors="coerce") if score_col in display_res else pd.Series(np.nan, index=display_res.index)
    component_scores[label] = values
    component_contributions[label] = values * weight
component_frame = pd.DataFrame(component_contributions, index=display_res.index)
valid_weights = pd.DataFrame(
    {label: component_scores[label].notna().astype(float) * weight
     for _, label, weight, _ in quality_components}, index=display_res.index
)
weight_totals = valid_weights.sum(axis=1).replace(0, np.nan)
for _, label, _, _ in quality_components:
    component_frame[label] = component_frame[label] / weight_totals
fig_quality = go.Figure()
for trace_order, (_, label, weight, color) in enumerate(quality_components):
    contribution = component_frame[label].fillna(0)
    raw_score = component_scores[label]
    custom = np.column_stack([raw_score.to_numpy(), contribution.to_numpy(), np.full(len(quality_plot), weight)])
    fig_quality.add_trace(go.Bar(
        x=contribution, y=quality_plot["Interval"], name=f"{label} × {weight:g}",
        orientation="h", marker_color=color, customdata=custom, legendrank=trace_order,
        hovertemplate=("<b>%{y}</b><br>" + label + " score: %{customdata[0]:.4f}<br>" +
                       "Contribution to Quality Score: %{customdata[1]:.4f}<br>Configured weight: %{customdata[2]:.1%}<extra></extra>")
    ))
fig_quality.update_layout(
    barmode="stack", height=max(320, 48 * len(quality_plot) + 100),
    xaxis_title=dict(text="Weighted contribution to quality score", font=dict(size=16, family="Arial Black")),
    yaxis_title=dict(text="Interval", font=dict(size=16, family="Arial Black")),
    legend=dict(orientation="h", traceorder="normal", yanchor="bottom", y=1.02, x=0, font=dict(size=14, family="Arial Black")),
    font=dict(size=14, family="Arial"),
    margin=dict(l=55, r=25, t=85, b=55), hoverlabel=dict(namelength=-1)
)
fig_quality.update_xaxes(range=[0, 1], gridcolor="rgba(128,128,128,0.25)", tickfont=dict(size=14, family="Arial Black"))
fig_quality.update_yaxes(autorange="reversed", tickfont=dict(size=14, family="Arial Black"))
st.plotly_chart(fig_quality, use_container_width=True, config={"displayModeBar": False})

st.subheader("Well-log view")
logs = [
    "GR",
    ["Vro", "Vro_lab"],
    ["RESd", "DTC"],
    ["TOC", "TOC_lab"],
    ["GmC_Total_mod_Archie_cal", "GmC_lab"],
    "FI",
    "Sh_min_cal_grad"
]

x_limits = {
    "GR": (100, 400),
    "Vro": (0, 2),
    "Vro_lab": (0, 2),
    "PHIt": (-0.1, 0.3),
    "Sw_mod_Archie": (0, 1),
    "YMOD_cal": (0, 30),
    "PR_cal": (0.15, 0.35),
    "RESd": (1, 1000),
    "DTC": (120, 40),
    "TOC": (0, 10),
    "TOC_lab": (0, 10),
    "BI_Rickman": (0, 1),
    "FI": (0, 1),
    "Sh_min_cal_grad": (0.3, 1.2),
    "GmC_Total_mod_Archie_cal": (0, 5),
    "GmC_lab": (0, 5)
}

color_map = {
    "GR": "green",
    "Vro": "darkorange",
    "Vro_lab": "red",
    "PHIt": "brown",
    "Sw_mod_Archie": "dodgerblue",
    "YMOD_cal": "purple",
    "PR_cal": "darkorange",
    "RESd": "black",
    "DTC": "blue",
    "TOC": "teal",
    "TOC_lab": "red",
    "BI_Rickman": "0.3",
    "FI": "magenta",
    "Sh_min_cal_grad": "blue",
    "GmC_Total_mod_Archie_cal": "darkorange",
    "GmC_lab": "purple"
}

x_divisions = {
    "GR": 3,
    "YMOD_cal": 3,
    "GmC_Total_mod_Archie_cal": 5,
    "GmC_lab": 5,
    "Sh_min_cal_grad": 3,
}

x_scales = {"RESd": "log"}

x_labels = {
    "GR": "GR (API)",
    "Vro": "Vro (%)",
    "Vro_lab": "Vro Lab (%)",
    "RESd": "RESd (ohm m)",
    "DTC": "DTC (us/ft)",
    "TOC": "TOC (wt. %)",
    "TOC_lab": "TOC_lab (wt. %)",
    "Sw_mod_Archie": "Sw",
    "GmC_Total_mod_Archie_cal": "GC_Total (m3/t)",
    "GmC_lab": "GC_lab (m3/t)",
    "BI_Rickman": "BI",
    "FI": "FI",
    "Sh_min_cal_grad": "Sh_min_grad (psi/ft)"
}

fills = [
    dict(
        track=2,
        curve1="DTC",
        curve2="RESd",
        condition="left",
        color="yellow",
        alpha=0.8
    )
]

try:
    fig = plot_logs(
        df,
        logs,
        ymax=2421,
        color_map=color_map,
        x_limits=x_limits,
        x_labels=x_labels,
        x_scales=x_scales,
        x_divisions=x_divisions,
        fills=fills,
        scatter_logs=["Vro_lab", "TOC_lab", "GmC_lab"],
        sweet_intervals=display_res
    )
    st.pyplot(fig, use_container_width=True)
    plt.close(fig)
except Exception as e:
    st.warning(f"Plot generation issue: {e}")

st.subheader("Custom interval analysis")
st.caption("Enter a top and base measured depth to inspect any interval in the well.")
min_select_depth = 1965.0
max_select_depth = float(df["MD"].max())
default_top = float(res.iloc[0]["Top_MD"])
default_base = float(res.iloc[0]["Base_MD"])
with st.form("custom_interval_form"):
    col_top, col_base = st.columns(2)
    with col_top:
        selected_top = st.number_input(
            "Top MD (m)", min_value=min_select_depth, max_value=max_select_depth,
            value=max(min_select_depth, min(max_select_depth, default_top)), step=0.5,
            key="custom_interval_top"
        )
    with col_base:
        selected_base = st.number_input(
            "Base MD (m)", min_value=min_select_depth, max_value=max_select_depth,
            value=max(min_select_depth, min(max_select_depth, default_base)), step=0.5,
            key="custom_interval_base"
        )
    show_custom_interval = st.form_submit_button("Show selected interval", type="primary")

if show_custom_interval:
    if selected_top >= selected_base:
        st.error("Base MD must be greater than Top MD.")
    else:
        st.session_state.custom_interval = (float(selected_top), float(selected_base))

if "custom_interval" in st.session_state:
    custom_top, custom_base = st.session_state.custom_interval
    interval_data = df.loc[
        pd.to_numeric(df["MD"], errors="coerce").between(custom_top, custom_base)
    ].copy().sort_values("MD").reset_index(drop=True)
    st.markdown(f"**Selected interval:** {custom_top:.1f} to {custom_base:.1f} m. **Thickness:** {custom_base - custom_top:.1f} m")
    if interval_data.empty:
        st.warning("No data samples fall within the selected depth range.")
    else:
        # Summarise the selected depth range as one interval-level record.
        shmin_mean = pd.to_numeric(interval_data["Sh_min_cal_grad"], errors="coerce").mean()
        over_data = df.loc[
            (pd.to_numeric(df["MD"], errors="coerce") >= custom_top - 5.0) &
            (pd.to_numeric(df["MD"], errors="coerce") < custom_top)
        ]
        under_data = df.loc[
            (pd.to_numeric(df["MD"], errors="coerce") > custom_base) &
            (pd.to_numeric(df["MD"], errors="coerce") <= custom_base + 5.0)
        ]
        over_mean = pd.to_numeric(over_data["Sh_min_cal_grad"], errors="coerce").mean()
        under_mean = pd.to_numeric(under_data["Sh_min_cal_grad"], errors="coerce").mean()
        contrast = ((over_mean - shmin_mean) + (under_mean - shmin_mean)) / 2 if pd.notna(over_mean) and pd.notna(under_mean) and pd.notna(shmin_mean) else np.nan

        # Score the selected interval using the exact parameters that produced
        # the current identification and ranking, rather than live sidebar edits.
        settings = st.session_state.settings
        log_w = settings.get("log_weight_value", 0.3)
        lab_w = settings.get("lab_weight_value", 0.7)
        score_cap = settings.get("score_cap_multiplier_value", 2.0)
        thresholds = {
            "TOC": settings.get("toc_threshold_value", toc_threshold),
            "Vro": settings.get("vro_threshold_value", vro_threshold),
            "Gas": settings.get("gas_threshold_value", gas_threshold),
            "FI": settings.get("fi_threshold_value", fi_threshold),
        }
        quality_weights = {
            "TOC": settings.get("toc_weight_value", 0.2),
            "Vro": settings.get("vro_weight_value", 0.2),
            "Gas": settings.get("gas_weight_value", 0.2),
            "FI": settings.get("fi_weight_value", 0.2),
            "Shmin": settings.get("shmin_weight_value", 0.2),
        }
        custom_values = {
            "TOC": (pd.to_numeric(interval_data["TOC"], errors="coerce").mean(), pd.to_numeric(interval_data["TOC_lab"], errors="coerce").mean()),
            "Vro": (pd.to_numeric(interval_data["Vro"], errors="coerce").mean(), pd.to_numeric(interval_data["Vro_lab"], errors="coerce").mean()),
            "Gas": (pd.to_numeric(interval_data["GmC_Total_mod_Archie_cal"], errors="coerce").mean(), pd.to_numeric(interval_data["GmC_lab"], errors="coerce").mean()),
            "FI": (pd.to_numeric(interval_data["FI"], errors="coerce").mean(), np.nan),
        }
        component_scores = {}
        for parameter, (log_value, lab_value) in custom_values.items():
            available = [(v, w) for v, w in ((log_value, log_w), (lab_value, lab_w)) if pd.notna(v) and w > 0]
            combined = sum(v * w for v, w in available) / sum(w for _, w in available) if available else np.nan
            component_scores[parameter] = np.clip(combined / (score_cap * thresholds[parameter]), 0, 1) if pd.notna(combined) else np.nan
        shmin_cap = settings.get("Shmin contrast for full score (psi/ft)", shmin_contrast_cap)
        component_scores["Shmin"] = np.clip(contrast / shmin_cap, 0, 1) if pd.notna(contrast) else np.nan
        available_quality = {k: v for k, v in component_scores.items() if pd.notna(v) and quality_weights[k] > 0}
        available_weight_sum = sum(quality_weights[k] for k in available_quality)
        custom_quality_score = (sum(component_scores[k] * quality_weights[k] for k in available_quality) / available_weight_sum) if available_weight_sum else np.nan

        custom_thickness = custom_base - custom_top
        identified_min_thickness = float(res["Thickness_m"].min())
        identified_max_thickness = float(res["Thickness_m"].max())
        custom_thickness_score = 0.6 if np.isclose(identified_min_thickness, identified_max_thickness) else 0.4 + 0.4 * (custom_thickness - identified_min_thickness) / (identified_max_thickness - identified_min_thickness)
        custom_midpoint = (custom_top + custom_base) / 2
        identified_midpoints = (res["Top_MD"] + res["Base_MD"]) / 2
        shallowest_midpoint, deepest_midpoint = float(identified_midpoints.min()), float(identified_midpoints.max())
        custom_depth_score = 0.6 if np.isclose(shallowest_midpoint, deepest_midpoint) else 0.4 + 0.4 * (custom_midpoint - shallowest_midpoint) / (deepest_midpoint - shallowest_midpoint)
        custom_qw = settings.get("quality_weight_value", 0.8)
        custom_tw = settings.get("thickness_weight_value", 0.15)
        custom_dw = settings.get("depth_weight_value", 0.05)
        custom_quality_weighted = custom_quality_score * custom_qw if pd.notna(custom_quality_score) else np.nan
        custom_thickness_weighted = custom_thickness_score * custom_tw
        custom_depth_weighted = custom_depth_score * custom_dw
        custom_overall_score = custom_quality_weighted + custom_thickness_weighted + custom_depth_weighted if pd.notna(custom_quality_weighted) else np.nan

        custom_row = {
            "Rank": "Not ranked", "Interval": "Custom interval",
            "Top_MD": custom_top, "Base_MD": custom_base,
            "Thickness_m": custom_thickness,
            "TOC_log": custom_values["TOC"][0], "TOC_lab": custom_values["TOC"][1],
            "TOC_Score": component_scores["TOC"],
            "Vro_log": custom_values["Vro"][0], "Vro_lab": custom_values["Vro"][1],
            "Vro_Score": component_scores["Vro"],
            "Gas_log": custom_values["Gas"][0], "Gas_lab": custom_values["Gas"][1],
            "Gas_Score": component_scores["Gas"],
            "FI": custom_values["FI"][0], "FI_Score": component_scores["FI"],
            "Shmin_grad_sweet": shmin_mean,
            "Shmin_grad_contrast": contrast,
            "Shmin_Score": component_scores["Shmin"],
            "Quality_Score": custom_quality_score, "Thickness_Score": custom_thickness_score,
            "Depth_Score": custom_depth_score, "Quality_Weighted_Score": custom_quality_weighted,
            "Thickness_Weighted_Score": custom_thickness_weighted, "Depth_Weighted_Score": custom_depth_weighted,
            "Overall_Score": custom_overall_score
        }
        custom_summary = pd.DataFrame([custom_row]).reindex(columns=rank_columns)
        custom_summary.columns = pd.MultiIndex.from_tuples([column_groups[c] for c in rank_columns])
        st.markdown("**Custom interval summary**")
        st.dataframe(custom_summary.style.format(precision=3, na_rep="-"), width="stretch", hide_index=True)

        st.markdown("**Well-log view with selected interval highlighted**")
        try:
            custom_highlight = pd.DataFrame([{
                "Interval": "Custom interval", "Top_MD": custom_top, "Base_MD": custom_base
            }])
            custom_fig = plot_logs(
                df, logs, ymax=2421,
                color_map=color_map, x_limits=x_limits, x_labels=x_labels,
                x_scales=x_scales, x_divisions=x_divisions, fills=fills,
                scatter_logs=["Vro_lab", "TOC_lab", "GmC_lab"],
                sweet_intervals=custom_highlight
            )
            st.pyplot(custom_fig, use_container_width=True)
            plt.close(custom_fig)
        except Exception as e:
            st.warning(f"Custom interval plot generation issue: {e}")
