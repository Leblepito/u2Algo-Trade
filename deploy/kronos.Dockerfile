# Kronos forecast service for the forward A/B (docs/superpowers/specs/2026-11-13-forward-kronos-ab-design.md):
# Kronos-small on the CPU behind POST /predict_close (u2algo/kronos/http.py). torch CPU wheels only. The model and
# tokenizer download from Hugging Face on the first request into HF_HOME (its volume); forecasts are cached under
# /state/data/kronos. No exchange keys, no orders, no host port: reachable only inside the compose network.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app HF_HOME=/state/hf
WORKDIR /app
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch \
 && pip install --no-cache-dir "einops==0.8.1" "huggingface_hub>=0.33" "safetensors>=0.6" \
      "numpy>=1.26" "pandas>=2.1" "pyarrow>=15" "pyyaml>=6"
COPY u2algo ./u2algo
COPY external/Kronos/model ./external/Kronos/model
RUN useradd --create-home --uid 10001 u2algo && mkdir -p /state && chown -R u2algo:u2algo /state
USER u2algo
WORKDIR /state
EXPOSE 8000
CMD ["python", "-m", "u2algo.kronos.http", "--port", "8000"]
