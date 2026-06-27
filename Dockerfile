FROM python:3.11-alpine

RUN apk add --no-cache redis

WORKDIR /app
COPY cap.py .

RUN chmod +x cap.py

CMD ["sleep", "infinity"]
