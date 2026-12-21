from pathlib import Path
import io
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import streamlit as st
from shale_gas_analysis_shmin_grad import identify_sweet_intervals, plot_logs

ROOT = Path(__file__).resolve().parent
DATA_FILE = ROOT / "DataFrame_for_Ranking.xlsx"
st.set_page_config(page_title="Sweet Interval Ranking", page_icon="🪨", layout="wide")
st.markdown("""
<style>
.block-container {padding-top: 1.7rem; padding-bottom: 2.5rem;}
[data-testid="stMetric"] {background:#f5f7fa;border:1px solid #e5eaf0;padding:12px 16px;border-radius:12px;}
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
st.success(f"Bundled dataset loaded · {len(df):,} depth samples · {len(df.columns)} data columns")
st.sidebar.header("Analysis settings")
st.sidebar.caption("No Excel upload required. The source dataset is packaged with this app.")

with st.sidebar.expander("Interval identification", expanded=True):
    min_thickness = st.number_input("Minimum thickness (m)", 0.0, 500.0, 5.0, 0.5)
    gap_threshold = st.number_input("Gap merge threshold (m)", 0.0, 100.0, 4.0, 0.5)
    smooth_window = st.number_input("Smoothing window (samples)", 1, 101, 5, 2)
with st.sidebar.expander("Quality cut-offs", expanded=True):
    toc_threshold = st.number_input("TOC (wt. %)", 0.01, 100.0, 5.0, 0.1)
    vro_threshold = st.number_input("Vro (%)", 0.01, 100.0, 1.0, 0.05)
    gas_threshold = st.number_input("Total gas (m³/t)", 0.01, 100.0, 2.0, 0.1)
    fi_threshold = st.number_input("Fracability index", 0.01, 1.0, 0.5, 0.01)
with st.sidebar.expander("Overall score weights", expanded=True):
    st.caption("Must total 100%.")
    qw = st.number_input("Quality (%)", 0, 100, 80)
    tw = st.number_input("Thickness (%)", 0, 100, 15)
    dw = st.number_input("Depth (%)", 0, 100, 5)
    total_overall = qw + tw + dw
    st.caption(f"Total: {total_overall}% {'✓' if total_overall == 100 else '· adjust to 100%'}")
with st.sidebar.expander("Quality component weights", expanded=False):
    st.caption("Must total 100%.")
    tocw = st.number_input("TOC (%)", 0, 100, 20)
    vrow = st.number_input("Vro (%)", 0, 100, 20)
    gasw = st.number_input("Gas (%)", 0, 100, 20)
    fiw = st.number_input("FI (%)", 0, 100, 20)
    shw = st.number_input("Shmin gradient (%)", 0, 100, 20)
    total_quality = tocw + vrow + gasw + fiw + shw
    st.caption(f"Total: {total_quality}% {'✓' if total_quality == 100 else '· adjust to 100%'}")
with st.sidebar.expander("Log and laboratory weights", expanded=False):
    st.caption("Must total 100%.")
    logw = st.number_input("Log data (%)", 0, 100, 30)
    labw = st.number_input("Laboratory data (%)", 0, 100, 70)
    total_sources = logw + labw
    st.caption(f"Total: {total_sources}% {'✓' if total_sources == 100 else '· adjust to 100%'}")
with st.sidebar.expander("Shmin and score normalization", expanded=False):
    adjacent = st.number_input("Adjacent comparison thickness (m)", 0.1, 100.0, 5.0, 0.5)
    contrast_cap = st.number_input("Shmin contrast cap (psi/ft)", 0.001, 1.0, 0.05, 0.005, format="%.3f")
    multiplier = st.number_input("Score cap multiplier", 0.1, 20.0, 2.0, 0.1)
run = st.sidebar.button("Run ranking", type="primary", use_container_width=True)

with st.expander("About the bundled dataset"):
    a, b, c = st.columns(3)
    a.metric("Depth samples", f"{len(df):,}")
    b.metric("Log/data columns", len(df.columns))
    c.metric("Depth coverage", f"{df.MD.min():.1f}–{df.MD.max():.1f} m")
    st.dataframe(df.head(8), use_container_width=True, hide_index=True)

if "result" not in st.session_state:
    st.session_state.result = None
    st.session_state.settings = {}
if run:
    if (total_overall, total_quality, total_sources) != (100, 100, 100):
        st.error("Each weight group must add up to 100% before ranking.")
    else:
        try:
            res = identify_sweet_intervals(
                df, depth_col="MD", min_thickness=min_thickness,
                gap_threshold=gap_threshold, smooth_window=int(smooth_window),
                toc_threshold=toc_threshold, vro_threshold=vro_threshold,
                gas_threshold=gas_threshold, fi_threshold=fi_threshold,
                quality_weight=qw/100, thickness_weight=tw/100, depth_weight=dw/100,
                toc_weight=tocw/100, vro_weight=vrow/100, gas_weight=gasw/100,
                fi_weight=fiw/100, shmin_weight=shw/100,
                shmin_col="Sh_min_cal_grad", shmin_adjacent_thickness=adjacent,
                shmin_contrast_cap=contrast_cap, log_weight=logw/100,
                lab_weight=labw/100, score_cap_multiplier=multiplier
            )
            st.session_state.result = res
            st.session_state.settings = {
                "Overall": f"Quality {qw}%, Thickness {tw}%, Depth {dw}%",
                "Quality": f"TOC {tocw}%, Vro {vrow}%, Gas {gasw}%, FI {fiw}%, Shmin {shw}%",
                "Data contribution": f"Logs {logw}%, Lab {labw}%"
            }
        except Exception as e:
            st.error(f"Ranking failed: {e}")

res = st.session_state.result
if res is None:
    st.info("Choose the analysis settings in the sidebar and click **Run ranking**.")
    st.markdown("#### Default scoring")
    cols = st.columns(3)
    cols[0].metric("Quality", "80%")
    cols[1].metric("Thickness", "15%")
    cols[2].metric("Depth", "5%")
    st.caption("Higher quality and thickness scores are better. A lower interval depth receives a higher depth score.")
    st.stop()
if res.empty:
    st.warning("No qualifying intervals were identified with the current settings.")
    st.stop()

st.subheader("Ranking overview")
top = res.iloc[0]
m1, m2, m3, m4 = st.columns(4)
m1.metric("Intervals identified", len(res))
m2.metric("Top interval", top["Interval"])
m3.metric("Top overall score", f'{top["Overall_Score"]:.3f}')
m4.metric("Top thickness", f'{top["Thickness_m"]:.1f} m')

st.subheader("Ranked sweet intervals")
rank_columns = [
    "Rank", "Interval", "Top_MD", "Base_MD", "Thickness_m",
    "TOC_log", "TOC_lab", "Vro_log", "Vro_lab", "Gas_log", "Gas_lab",
    "FI", "Shmin_grad_sweet", "Shmin_grad_contrast",
    "Quality_Score", "Thickness_Score", "Depth_Score", "Overall_Score"
]
rank_headers = [
    "Rank", "Interval", "Top MD (m)", "Base MD (m)", "Thickness (m)",
    "TOC Log (%)", "TOC Lab (%)", "Vro Log (%)", "Vro Lab (%)",
    "Gas Log", "Gas Lab", "Fracability Index", "Shmin Gradient (psi/ft)",
    "Shmin Contrast (psi/ft)", "Quality Score", "Thickness Score",
    "Depth Score", "Overall Score"
]
ranked = res[rank_columns].copy()
ranked.columns = rank_headers
st.dataframe(ranked.style.format({c: "{:.3f}" for c in rank_headers[2:] if c not in ["Top MD (m)", "Base MD (m)", "Thickness (m)"]} | {
    "Top MD (m)": "{:.2f}", "Base MD (m)": "{:.2f}", "Thickness (m)": "{:.2f}"
}, na_rep="-"), use_container_width=True, hide_index=True)

buffer = io.BytesIO()
with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
    ranked.to_excel(writer, index=False, sheet_name="Sweet Interval Ranking")
    pd.DataFrame([{"Setting": k, "Value": v} for k, v in st.session_state.settings.items()]).to_excel(
        writer, index=False, sheet_name="Scoring Weights")
buffer.seek(0)
st.download_button("Download results as Excel", buffer, file_name="Sweet_Interval_Ranking.xlsx",
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary")

st.subheader("Score comparison")
score_plot = res[["Interval", "Quality_Score", "Thickness_Score", "Depth_Score"]].copy()
score_plot["Quality contribution"] = score_plot["Quality_Score"] * (qw / 100)
score_plot["Thickness contribution"] = score_plot["Thickness_Score"] * (tw / 100)
score_plot["Depth contribution"] = score_plot["Depth_Score"] * (dw / 100)
fig_score, ax_score = plt.subplots(figsize=(10, max(3.2, 0.48 * len(score_plot))))
left = np.zeros(len(score_plot))
for col, label, color in [
    ("Quality contribution", f"Quality × {qw}%", "#2878B5"),
    ("Thickness contribution", f"Thickness × {tw}%", "#E39A35"),
    ("Depth contribution", f"Depth × {dw}%", "#4C9A70")
]:
    vals = score_plot[col].fillna(0).to_numpy()
    ax_score.barh(score_plot["Interval"], vals, left=left, label=label, color=color)
    left += vals
ax_score.set_xlim(0, 1)
ax_score.set_xlabel("Weighted contribution to overall score")
ax_score.set_ylabel("Interval")
ax_score.set_title("Overall score composition")
ax_score.grid(axis="x", linestyle=":", alpha=0.45)
ax_score.set_axisbelow(True)
ax_score.legend(loc="lower right", ncol=3, fontsize=8)
ax_score.invert_yaxis()
fig_score.tight_layout()
st.pyplot(fig_score, use_container_width=True)
plt_close = plt.close
plt_close(fig_score)

st.subheader("Well-log view")
st.caption("Laboratory measurements are overlaid in the same track as their corresponding log-derived parameter.")
track_options = {
    "Gamma ray": ["GR"],
    "Vitrinite reflectance (Log + Lab)": ["Vro", "Vro_lab"],
    "Deep resistivity": ["RESd"],
    "Sonic (DTC)": ["DTC"],
    "Total organic carbon (Log + Lab)": ["TOC", "TOC_lab"],
    "Total porosity": ["PHIt"],
    "Water saturation": ["Sw_mod_Archie"],
    "Total gas (Log + Lab)": ["GmC_Total_mod_Archie_cal", "GmC_lab"],
    "Brittleness index": ["BI_Rickman"],
    "Fracability index": ["FI"],
    "Shmin gradient": ["Sh_min_cal_grad"]
}
selected_names = st.multiselect("Log tracks", list(track_options),
    default=["Gamma ray", "Vitrinite reflectance (Log + Lab)",
             "Total organic carbon (Log + Lab)", "Fracability index", "Shmin gradient"])
md_min, md_max = float(df.MD.min()), float(df.MD.max())
default_depth = (max(md_min, 1948.0), min(md_max, 2420.0))
if default_depth[0] >= default_depth[1]:
    default_depth = (md_min, md_max)
depth_range = st.slider("Depth range (m)", min_value=md_min, max_value=md_max,
    value=default_depth)
if selected_names:
    selected_tracks = [track_options[name] for name in selected_names]
    colors = {"GR": "green", "Vro": "darkorange", "Vro_lab": "red", "RESd": "black",
        "DTC": "blue", "TOC": "teal", "TOC_lab": "red", "PHIt": "brown",
        "Sw_mod_Archie": "dodgerblue", "GmC_Total_mod_Archie_cal": "darkorange",
        "GmC_lab": "purple", "BI_Rickman": "0.3", "FI": "magenta", "Sh_min_cal_grad": "blue"}
    limits = {"GR": (100, 400), "Vro": (0, 2), "Vro_lab": (0, 2), "RESd": (1, 1000),
        "DTC": (40, 120), "TOC": (0, 10), "TOC_lab": (0, 10), "PHIt": (-0.1, 0.3),
        "Sw_mod_Archie": (0, 1), "GmC_Total_mod_Archie_cal": (0, 5),
        "GmC_lab": (0, 5), "BI_Rickman": (0, 1), "FI": (0, 1), "Sh_min_cal_grad": (0.3, 1.2)}
    labels = {"GR": "Gamma ray (API)", "Vro": "Vro Log (%)", "Vro_lab": "Vro Lab (%)",
        "RESd": "Deep resistivity (ohm·m)", "DTC": "Sonic (µs/ft)",
        "TOC": "TOC Log (wt. %)", "TOC_lab": "TOC Lab (wt. %)",
        "PHIt": "Total porosity", "Sw_mod_Archie": "Water saturation",
        "GmC_Total_mod_Archie_cal": "Total gas (m³/t)", "GmC_lab": "Lab gas (m³/t)",
        "BI_Rickman": "Brittleness index", "FI": "Fracability index",
        "Sh_min_cal_grad": "Shmin gradient (psi/ft)"}
    try:
        fig = plot_logs(df, selected_tracks, depth_col="MD", ymin=depth_range[0], ymax=depth_range[1],
            color_map=colors, x_limits=limits, x_labels=labels, x_scales={"RESd": "log"},
            scatter_logs=["Vro_lab", "TOC_lab", "GmC_lab"], sweet_intervals=res)
        st.pyplot(fig, use_container_width=True)
        plt.close(fig)
    except Exception as e:
        st.warning(f"Plot generation issue: {e}")
else:
    st.info("Select one or more log tracks to display.")

with st.expander("Full results table"):
    st.dataframe(res, use_container_width=True, hide_index=True)
