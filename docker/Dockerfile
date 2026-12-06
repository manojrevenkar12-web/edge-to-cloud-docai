FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng tesseract-ocr-fra \
      tesseract-ocr-deu fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
COPY configs ./configs
COPY models ./models
RUN pip install --no-cache-dir -e . uvicorn
USER 10001
EXPOSE 8080
CMD ["docai", "serve", "--port", "8080"]
