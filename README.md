# Sweet Interval Ranking App

A Streamlit application for identifying and ranking shale-gas sweet intervals. The Excel dataset is bundled with the application, so users do not need to upload a file.

## Scoring logic

- Thickness and depth scores are scaled from 0.4 to 0.8. Thicker intervals receive higher thickness scores; deeper interval midpoints receive higher depth scores. If all qualifying intervals have the same value for either parameter, that component is assigned 0.6.
- Quality component weights include TOC, Vro, Gas, FI, and Shmin. Users can adjust all five weights, which must total 100%.
- The overall score is the sum of the quality, thickness, and depth weighted scores.
- The Sweet Interval Assessment table shows the three weighted score contributions.

## Run locally

1. Install Python 3.10 or newer.
2. Extract this ZIP file.
3. Open a terminal in the extracted folder and run `pip install -r requirements.txt`.
4. Run `streamlit run app.py`.

On Windows, `Run_App_Windows.bat` can be used after Python and the requirements are installed.

## Deploy to Streamlit Community Cloud

1. Upload the contents of this folder to the GitHub repository connected to your Streamlit app.
2. Keep `app.py`, `shale_gas_analysis_shmin_grad.py`, `DataFrame_for_Ranking.xlsx`, and `requirements.txt` in the same repository folder.
3. Commit the changes. Streamlit Community Cloud should redeploy the app automatically.


## Version 8.3 interface updates
- Separated Interval Identification Criteria from Quality Scoring Parameters.
- Moved Gap threshold under Interval Identification Criteria.
- Moved Shmin weight and Shmin contrast for full score under Quality Scoring Parameters.
- Added TOC, Vro, Gas, FI, and Shmin component scores to the first results table.
- Grouped first-table columns by Identification, TOC, Vro, Gas Content, Fracability, Mechanical Properties, Quality, Ranking Scores, Weighted Contributions, and Overall Ranking.


## Version 8.7 updates
- Restored the user-adjustable Shmin contrast for full score control under Quality Scoring Parameters.
- Restricted sweet interval identification to depths of 1965 m and deeper. This is an internal analysis limit and is not displayed in the interface.


### Saved parameter sets
The app can save the current analysis parameters in the browser's local storage. The same browser automatically restores them on the next visit. Saved settings are browser-specific and are not shared across devices or browsers.


## Version 9.5 updates
- Added an option to display all identified intervals or only the top N intervals.
- The full set of intervals is always identified and ranked. The display limit only affects the on-screen ranking table, score-comparison charts, and well-log interval highlights.
- Excel export continues to include all identified and ranked intervals, regardless of the display limit.
