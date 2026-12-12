# HomeNext AI Discovery Engine

A small, publicly deployable Streamlit prototype for first-pass customer-review analysis.

## Deploy on Streamlit Community Cloud
1. Create a public GitHub repository named `homenext-ai-discovery-engine`.
2. Upload `app.py` and `requirements.txt` from this folder to the repository root.
3. Open https://share.streamlit.io and choose **Create app**.
4. Select the repository, branch `main`, and main file path `app.py`.
5. Click **Deploy**. Wait for the app to finish building.
6. Open the generated `https://....streamlit.app` URL in an incognito/private window to verify it is public.

## Important limitation
This prototype uses transparent keyword-based rules, not a hosted LLM. It is suitable as an interactive first-pass classification demo, not as a validated production AI model. Human review and correction are built in. Do not paste personal or sensitive information.
