FROM python:3.11-slim

# OpenSCAD und Schriftarten installieren
RUN apt-get update && apt-get install -y \
    openscad \
    fonts-dejavu-core \
    fonts-liberation \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Ordner für generierte Kunden-STLs
RUN mkdir -p generated

EXPOSE 10000

CMD ["gunicorn", "--bind", "0.0.0.0:10000", "--timeout", "120", "app:app"]
