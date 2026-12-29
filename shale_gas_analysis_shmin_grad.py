"""
Shale-gas sweet interval analysis and well-log plotting utilities.

Functions:
1. identify_sweet_intervals() with Shmin gradient contrast scoring
2. print_sweet_intervals()
3. plot_logs()

Required dataframe columns:
MD, TOC, TOC_lab, Vro, Vro_lab,
GmC_Total_mod_Archie_cal, GmC_lab, FI

Dependencies:
numpy, pandas, matplotlib
"""

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from matplotlib.ticker import LogLocator, MaxNLocator, FuncFormatter


def identify_sweet_intervals(
    df,
    depth_col="MD",
    min_depth=1965.0,
    min_thickness=5.0,
    gap_threshold=1.0,
    smooth_window=5,
    toc_threshold=6.0,
    vro_threshold=1.0,
    gas_threshold=2.5,
    fi_threshold=0.55,
    quality_weight=0.8,
    thickness_weight=0.15,
    depth_weight=0.05,
    toc_weight=0.2,
    vro_weight=0.2,
    gas_weight=0.2,
    fi_weight=0.2,
    shmin_weight=0.2,
    shmin_col="Sh_min_cal_grad",
    shmin_adjacent_thickness=5.0,
    shmin_contrast_cap=0.05,  # Assumes Sh_min_cal_grad is in psi/ft
    log_weight=0.5,
    lab_weight=0.5,
    score_cap_multiplier=2.0
):
    import numpy as np
    import pandas as pd

    # --------------------------------------------------------
    # 1. VALIDATE ARGUMENTS
    # --------------------------------------------------------

    if min_depth < 0:
        raise ValueError("Minimum depth must be non-negative.")

    if min_thickness < 0 or gap_threshold < 0:
        raise ValueError(
            "Thickness and gap thresholds must be non-negative."
        )

    if smooth_window < 1:
        raise ValueError(
            "smooth_window must be at least 1."
        )

    weights = {
        "quality_weight": quality_weight,
        "thickness_weight": thickness_weight,
        "depth_weight": depth_weight,
        "toc_weight": toc_weight,
        "vro_weight": vro_weight,
        "gas_weight": gas_weight,
        "fi_weight": fi_weight,
        "shmin_weight": shmin_weight,
        "log_weight": log_weight,
        "lab_weight": lab_weight
    }

    if any(value < 0 for value in weights.values()):
        raise ValueError("All weights must be non-negative.")

    if not np.isclose(quality_weight + thickness_weight + depth_weight, 1.0):
        raise ValueError(
            "Quality, thickness, and depth weights must add up to 1.0."
        )

    if not np.isclose(toc_weight + vro_weight + gas_weight + fi_weight + shmin_weight, 1.0):
        raise ValueError("TOC, Vro, Gas, FI, and Shmin weights must add up to 1.0.")

    if not np.isclose(log_weight + lab_weight, 1.0):
        raise ValueError("Log and lab weights must add up to 1.0.")

    if shmin_adjacent_thickness <= 0 or shmin_contrast_cap <= 0:
        raise ValueError("Shmin adjacent thickness and contrast cap must be positive.")

    if score_cap_multiplier <= 0:
        raise ValueError(
            "score_cap_multiplier must be positive."
        )

    # Overall weights are validated to sum to 1.0; preserve all three.

    # Individual quality-component weights are required to sum to 1.0.
    parameter_weights = {
        "TOC": toc_weight,
        "Vro": vro_weight,
        "Gas": gas_weight,
        "FI": fi_weight,
        "Shmin": shmin_weight
    }

    # --------------------------------------------------------
    # 2. COLUMN DEFINITIONS
    # --------------------------------------------------------

    log_columns = {
        "TOC": "TOC",
        "Vro": "Vro",
        "Gas": "GmC_Total_mod_Archie_cal",
        "FI": "FI"
    }

    lab_columns = {
        "TOC": "TOC_lab",
        "Vro": "Vro_lab",
        "Gas": "GmC_lab"
    }

    thresholds = {
        "TOC": toc_threshold,
        "Vro": vro_threshold,
        "Gas": gas_threshold,
        "FI": fi_threshold
    }

    if any(value <= 0 for value in thresholds.values()):
        raise ValueError(
            "All parameter thresholds must be positive."
        )

    required_columns = [
        depth_col,
        *log_columns.values()
    ]

    missing_columns = [
        col for col in required_columns
        if col not in df.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Missing required columns: {missing_columns}"
        )

    # --------------------------------------------------------
    # 3. PREPARE DATA
    # --------------------------------------------------------

    data = df.copy()

    numeric_columns = set(
        required_columns + list(lab_columns.values()) + [shmin_col]
    )

    for col in numeric_columns:
        if col in data.columns:
            data[col] = pd.to_numeric(
                data[col], errors="coerce"
            )

    data = (
        data.dropna(subset=[depth_col])
        .sort_values(depth_col)
        .drop_duplicates(subset=[depth_col], keep="first")
        .reset_index(drop=True)
    )

    if len(data) < 2:
        raise ValueError("Insufficient depth data.")

    depth = data[depth_col].to_numpy()
    depth_steps = np.diff(depth)
    median_step = np.median(depth_steps)

    if median_step <= 0:
        raise ValueError("Invalid depth sampling.")

    # --------------------------------------------------------
    # 4. SMOOTH CONTINUOUS LOGS
    # --------------------------------------------------------

    smooth_logs = {}

    for parameter, col in log_columns.items():
        smooth_logs[parameter] = (
            data[col]
            .rolling(
                window=smooth_window,
                center=True,
                min_periods=1
            )
            .median()
        )

    # --------------------------------------------------------
    # 5. IDENTIFY QUALIFYING DEPTH POINTS
    # --------------------------------------------------------

    qualifying = pd.Series(
        data[depth_col] >= min_depth, index=data.index
    )

    for parameter in log_columns:
        qualifying &= (
            smooth_logs[parameter] >= thresholds[parameter]
        )

    qualifying &= pd.concat(
        smooth_logs.values(), axis=1
    ).notna().all(axis=1)

    qualifying = qualifying.to_numpy()

    # --------------------------------------------------------
    # 6. IDENTIFY CONTIGUOUS RUNS
    # --------------------------------------------------------

    runs = []
    start = None

    for i, is_qualified in enumerate(qualifying):

        if is_qualified and start is None:
            start = i

        elif not is_qualified and start is not None:
            runs.append((start, i - 1))
            start = None

    if start is not None:
        runs.append((start, len(data) - 1))

    if not runs:
        return pd.DataFrame()

    # --------------------------------------------------------
    # 7. CONVERT RUNS TO DEPTH INTERVALS
    # --------------------------------------------------------

    intervals = []

    for start_idx, end_idx in runs:
        intervals.append({
            "Top_MD": depth[start_idx] - median_step / 2,
            "Base_MD": depth[end_idx] + median_step / 2
        })

    # --------------------------------------------------------
    # 8. MERGE INTERVALS WITH SMALL GAPS
    # --------------------------------------------------------

    merged_intervals = []
    current = intervals[0].copy()

    for interval in intervals[1:]:

        gap = interval["Top_MD"] - current["Base_MD"]

        if gap <= gap_threshold:
            current["Base_MD"] = max(
                current["Base_MD"],
                interval["Base_MD"]
            )
        else:
            merged_intervals.append(current)
            current = interval.copy()

    merged_intervals.append(current)

    # --------------------------------------------------------
    # 9. CALCULATE INTERVAL PROPERTIES AND SCORES
    # --------------------------------------------------------

    results = []

    for interval in merged_intervals:

        top_md = max(interval["Top_MD"], min_depth)
        base_md = interval["Base_MD"]
        thickness = base_md - top_md

        if thickness < min_thickness:
            continue

        interval_data = data[
            (data[depth_col] >= top_md) &
            (data[depth_col] <= base_md)
        ]

        if interval_data.empty:
            continue

        if shmin_col not in data.columns:
            raise ValueError(f"Shmin column '{shmin_col}' not found in dataframe.")

        # Shmin-gradient contrast against equal-thickness adjacent zones.
        sweet_shmin = interval_data[shmin_col].mean()
        over_data = data[
            (data[depth_col] >= top_md - shmin_adjacent_thickness) &
            (data[depth_col] < top_md)
        ]
        under_data = data[
            (data[depth_col] > base_md) &
            (data[depth_col] <= base_md + shmin_adjacent_thickness)
        ]
        over_shmin = over_data[shmin_col].mean()
        under_shmin = under_data[shmin_col].mean()

        if pd.notna(sweet_shmin) and pd.notna(over_shmin) and pd.notna(under_shmin):
            over_contrast = over_shmin - sweet_shmin
            under_contrast = under_shmin - sweet_shmin
            # shmin_contrast = min(over_contrast, under_contrast)
            shmin_contrast = (over_contrast + under_contrast) / 2 
            shmin_score = np.clip(shmin_contrast / shmin_contrast_cap, 0, 1)
        else:
            over_contrast = np.nan
            under_contrast = np.nan
            shmin_contrast = np.nan
            shmin_score = np.nan

        # Continuous log averages
        log_means = {
            parameter: interval_data[col].mean()
            for parameter, col in log_columns.items()
        }

        # Laboratory averages and sample counts
        lab_means = {}
        lab_counts = {}

        for parameter, col in lab_columns.items():

            if col in interval_data.columns:
                values = interval_data[col].dropna()
            else:
                values = pd.Series(dtype=float)

            lab_means[parameter] = (
                values.mean() if not values.empty else np.nan
            )

            lab_counts[parameter] = len(values)

        # ----------------------------------------------------
        # 10. CALCULATE NORMALIZED PARAMETER SCORES
        # ----------------------------------------------------

        parameter_scores = {}

        for parameter in thresholds:

            log_value = log_means[parameter]
            lab_value = lab_means.get(parameter, np.nan)

            weighted_values = []
            available_weights = []

            if pd.notna(log_value) and log_weight > 0:
                weighted_values.append(
                    log_value * log_weight
                )
                available_weights.append(log_weight)

            if pd.notna(lab_value) and lab_weight > 0:
                weighted_values.append(
                    lab_value * lab_weight
                )
                available_weights.append(lab_weight)

            if available_weights:

                combined_value = (
                    sum(weighted_values) /
                    sum(available_weights)
                )

                parameter_scores[parameter] = np.clip(
                    combined_value /
                    (score_cap_multiplier * thresholds[parameter]),
                    0, 1
                )

            else:
                parameter_scores[parameter] = np.nan

        parameter_scores["Shmin"] = shmin_score

        # ----------------------------------------------------
        # 11. WEIGHTED QUALITY SCORE
        # ----------------------------------------------------

        available_scores = {
            parameter: score
            for parameter, score in parameter_scores.items()
            if pd.notna(score) and parameter_weights[parameter] > 0
        }

        if available_scores:

            total_available_weight = sum(
                parameter_weights[p]
                for p in available_scores
            )

            quality_score = sum(
                parameter_scores[p] * parameter_weights[p]
                for p in available_scores
            ) / total_available_weight

        else:
            quality_score = np.nan

        results.append({
            "Top_MD": top_md,
            "Base_MD": base_md,
            "Thickness_m": thickness,

            "TOC_log": log_means["TOC"],
            "TOC_lab": lab_means["TOC"],
            "TOC_lab_n": lab_counts["TOC"],

            "Vro_log": log_means["Vro"],
            "Vro_lab": lab_means["Vro"],
            "Vro_lab_n": lab_counts["Vro"],

            "Gas_log": log_means["Gas"],
            "Gas_lab": lab_means["Gas"],
            "Gas_lab_n": lab_counts["Gas"],

            "FI": log_means["FI"],

            "Shmin_grad_sweet": sweet_shmin,
            "Shmin_grad_over": over_shmin,
            "Shmin_grad_under": under_shmin,
            "Shmin_grad_over_contrast": over_contrast,
            "Shmin_grad_under_contrast": under_contrast,
            "Shmin_grad_contrast": shmin_contrast,
            "Shmin_Score": shmin_score,

            "TOC_Score": parameter_scores["TOC"],
            "Vro_Score": parameter_scores["Vro"],
            "Gas_Score": parameter_scores["Gas"],
            "FI_Score": parameter_scores["FI"],

            "Quality_Score": quality_score
        })

    if not results:
        return pd.DataFrame()

    # --------------------------------------------------------
    # 12. THICKNESS AND OVERALL SCORES
    # --------------------------------------------------------

    result_df = pd.DataFrame(results)

    # Thickness score: map the thinnest-to-thickest qualifying interval
    # range to 0.4-0.8. If all intervals have equal thickness, use 0.6.
    min_thickness_value = result_df["Thickness_m"].min()
    max_thickness_value = result_df["Thickness_m"].max()
    if np.isclose(max_thickness_value, min_thickness_value):
        result_df["Thickness_Score"] = 0.6
    else:
        result_df["Thickness_Score"] = (
            0.4 + 0.4 *
            (result_df["Thickness_m"] - min_thickness_value) /
            (max_thickness_value - min_thickness_value)
        )

    # Depth score: deeper interval midpoints score higher, on a fixed
    # 0.4-0.8 scale. If all midpoints are equal, use 0.6.
    interval_midpoint = (result_df["Top_MD"] + result_df["Base_MD"]) / 2
    shallowest = interval_midpoint.min()
    deepest = interval_midpoint.max()
    if np.isclose(deepest, shallowest):
        result_df["Depth_Score"] = 0.6
    else:
        result_df["Depth_Score"] = (
            0.4 + 0.4 *
            (interval_midpoint - shallowest) / (deepest - shallowest)
        )

    # Explicit weighted components used in the overall score.
    result_df["Quality_Weighted_Score"] = quality_weight * result_df["Quality_Score"]
    result_df["Thickness_Weighted_Score"] = thickness_weight * result_df["Thickness_Score"]
    result_df["Depth_Weighted_Score"] = depth_weight * result_df["Depth_Score"]
    result_df["Overall_Score"] = (
        result_df["Quality_Weighted_Score"] +
        result_df["Thickness_Weighted_Score"] +
        result_df["Depth_Weighted_Score"]
    )

    # --------------------------------------------------------
    # 13. RANK INTERVALS
    # --------------------------------------------------------

    result_df = result_df.sort_values(
        ["Overall_Score", "Thickness_m"],
        ascending=[False, False]
    ).reset_index(drop=True)

    result_df["Rank"] = np.arange(
        1, len(result_df) + 1
    )

    result_df["Interval"] = (
        "SI-" +
        result_df["Rank"].astype(int).astype(str).str.zfill(2)
    )

    output_columns = [
        "Rank", "Interval",
        "Top_MD", "Base_MD", "Thickness_m",
        "TOC_log", "TOC_lab", "TOC_lab_n",
        "Vro_log", "Vro_lab", "Vro_lab_n",
        "Gas_log", "Gas_lab", "Gas_lab_n",
        "FI",
        "TOC_Score", "Vro_Score",
        "Gas_Score", "FI_Score", "Shmin_Score",
        "Shmin_grad_sweet", "Shmin_grad_over", "Shmin_grad_under",
        "Shmin_grad_over_contrast", "Shmin_grad_under_contrast", "Shmin_grad_contrast",
        "Quality_Score", "Thickness_Score", "Depth_Score",
        "Quality_Weighted_Score", "Thickness_Weighted_Score", "Depth_Weighted_Score",
        "Overall_Score"
    ]

    return result_df[output_columns]



