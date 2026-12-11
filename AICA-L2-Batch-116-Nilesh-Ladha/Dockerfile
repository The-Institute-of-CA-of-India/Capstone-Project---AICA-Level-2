# FinSight - AI Close & Audit Assistant
# Build:  docker build -t finsight .
# Run:    docker run -p 8501:8501 -e GEMINI_API_KEY=your-key finsight
# Open:   http://localhost:8501   (or the server's address)
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN python generate_data.py || true
ENV AI_CALLS_PER_SESSION=40
EXPOSE 8501
HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health')"
CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0", "--server.headless=true"]
