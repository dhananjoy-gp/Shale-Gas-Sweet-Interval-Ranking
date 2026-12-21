# Sweet Interval Ranking App

A Streamlit application for identifying and ranking shale-gas sweet intervals. The Excel dataset is bundled with the application, so users do not need to upload a file.

## Run locally

1. Install Python 3.10 or newer.
2. Extract this ZIP file.
3. Open a terminal in the extracted folder and run `pip install -r requirements.txt`.
4. Run `streamlit run app.py`.

On Windows, `Run_App_Windows.bat` can be used after Python and the requirements are installed.

## Deploy to Streamlit Community Cloud

1. Upload the contents of this folder to the GitHub repository connected to your Streamlit app.
2. Keep `app.py`, `shale_gas_analysis_shmin_grad.py`, `DataFrame_for_Ranking.xlsx`, and `requirements.txt` in the same repository folder.
3. In Streamlit Community Cloud, select that repository and `app.py` as the entry point, or let the existing deployment redeploy after the commit.

The app includes editable interval and scoring settings, a ranked interval table, weighted score composition, paired log/lab tracks, and Excel export.
