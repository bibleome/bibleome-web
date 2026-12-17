FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY api/ /app/api/
COPY pipelines/ /app/pipelines/

WORKDIR /app/api
ENV PYTHONPATH=/app:/app/api:/app/pipelines
EXPOSE 8110

CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8110"]
