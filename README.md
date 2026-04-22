# 🎓 Smart Attendance System

AI-powered attendance tracking using **YOLOv8**, **face recognition**, and **QR code verification** — with a real-time Flask web dashboard.

---

## 🚀 Quick Start

### 1. Clone / set up the project
```bash
cd smart_attendance_system
python -m venv venv
# Windows:
venv\Scripts\activate
# Linux/macOS:
source venv/bin/activate
```

### 2. Install dependencies
```bash
pip install cmake
pip install dlib          # may take a few minutes to compile
pip install -r requirements.txt
```

### 3. Initialize the database
```bash
python database/db_init.py
```

### 4. Add student photos
Place photos in `data/students/<student_name>/`:
```
data/students/
    ahmed/
        photo1.jpg
    sara/
        photo1.jpg
        photo2.jpg   ← multiple photos = better accuracy
```

### 5. Train / encode faces
```bash
python scripts/train_faces.py
```

### 6. (Optional) Test your camera
```bash
python scripts/test_camera.py
```

### 7. Run the system
```bash
python run.py
# Or without camera (web only):
python run.py --no-camera
```

Open `http://localhost:5000/login` in your browser.

> **Default credentials:** `admin / admin123`

---

## 📁 Project Structure

```
smart_attendance_system/
├── app/                    # Flask application
│   ├── __init__.py         # App factory
│   ├── routes.py           # All web routes and API
│   ├── models.py           # Flask-Login user model
│   └── utils.py            # Helpers (bcrypt, pagination)
│
├── ai/
│   ├── yolo/detect.py          # YOLOv8n person detection
│   ├── face_recognition/
│   │   ├── encode_faces.py     # Encode student images
│   │   └── recognize.py        # Real-time recognition
│   └── qr_verification/
│       └── qr_reader.py        # QR code scanning
│
├── camera/
│   ├── camera_stream.py    # Threaded single camera
│   └── multi_camera.py     # Multi-camera pool
│
├── attendance/
│   ├── attendance_manager.py  # Full AI → DB pipeline
│   ├── rules.py               # Present/Late/verification rules
│   └── exporter.py            # Excel export (pandas)
│
├── database/
│   ├── db_init.py          # Create tables, seed admin
│   ├── queries.py          # All SQL operations
│   └── db.sqlite3          # SQLite database (auto-created)
│
├── api/
│   └── api_server.py       # REST API for camera nodes
│
├── dashboard/
│   ├── templates/          # Jinja2 HTML templates
│   │   ├── login.html
│   │   ├── dashboard.html
│   │   └── table.html
│   └── static/
│       ├── css/style.css
│       └── js/main.js
│
├── data/
│   ├── students/           # Student photo directories
│   ├── exports/            # Generated Excel files
│   ├── logs/               # System logs
│   └── snapshots/          # Auto-captured attendance photos
│
├── config/
│   ├── settings.py         # All configuration
│   └── constants.py        # System constants
│
├── scripts/
│   ├── train_faces.py      # Encode student faces
│   ├── test_camera.py      # Test webcam
│   └── start_system.py     # Launch full system
│
├── requirements.txt
├── run.py                  # Main entry point
└── README.md
```

---

## 🌐 Web Routes

| Route | Description |
|-------|-------------|
| `/login` | Admin login |
| `/dashboard` | Live stats overview |
| `/attendance` | Full attendance table (search + filter) |
| `/export` | Download Excel file |
| `/api/stats` | JSON stats (today) |
| `/api/attendance` | JSON attendance records |
| `/api/students` | JSON student list |
| `/api/mark` | POST: manually mark attendance |

---

## 🧠 How It Works

```
Camera Frame
    │
    ├─▶ YOLOv8n  ─────────── Detect persons
    │         │
    │         └─▶ Face Recognizer ─── Match against student DB
    │                     │
    │         ┌───────────┘
    │         │
    ├─▶ QR Reader ─────────── Scan QR code
    │
    └─▶ Attendance Manager
              ├── Cross-check: face name == QR student?
              ├── Already marked today? → Skip
              ├── Time > 09:00? → Late : Present
              └── Write to SQLite + save snapshot
```

---

## ⚙️ Configuration

Edit `config/settings.py`:

| Setting | Default | Description |
|---------|---------|-------------|
| `CAMERA_ID` | `0` | Primary webcam index |
| `LATE_THRESHOLD_HOUR` | `9` | Hour for "Late" cutoff |
| `FACE_TOLERANCE` | `0.55` | Face match strictness (lower = stricter) |
| `SKIP_FRAMES` | `2` | Process every Nth frame |
| `QR_ENABLED` | `True` | Enable QR verification |
| `PORT` | `5000` | Flask port |

---

## 🔌 Multi-Camera API

Remote camera nodes can POST recognition results to the API server:

```bash
# Start the API server
python api/api_server.py

# Mark attendance from a remote camera
curl -X POST http://localhost:5001/api/camera/mark \
  -H "X-API-Key: camera-secret-key" \
  -H "Content-Type: application/json" \
  -d '{"name": "ahmed", "camera_id": 2}'
```

---

## 📤 Export

- Navigate to `/attendance`, optionally filter by name/date, click **Export Excel**
- Or call `/export?date=2025-01-15&name=ahmed`
- Files saved to `data/exports/`

---

## 🔐 Security

- Passwords hashed with **bcrypt**
- All routes protected with `@login_required`
- Input sanitized before DB queries
- API key required for camera node endpoints

---

## 🛠 Troubleshooting

| Issue | Solution |
|-------|----------|
| `dlib` build fails | Install Visual C++ Build Tools (Windows) or `build-essential` (Linux) |
| Camera not found | Check `CAMERA_ID` in `config/settings.py` |
| Face not recognized | Add more photos, or lower `FACE_TOLERANCE` to 0.6 |
| QR not scanning | Ensure `pyzbar` and `libzbar0` (Linux) are installed |
| `ModuleNotFoundError` | Activate your virtual environment |
"# test-project" 
