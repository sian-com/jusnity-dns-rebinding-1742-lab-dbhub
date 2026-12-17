FROM python:3.12-alpine

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN addgroup -S lab && adduser -S -G lab -H lab \
    && mkdir -p /app/data && chown lab:lab /app/data
WORKDIR /app
COPY server.py seed.sql tools.json /app/
USER lab
EXPOSE 8000
CMD ["python3", "/app/server.py"]
