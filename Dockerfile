FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home --uid 10001 aeris && mkdir /data && chown aeris:aeris /data
COPY aeris ./aeris
USER aeris
ENV AERIS_DB=/data/aeris.db
EXPOSE 8000
CMD ["uvicorn","aeris.api:app","--host","0.0.0.0","--port","8000"]
