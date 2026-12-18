FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir .
COPY config ./config
ENV ASTRAWEED_CONFIG=/app/config/astraweed.yaml
EXPOSE 8420
CMD ["astra", "run", "--port", "8420"]
