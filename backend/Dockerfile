FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    USE_TF=0 \
    TRANSFORMERS_NO_TF=1 \
    USE_TORCH=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=7860

# System libraries for WeasyPrint (Pango/Cairo/GDK-PixBuf), PyMuPDF, and Typst installation
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    xz-utils \
    ca-certificates \
    libpango-1.0-0 \
    libpangocairo-1.0-0 \
    libpangoft2-1.0-0 \
    libgdk-pixbuf-2.0-0 \
    libffi-dev \
    shared-mime-info \
    fonts-liberation \
    fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

# Install Typst CLI for crisp ATS PDF rendering (gracefully skips if unsupported arch)
RUN ARCH=$(uname -m) && \
    if [ "$ARCH" = "x86_64" ]; then TYPST_ARCH="x86_64-unknown-linux-musl"; \
    elif [ "$ARCH" = "aarch64" ]; then TYPST_ARCH="aarch64-unknown-linux-musl"; \
    else TYPST_ARCH=""; fi && \
    if [ -n "$TYPST_ARCH" ]; then \
      curl -fsSL "https://github.com/typst/typst/releases/latest/download/typst-${TYPST_ARCH}.tar.xz" -o /tmp/typst.tar.xz && \
      tar -xJf /tmp/typst.tar.xz -C /tmp && \
      mv /tmp/typst-${TYPST_ARCH}/typst /usr/local/bin/typst && \
      chmod +x /usr/local/bin/typst && \
      rm -rf /tmp/typst*; \
    fi

WORKDIR /app

COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY . .

EXPOSE 7860

CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-7860}"]
