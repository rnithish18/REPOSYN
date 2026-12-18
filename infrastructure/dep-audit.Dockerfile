FROM python:3.12-slim

RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir pip-audit==2.7.3 && \
    apt-get update && \
    apt-get install -y --no-install-recommends nodejs npm && \
    rm -rf /var/lib/apt/lists/*
