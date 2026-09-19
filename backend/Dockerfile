# EcoLoop backend image: the FastAPI app served by uvicorn, with CPU-only torch
# for CLIP scoring. Python 3.11 matches CI (.python-version) and black's target.
FROM python:3.11-slim

# --- system configuration ---------------------------------------------------
# Prefer IPv4 in glibc's getaddrinfo() ordering. Supabase and other upstream
# hosts publish AAAA records; in a container network without IPv6 egress the
# client tries IPv6 first and hangs until timeout instead of falling back to
# IPv4. docker-compose.yaml enables IPv6 on its network, but this keeps the
# image robust when it runs elsewhere.
RUN echo "precedence ::ffff:0:0/96  100" >> /etc/gai.conf

# --- dependencies -----------------------------------------------------------
# Installed before the source is copied so this (slow) layer is cached across
# code changes. Runtime deps only; dev/test tooling is in requirements-dev.txt.
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# --- application ------------------------------------------------------------
# .dockerignore keeps tests, scripts, env files and caches out of the context.
# whale_species_centroid.pt is deliberately included: ClipService loads it.
COPY . .

# Run as an unprivileged user. The CLIP model is downloaded from the Hugging
# Face Hub on first use, so the user needs a writable home for that cache.
RUN useradd --system --create-home --uid 1001 appuser
ENV HOME=/home/appuser \
    HF_HOME=/home/appuser/.cache/huggingface
USER appuser

EXPOSE 8000

# Startup bootstraps local services and may pull the CLIP model, hence the
# generous start period. stdlib-only so no extra tooling lands in the image.
HEALTHCHECK --interval=30s --timeout=5s --start-period=90s --retries=3 \
    CMD ["python", "-c", "import sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4).status == 200 else 1)"]

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
