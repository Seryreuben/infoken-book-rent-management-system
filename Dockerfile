FROM python:3.12-slim
WORKDIR /app
COPY src/backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY src/backend/ .
CMD ["sh", "-c", "python manage.py migrate && gunicorn config.wsgi -b 0.0.0.0:8000"]
