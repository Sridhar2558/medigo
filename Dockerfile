FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN useradd --create-home medigo
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --chown=medigo:medigo . .
RUN mkdir -p /app/media /app/private /app/staticfiles && chown -R medigo:medigo /app
USER medigo
EXPOSE 8000
CMD ["gunicorn","config.wsgi:application","--bind","0.0.0.0:8000"]
