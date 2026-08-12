FROM python:3.10-slim

WORKDIR /app

# เพิ่ม build-essential เพื่อติดตั้ง g++ สำหรับคอมไพล์ insightface
RUN apt-get update && apt-get install -y \
    build-essential \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt-get/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN mkdir -p web_photos

EXPOSE 10000

CMD ["gunicorn", "--bind", "0.0.0.0:10000", "app:app", "--timeout", "120", "--workers", "1"]
