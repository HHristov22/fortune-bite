FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 libsndfile1 ca-certificates && rm -rf /var/lib/apt/lists/* && useradd --create-home --uid 1000 runner
COPY requirements.lock download.py ./
RUN python -m pip install --no-cache-dir -r requirements.lock && python download.py
COPY api.py index.html ./
USER runner
ENV HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
RUN python -c "from api import load_engine, as_wav; assert len(as_wav(load_engine().synth('Добър ден!', voice='woman2', speed=1.0, melody=1.1))) > 44"
EXPOSE 7860
CMD ["python", "-m", "uvicorn", "api:app", "--host", "0.0.0.0", "--port", "7860", "--workers", "1", "--no-access-log"]
