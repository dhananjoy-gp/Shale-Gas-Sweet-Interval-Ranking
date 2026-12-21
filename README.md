# Shale Gas Sweet Interval Ranking App

## Run locally
1. Install Python 3.10 or newer.
2. Install dependencies: `pip install -r requirements.txt`
3. Start the app: `streamlit run app.py`

The app loads `DataFrame_for_Ranking.xlsx` automatically from its own folder. Users do not upload a dataset.

## Publish a public URL
1. Create a GitHub repository and upload all files in this folder.
2. Open https://share.streamlit.io/ and sign in.
3. Deploy the repository, selecting `app.py` as the main file.
4. Share the generated public URL.

## Notes
- The default Shmin input is `Sh_min_cal_grad`.
- Default overall weights are Quality 80%, Thickness 15%, Depth 5%.
- Quality component weights default to 20% each for TOC, Vro, Gas, FI and Shmin.
- Log/laboratory contribution defaults to 30%/70%.
- Results can be downloaded as an Excel workbook.
