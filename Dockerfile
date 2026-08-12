FROM python:3.10-slim

WORKDIR /app

# ติดตั้ง System Dependencies ที่ OpenCV และ InsightFace ต้องใช้
RUN apt-get update && apt-get install -y \
    libgl1-mesa-glx \
    libglib2.0-0 \
    && rm -rf /var/lib/apt-get/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# สร้างโฟลเดอร์สำหรับเก็บภาพ
RUN mkdir -p web_photos

# Render ใช้ Port 10000 เป็นค่าเริ่มต้น
EXPOSE 10000

CMD ["gunicorn", "--bind", "0.0.0.0:10000", "app:app", "--timeout", "120", "--workers", "1"]