def print_sweet_intervals(sweet_intervals):
    """Display a formatted, readable sweet-interval table in Jupyter."""

    if sweet_intervals is None or sweet_intervals.empty:
        print("No qualifying sweet intervals identified.")
        return

    table = sweet_intervals.copy().round(3)
    table = table.rename(columns={
        "Top_MD": "Top (m)",
        "Base_MD": "Base (m)",
        "Thickness_m": "Thickness (m)",
        "TOC_log": "TOC log",
        "TOC_lab": "TOC lab",
        "TOC_lab_n": "TOC lab n",
        "Vro_log": "Vro log",
        "Vro_lab": "Vro lab",
        "Vro_lab_n": "Vro lab n",
        "Gas_log": "Gas log",
        "Gas_lab": "Gas lab",
        "Gas_lab_n": "Gas lab n",
        "Quality_Score": "Quality score",
        "Thickness_Score": "Thickness score",
        "Depth_Score": "Depth score",
        "Overall_Score": "Overall score"
    })

    try:
        from IPython.display import display
        numeric_columns = table.select_dtypes(include="number").columns
        formatters = {column: "{:.3f}".format for column in numeric_columns}
        for column in ["Rank", "TOC lab n", "Vro lab n", "Gas lab n"]:
            if column in formatters:
                formatters[column] = "{:.0f}".format

        styled = (
            table.style
            .format(formatters, na_rep="-")
            .set_caption("Ranked Shale Gas Sweet Intervals")
            .set_properties(**{
                "text-align": "center",
                "padding": "7px 10px",
                "border": "1px solid #d9dee7",
                "white-space": "nowrap"
            })
            .set_table_styles([
                {"selector": "caption", "props": [
                    ("caption-side", "top"), ("font-size", "15px"),
                    ("font-weight", "bold"), ("color", "#243247"),
                    ("padding", "8px")
                ]},
                {"selector": "th", "props": [
                    ("background-color", "#263b5a"), ("color", "white"),
                    ("font-weight", "bold"), ("text-align", "center"),
                    ("padding", "8px 10px")
                ]},
                {"selector": "tbody tr:nth-child(even)", "props": [
                    ("background-color", "#f1f5f9")
                ]},
                {"selector": "tbody tr:hover", "props": [
                    ("background-color", "#e2eaf4")
                ]}
            ])
            .hide(axis="index")
        )
        display(styled)
    except ImportError:
        print(table.to_string(index=False))



