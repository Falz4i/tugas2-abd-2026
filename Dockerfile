# Untuk pengujian lokal. Streamlit Community Cloud membaca requirements.txt.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 STREAMLIT_BROWSER_GATHER_USAGE_STATS=false
WORKDIR /app
COPY requirements.txt .
RUN python -m pip install --no-cache-dir --only-binary=:all: -r requirements.txt
RUN useradd --create-home --uid 10001 dashboard
COPY app.py .
COPY src/ src/
COPY .streamlit/config.toml .streamlit/config.toml
COPY scripts/check_dashboard.py scripts/check_dashboard.py
USER dashboard
EXPOSE 8501
HEALTHCHECK --interval=15s --timeout=5s --start-period=15s --retries=3 CMD ["python","-c","from urllib.request import urlopen; assert urlopen('http://127.0.0.1:8501/_stcore/health', timeout=4).read().strip()==b'ok'"]
ENTRYPOINT ["streamlit","run","app.py","--server.port=8501","--server.address=0.0.0.0","--server.headless=true"]
