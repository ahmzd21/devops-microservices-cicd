FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .
COPY templates/ templates/
COPY tests/ tests/

ENV PORT=80 PYTHONUNBUFFERED=1
EXPOSE 80
CMD ["python", "app.py"]
