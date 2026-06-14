
FROM python:3.10-slim


WORKDIR /app


RUN apt-get update && apt-get install -y \
    wget \
    curl \
    gnupg \
    ca-certificates \
    fonts-liberation \
    fonts-wqy-zenhei \
    libnss3 \
    libatk-bridge2.0-0 \
    libxkbcommon0 \
    libgtk-3-0 \
    libgbm1 \
    libasound2 \
    libxshmfence1 \
    libglu1 \
    && rm -rf /var/lib/apt/lists/*


COPY requirements.txt .


RUN pip install --no-cache-dir -r requirements.txt


RUN playwright install --with-deps


COPY . .


ENV PYTHONUNBUFFERED=1


ENTRYPOINT ["python", "start.py"]