def plot_logs(
    df,
    logs,
    depth_col="MD",
    ymin=None,
    ymax=2420,
    gap_threshold=1.0,
    color_map=None,
    x_limits=None,
    x_labels=None,
    x_scales=None,
    x_divisions=None,
    scatter_logs=None,
    fills=None,
    save_path=None,
    title_size=12,
    label_size=11,
    tick_size=10,
    legend_size=9,
    show_log_minor_labels=False,
    sweet_intervals=None
):
    """
    Plot well logs with scatter measurements, fills, and sweet-interval
    shading. Depth labels remain centred in the depth track, while sweet
    interval labels are placed in the gap before the first log track.
    """

    if depth_col not in df.columns:
        raise ValueError(f"{depth_col} not found in dataframe")

    color_map = color_map or {}
    x_limits = x_limits or {}
    x_labels = x_labels or {}
    x_scales = x_scales or {}
    x_divisions = x_divisions or {}
    scatter_logs = scatter_logs or []
    fills = fills or []

    data = df.sort_values(depth_col).reset_index(drop=True)
    depth = data[depth_col].to_numpy(dtype=float)

    if len(data) == 0:
        raise ValueError("The dataframe is empty.")

    if ymin is None:
        ymin = float(data[depth_col].min())
    if ymax is None:
        ymax = float(data[depth_col].max())

    depth_diff = np.diff(depth)

    def build_curve(values):
        new_depth = [depth[0]]
        new_values = [values[0]]

        for k in range(1, len(depth)):
            if depth_diff[k - 1] > gap_threshold:
                new_depth.append(depth[k - 1] + 0.001)
                new_values.append(np.nan)

            new_depth.append(depth[k])
            new_values.append(values[k])

        return np.asarray(new_values), np.asarray(new_depth)

    n_tracks = len(logs) + 1

    fig, ax = plt.subplots(
        1,
        n_tracks,
        figsize=(3.5 * len(logs) + 2, 8),
        gridspec_kw={"width_ratios": [0.38] + [1] * len(logs)}
    )

    if n_tracks == 1:
        ax = np.asarray([ax])

    fig.patch.set_facecolor("#e6e6e6")

    axis_offset = -1.04
    axis_spacing = -0.04
    max_axes = 1

    minor_lines = np.arange(
        np.floor(ymin / 10) * 10, ymax + 10, 10
    )
    major_lines = np.arange(
        np.floor(ymin / 100) * 100, ymax + 100, 100
    )

    # interval_colors = [
    #     "#a8d5a2", "#a6cee3", "#fdbf6f", "#d9d9d9",
    #     "#cab2d6", "#ffff99", "#fb9a99", "#b2df8a"
    # ]

    interval_colors = [
    "#66BB6A",  # Green
    "#42A5F5",  # Blue
    "#FFA726",  # Orange
    "#AB47BC",  # Purple
    "#EF5350",  # Red
    "#26A69A",  # Teal
    "#D4A017",  # Golden yellow
    "#78909C"   # Blue-grey
]

    # ---------------------------------------------------------
    # DEPTH TRACK
    # ---------------------------------------------------------

    depth_ax = ax[0]
    depth_ax.set_ylim(ymin, ymax)
    depth_ax.invert_yaxis()
    depth_ax.set_xlim(0, 1)
    depth_ax.set_xticks([])
    depth_ax.set_yticks([])

    depth_ax.set_title(
        "Depth (m)",
        fontsize=label_size,
        fontweight="bold",
        pad=15
    )

    # Shade sweet intervals on the depth track.
    if sweet_intervals is not None and not sweet_intervals.empty:
        for rank, row in sweet_intervals.reset_index(drop=True).iterrows():
            top = max(float(row["Top_MD"]), ymin)
            base = min(float(row["Base_MD"]), ymax)

            if top >= base:
                continue

            color = interval_colors[rank % len(interval_colors)]

            depth_ax.axhspan(
                top, base,
                color=color,
                alpha=0.3,
                zorder=0
            )

    # Depth grid lines.
    for d in minor_lines:
        if ymin <= d <= ymax:
            depth_ax.axhline(
                d,
                color="gray",
                linestyle=":",
                linewidth=0.7
            )

    # Major depth labels stay centred in the depth track.
    for d in major_lines:
        if ymin <= d <= ymax:
            depth_ax.axhline(
                d,
                color="gray",
                linestyle="--",
                linewidth=0.7
            )

            depth_ax.text(
                0.5,
                d,
                f"{int(d)}",
                ha="center",
                va="center",
                fontsize=tick_size + 1,
                fontweight="bold",
                transform=depth_ax.get_yaxis_transform(),
                bbox=dict(
                    facecolor="white",
                    edgecolor="none",
                    pad=1
                ),
                zorder=5
            )

    for spine in depth_ax.spines.values():
        spine.set_visible(True)
        spine.set_linewidth(1.2)

    # ---------------------------------------------------------
    # LOG TRACKS
    # ---------------------------------------------------------

    for i, item in enumerate(logs):

        cols = list(item) if isinstance(item, (list, tuple)) else [item]

        missing = [col for col in cols if col not in data.columns]

        if missing:
            raise ValueError(
                f"Track {i} contains missing columns: {missing}"
            )

        base_ax = ax[i + 1]
        base_ax.set_ylim(ymin, ymax)
        base_ax.invert_yaxis()

        # Shade sweet intervals behind the curves.
        if sweet_intervals is not None and not sweet_intervals.empty:
            for rank, row in sweet_intervals.reset_index(drop=True).iterrows():

                top = max(float(row["Top_MD"]), ymin)
                base = min(float(row["Base_MD"]), ymax)

                if top < base:
                    base_ax.axhspan(
                        top,
                        base,
                        color=interval_colors[rank % len(interval_colors)],
                        alpha=0.3,
                        zorder=0
                    )

        axes_list = []
        curve_data = {}
        curve_axes = {}

        for d in minor_lines:
            if ymin <= d <= ymax:
                base_ax.axhline(
                    d,
                    color="gray",
                    linestyle=":",
                    linewidth=0.5
                )

        for d in major_lines:
            if ymin <= d <= ymax:
                base_ax.axhline(
                    d,
                    color="gray",
                    linestyle="--",
                    linewidth=0.5
                )

        for j, col in enumerate(cols):

            scale = x_scales.get(col, "linear")
            limits = x_limits.get(col)
            color = color_map.get(col, "black")
            divisions = x_divisions.get(col, 4)

            if j == 0:
                plot_ax = base_ax
            else:
                plot_ax = base_ax.twiny()
                plot_ax.set_facecolor("none")

            if plot_ax not in axes_list:
                axes_list.append(plot_ax)

            axis_index = axes_list.index(plot_ax)

            plot_ax.xaxis.set_ticks_position("bottom")
            plot_ax.xaxis.set_label_position("bottom")

            plot_ax.spines["bottom"].set_position(
                ("axes", -(axis_offset + axis_index * axis_spacing))
            )

            # Logarithmic scale.
            if scale == "log":

                plot_ax.set_xscale("log")

                plot_ax.xaxis.set_major_locator(
                    LogLocator(base=10)
                )

                plot_ax.xaxis.set_minor_locator(
                    LogLocator(base=10, subs=np.arange(2, 10))
                )

                def log_formatter(x, pos):
                    if x <= 0:
                        return ""

                    exponent = np.floor(np.log10(x))
                    base = x / (10 ** exponent)

                    if abs(base - 1) < 1e-10:
                        return f"{int(x):g}"

                    return (
                        f"{int(x):g}"
                        if show_log_minor_labels else ""
                    )

                formatter = FuncFormatter(log_formatter)

                plot_ax.xaxis.set_major_formatter(formatter)
                plot_ax.xaxis.set_minor_formatter(formatter)

                plot_ax.grid(
                    which="major",
                    axis="x",
                    linestyle="--",
                    alpha=0.7
                )

                plot_ax.grid(
                    which="minor",
                    axis="x",
                    linestyle=":",
                    alpha=0.6
                )

            # Linear scale.
            else:

                plot_ax.xaxis.set_major_locator(
                    MaxNLocator(nbins=divisions)
                )

                plot_ax.xaxis.set_major_formatter(
                    FuncFormatter(
                        lambda x, pos:
                        f"{int(x)}"
                        if abs(x - int(x)) < 1e-8
                        else f"{x:g}"
                    )
                )

                plot_ax.grid(
                    which="major",
                    axis="x",
                    linestyle="-",
                    alpha=0.5
                )

            values = pd.to_numeric(
                data[col],
                errors="coerce"
            ).to_numpy()

            curve_data[col] = values
            curve_axes[col] = plot_ax

            # Scatter or continuous curve.
            if col in scatter_logs:

                valid = np.isfinite(values) & np.isfinite(depth)

                plot_ax.scatter(
                    values[valid],
                    depth[valid],
                    color=color,
                    s=35,
                    zorder=5
                )

            else:

                new_values, new_depth = build_curve(values)

                plot_ax.plot(
                    new_values,
                    new_depth,
                    color=color,
                    zorder=3
                )

            if limits is not None:
                plot_ax.set_xlim(limits)

            plot_ax.set_xlabel(
                x_labels.get(col, col),
                fontsize=label_size,
                color=color,
                fontweight="bold"
            )

            plot_ax.tick_params(
                axis="x",
                labelsize=tick_size,
                colors=color
            )

            for label in plot_ax.get_xticklabels(which="both"):
                label.set_fontweight("bold")

        # -----------------------------------------------------
        # FILLS
        # -----------------------------------------------------

        for fill in fills:

            if fill["track"] != i:
                continue

            c1 = fill["curve1"]
            c2 = fill.get("curve2")

            if c1 not in curve_data:
                continue

            x1 = curve_data[c1]

            if c2 is None:

                ax1 = curve_axes[c1]
                xmin, xmax = ax1.get_xlim()

                base_ax.fill_betweenx(
                    depth,
                    xmin,
                    x1,
                    color=fill.get("color_left", "blue"),
                    alpha=fill.get("alpha_left", 0.3),
                    zorder=1
                )

                base_ax.fill_betweenx(
                    depth,
                    x1,
                    xmax,
                    color=fill.get("color_right", "yellow"),
                    alpha=fill.get("alpha_right", 0.3),
                    zorder=1
                )

                continue

            if c2 not in curve_data:
                continue

            x2 = curve_data[c2]

            ax1 = curve_axes[c1]
            ax2 = curve_axes[c2]

            pts1 = ax1.transData.transform(
                np.column_stack([x1, depth])
            )

            pts2 = ax2.transData.transform(
                np.column_stack([x2, depth])
            )

            inv = base_ax.transData.inverted()

            pts1_base = inv.transform(pts1)
            pts2_base = inv.transform(pts2)

            x1b = pts1_base[:, 0]
            x2b = pts2_base[:, 0]

            condition = fill.get("condition")

            if condition == "left":
                mask = x1b < x2b
            elif condition == "right":
                mask = x1b > x2b
            else:
                mask = np.ones_like(x1b, dtype=bool)

            base_ax.fill_betweenx(
                depth,
                x1b,
                x2b,
                where=mask,
                interpolate=True,
                color=fill.get("color", "gray"),
                alpha=fill.get("alpha", 0.3),
                zorder=1
            )

        max_axes = max(max_axes, len(axes_list))

        base_ax.set_yticklabels([])
        base_ax.tick_params(axis="y", left=False)

        base_ax.axhline(
            ymax,
            color="black",
            linewidth=2.75,
            zorder=10
        )

        for spine in base_ax.spines.values():
            spine.set_visible(True)
            spine.set_linewidth(1.2)

    # ---------------------------------------------------------
    # FINAL LAYOUT
    # ---------------------------------------------------------

    bottom_margin = 0.12 + axis_offset + max_axes * axis_spacing

    plt.subplots_adjust(
        bottom=bottom_margin,
        wspace=0.28
    )

    # ---------------------------------------------------------
    # SWEET INTERVAL LABELS
    # Place labels in the gap between depth and first log track.
    # ---------------------------------------------------------

    if sweet_intervals is not None and not sweet_intervals.empty:

        fig.canvas.draw()

        depth_box = depth_ax.get_position()
        first_log_box = ax[1].get_position()

        label_x = (depth_box.x1 + first_log_box.x0) / 2

        placed_label_depths = []

        depth_clearance = max(
            (ymax - ymin) * 0.025,
            2.0
        )

        for rank, row in sweet_intervals.reset_index(drop=True).iterrows():

            top = max(float(row["Top_MD"]), ymin)
            base = min(float(row["Base_MD"]), ymax)

            if top >= base:
                continue

            midpoint = (top + base) / 2
            thickness = base - top
            inset = min(thickness * 0.18, depth_clearance)

            candidates = [
                midpoint,
                top + inset,
                base - inset,
                top + thickness * 0.30,
                top + thickness * 0.70
            ]

            candidates = [
                value for value in candidates
                if top < value < base
            ]

            if not candidates:
                continue

            def label_clearance(value):

                distances = [
                    abs(value - tick)
                    for tick in major_lines
                    if ymin <= tick <= ymax
                ]

                distances.extend(
                    abs(value - other)
                    for other in placed_label_depths
                )

                return min(distances) if distances else float("inf")

            label_depth = max(
                candidates,
                key=label_clearance
            )

            placed_label_depths.append(label_depth)

            # Convert the depth position to figure coordinates.
            label_y = fig.transFigure.inverted().transform(
                depth_ax.transData.transform((0.5, label_depth))
            )[1]

            fig.text(
                label_x,
                label_y,
                str(row["Interval"]),
                ha="center",
                va="center",
                fontsize=12,
                fontweight="bold",
                color="black",
                zorder=20,
                bbox=dict(
                    facecolor="white",
                    edgecolor="#64748b",
                    linewidth=0.5,
                    alpha=0.95,
                    boxstyle="round,pad=1"
                )
            )

    # ---------------------------------------------------------
    # SAVE AND DISPLAY
    # ---------------------------------------------------------

    if save_path:
        plt.savefig(
            save_path,
            dpi=300,
            bbox_inches="tight",
            facecolor=fig.get_facecolor()
        )

    plt.show()
    return fig

