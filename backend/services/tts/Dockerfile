FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py .
EXPOSE 8102
HEALTHCHECK CMD python -c "import httpx; httpx.get('http://localhost:8102/health').raise_for_status()"
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8102"]
