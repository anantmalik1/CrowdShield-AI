# Single-Container Production Dockerfile for Hugging Face Spaces (Port 7860)
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    YOLO_CONFIG_DIR=/tmp/ultralytics \
    MPLCONFIGDIR=/tmp/matplotlib \
    HOME=/home/user \
    PATH="/home/user/.local/bin:${PATH}"

WORKDIR /app

# 1. Install OpenCV system libraries, FFmpeg, curl, and Node.js 20 LTS
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender1 \
    ffmpeg \
    curl \
    ca-certificates \
    gnupg \
    && mkdir -p /etc/apt/keyrings \
    && curl -fsSL https://deb.nodesource.com/gpgkey/nodesource-repo.gpg.key \
       | gpg --dearmor -o /etc/apt/keyrings/nodesource.gpg \
    && echo "deb [signed-by=/etc/apt/keyrings/nodesource.gpg] https://deb.nodesource.com/node_20.x nodistro main" \
       > /etc/apt/sources.list.d/nodesource.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends nodejs \
    && rm -rf /var/lib/apt/lists/*

# 2. Install CPU-only PyTorch wheels (avoids ~2.5 GB CUDA bloat on free HF CPU Spaces)
#    and remaining Python requirements
COPY requirements.txt ./
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch torchvision \
    && pip install --no-cache-dir -r requirements.txt

# 3. Build React + Vite + Three.js production bundle into /app/frontend/dist
COPY frontend/package*.json ./frontend/
RUN cd frontend && npm ci --no-audit --no-fund
COPY frontend/ ./frontend/
RUN cd frontend && npm run build && rm -rf node_modules

# 4. Copy backend source, configuration, scripts, sample generator, and models
COPY configs/ ./configs/
COPY src/ ./src/
COPY scripts/ ./scripts/
COPY sample_data/ ./sample_data/
COPY models/ ./models/

# 5. Export YOLOv11n -> ONNX (416x416 dynamic) if not present & ensure demo sample video
RUN mkdir -p /app/models /app/data/snapshots /app/data/uploads /tmp/ultralytics /tmp/matplotlib \
    && if [ ! -f /app/models/yolo11n.onnx ]; then \
         python scripts/export_onnx.py \
           --weights /app/models/yolo11n.pt \
           --output /app/models/yolo11n.onnx \
           --imgsz 416 \
           --dynamic \
           --no-benchmark; \
       fi \
    && if [ ! -f /app/sample_data/demo_crowd.mp4 ]; then \
         python sample_data/generate_sample_video.py --output sample_data/demo_crowd.mp4; \
       fi

# 6. Run as non-root UID 1000 user with writable /app workspace (HF Spaces standard)
RUN useradd -m -u 1000 user \
    && chown -R user:user /app /tmp/ultralytics /tmp/matplotlib
USER user

EXPOSE 7860

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -f http://localhost:7860/api/health || exit 1

CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "7860"]
