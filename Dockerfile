FROM python:3.10-slim

WORKDIR /app

# ติดตั้งแพ็กเกจที่จำเป็น และ patchelf สำหรับจัดการสิทธิ์ไฟล์ .so
RUN apt-get update && apt-get install -y \
    build-essential \
    libgl1 \
    libglib2.0-0 \
    patchelf \
    && rm -rf /var/lib/apt-get/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# สั่งล้างค่าสิทธิ์ executable stack ในไฟล์ .so ของ onnxruntime เพื่อป้องกัน ImportError
RUN find /usr/local/lib/python3.10/site-packages/onnxruntime/ -name "*.so*" -exec patchelf --clear-execstack {} +

COPY . .

RUN mkdir -p web_photos

EXPOSE 10000

CMD ["gunicorn", "--bind", "0.0.0.0:10000", "app:app", "--timeout", "120", "--workers", "1"]
