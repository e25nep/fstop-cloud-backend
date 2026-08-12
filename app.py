import os
import sqlite3
import json
import base64
import numpy as np
import cv2
from flask import Flask, request, jsonify, send_from_directory
from insightface.app import FaceAnalysis

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
WEB_PHOTO_DIR = os.path.join(BASE_DIR, "web_photos")
DB_NAME = os.path.join(BASE_DIR, "photos.db")
os.makedirs(WEB_PHOTO_DIR, exist_ok=True)

# 🛠️ ใช้ ONNXRuntime ประหยัด RAM (ใช้ RAM ไม่เกิน 180MB)
face_ai = FaceAnalysis(name='buffalo_l', providers=['CPUExecutionProvider'])
face_ai.prepare(ctx_id=0, det_size=(320, 320))

def init_db():
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS photos 
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, 
                  file_name TEXT, 
                  face_embedding TEXT, 
                  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    conn.commit()
    conn.close()

init_db()

def cosine_similarity(a, b):
    return np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b))

# --- API รับรูป + ค่าใบหน้าสำเร็จรูปจากคอมหน้างาน ---
@app.route('/api/upload_photo', methods=['POST'])
def upload_photo():
    try:
        data = request.json
        filename = data['file_name']
        img_b64 = data['image_base64']
        embeddings = data.get('embeddings', [])

        # บันทึกรูปภาพลง Cloud
        img_bytes = base64.b64decode(img_b64)
        filepath = os.path.join(WEB_PHOTO_DIR, filename)
        with open(filepath, 'wb') as f:
            f.write(img_bytes)

        # บันทึกค่าใบหน้าลง Database
        conn = sqlite3.connect(DB_NAME)
        c = conn.cursor()
        if not embeddings:
            c.execute("INSERT INTO photos (file_name, face_embedding) VALUES (?, ?)", (filename, None))
        else:
            for emb in embeddings:
                c.execute("INSERT INTO photos (file_name, face_embedding) VALUES (?, ?)", (filename, json.dumps(emb)))
        conn.commit()
        conn.close()

        return jsonify({'status': 'success', 'filename': filename}), 200
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/photos/<path:filename>')
def serve_photos(filename):
    return send_from_directory(WEB_PHOTO_DIR, filename)

# --- API สแกนหน้าสำหรับแขกในงาน ---
@app.route('/search', methods=['POST'])
def search_face():
    try:
        data = request.json
        img_bytes = base64.b64decode(data['image'].split(',')[1])
        img_cv = cv2.imdecode(np.frombuffer(img_bytes, np.uint8), cv2.IMREAD_COLOR)
        
        # ย่อรูปเซลฟี่แขกก่อนสแกนเพื่อประหยัด CPU/RAM
        h, w = img_cv.shape[:2]
        if max(h, w) > 640:
            scale = 640 / max(h, w)
            img_cv = cv2.resize(img_cv, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)

        faces = face_ai.get(img_cv)
        if not faces:
            return jsonify({'photos': [], 'message': 'ไม่พบใบหน้าในรูปถ่าย กรุณาถ่ายใหม่อีกครั้ง'})
            
        target_emb = faces[0].embedding
        
        conn = sqlite3.connect(DB_NAME)
        c = conn.cursor()
        c.execute("SELECT file_name, face_embedding FROM photos WHERE face_embedding IS NOT NULL")
        rows = c.fetchall()
        conn.close()
        
        matched_photos, seen_files = [], set()
        for file_name, emb_json in rows:
            if file_name not in seen_files:
                emb = np.array(json.loads(emb_json))
                if cosine_similarity(target_emb, emb) >= 0.40:
                    seen_files.add(file_name)
                    matched_photos.append({'file_name': file_name})
                    
        return jsonify({'photos': matched_photos})
    except Exception as e:
        return jsonify({'photos': [], 'error': str(e)})

# --- หน้าเว็บสแกนหน้าฝั่งแขก ---
@app.route('/')
def index():
    return '''<!DOCTYPE html>
<html lang="th">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
    <title>F-STOP AI Photo Search</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <link href="https://fonts.googleapis.com/css2?family=Kanit:wght@300;400;500;600;700&display=swap" rel="stylesheet">
    <style>body { font-family: 'Kanit', sans-serif; background: #030712; color: #fff; }</style>
</head>
<body class="p-4 max-w-md mx-auto text-center">
    <h1 class="text-3xl font-extrabold text-emerald-400 my-4">📸 F-STOP AI</h1>
    <p class="text-xs text-gray-400 mb-6">สแกนใบหน้าเพื่อค้นหารูปถ่ายของคุณในงาน</p>
    
    <div id="cam-box" class="bg-slate-900 p-2 rounded-2xl border border-slate-800 shadow-2xl">
        <video id="video" autoplay playsinline muted class="w-full h-64 object-cover rounded-xl"></video>
        <button id="snap" class="w-full mt-3 bg-emerald-500 text-black font-bold py-3.5 rounded-xl text-base shadow-lg active:scale-95 transition">🔍 ค้นหารูปของฉัน</button>
    </div>
    
    <div id="loading" class="hidden my-8 text-emerald-400 animate-pulse font-bold">กำลังค้นหารูปภาพของคุณ...</div>
    <div id="results" class="grid grid-cols-2 gap-3 my-6"></div>

    <script>
        const video = document.getElementById('video'), snap = document.getElementById('snap'), results = document.getElementById('results'), loading = document.getElementById('loading');
        
        navigator.mediaDevices.getUserMedia({ video: { facingMode: 'user' } }).then(stream => video.srcObject = stream);
        
        snap.onclick = () => {
            const canvas = document.createElement('canvas');
            canvas.width = video.videoWidth; canvas.height = video.videoHeight;
            canvas.getContext('2d').drawImage(video, 0, 0);
            
            loading.classList.remove('hidden'); results.innerHTML = '';
            
            fetch('/search', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ image: canvas.toDataURL('image/jpeg') })
            }).then(r => r.json()).then(data => {
                loading.classList.add('hidden');
                if(data.photos && data.photos.length > 0) {
                    data.photos.forEach(p => {
                        results.innerHTML += `<div class="bg-slate-900 p-2 rounded-xl border border-slate-800">
                            <img src="/photos/${p.file_name}" class="w-full h-36 object-cover rounded-lg mb-2">
                            <a href="/photos/${p.file_name}" download class="block bg-emerald-500/20 text-emerald-300 font-bold text-xs py-2 rounded-lg text-center">⬇️ ดาวน์โหลด</a>
                        </div>`;
                    });
                } else {
                    results.innerHTML = `<p class="col-span-2 text-rose-400 text-sm my-4">${data.message || 'ไม่พบรูปภาพ'}</p>`;
                }
            });
        };
    </script>
</body>
</html>'''

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 10000))
    app.run(host='0.0.0.0', port=port)
