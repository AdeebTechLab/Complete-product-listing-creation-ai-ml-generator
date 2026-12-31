# VisionCart AI — API edition
Original dashboard HTML, CSS and JS retained. No GPU required.

1. Install Python 3.11. Copy `.env.example` to `.env` and fill the two keys using a text editor. Never commit `.env`.
2. Gemini key: https://aistudio.google.com/apikey (select a free-tier eligible model in your account).
3. Pollinations secret key: https://enter.pollinations.ai/keys. Use a key restricted to free/Quest balance, do not add paid balance. Free model access may require positive eligible balance. The backend checks `/models?free=true` and refuses to fall back to paid models. Catalog changes or no free image-edit model will cause an explicit error.
4. Double-click START_WINDOWS.bat, then open http://127.0.0.1:8000. Alternatively create a venv, install requirements and run `python -m uvicorn app.main:app --host 127.0.0.1 --port 8000`.
5. Test listing first, then two studio views. Turn off automatic generation to save quota. Try-on is reference-conditioned illustrative generation, not a dedicated fitting engine. Unseen angles are estimates. Review outputs before use.

API docs: https://gen.pollinations.ai/docs. Live calls require your keys and have not been tested in this package. Existing legacy Gemini image-generation code is retained but not used by the default service wiring. Original tests may assume Gemini image generation; they are retained for reference.
