FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
RUN pip install --no-cache-dir 'psycopg[binary]==3.2.12' \
    && python -c 'from urllib.request import urlretrieve; urlretrieve("https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem", "/app/rds-ca.pem")'
COPY init_db.py .
USER 65532:65532
ENTRYPOINT ["python", "/app/init_db.py"]
