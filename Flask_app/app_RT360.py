
import cv2
import json
import time
import serial
import zipfile
import io
from pathlib import Path
from threading import Thread, Lock, Event
from flask import Flask, render_template, Response, request, send_file, jsonify, redirect, url_for
from Picam_preset_scanner import get_camera, capture_both_formats
import Picam_preset_scanner as picam

# ── Paths ──────────────────────────────────────────────────────────────────
base_path = Path.home() / "Pictures" / "RT360_Capture"
SETTINGS_FILE = base_path / "settings.json"
SERIAL_PORT = "/dev/ttyACM0"
BAUD_RATE = 115200

# ── Scan detail levels ─────────────────────────────────────────────────────
# Arduino: 1 STEP komanda = 96 motora koraka = 5.625°
# Pun krug = 6144 motora koraka = 64 STEP komande
# Foto-brojevi moraju biti djeljivi s 64 da platforma napravi točno 360°.
STEPS_PER_REVOLUTION = 64
DETAIL_LEVELS = {
    1: {"photos": 8,  "steps_per_photo": 8, "label": "Osnovno",  "degrees": 45},
    2: {"photos": 16, "steps_per_photo": 4, "label": "Normalno", "degrees": 22.5},
    3: {"photos": 32, "steps_per_photo": 2, "label": "Detaljno", "degrees": 11.25},
    4: {"photos": 64, "steps_per_photo": 1, "label": "Ultra",    "degrees": 5.625},
}

# ── Settings ───────────────────────────────────────────────────────────────
DEFAULT_SETTINGS = {
    "SAVE_JPG": True,
    "SAVE_DNG": False,
    "C_res": "4056x3040",
    "C_rotation": 90,
    "C_AwbMode": "incandescent",
    "scan_detail_level": 2,
}

def load_app_settings():
    s = dict(DEFAULT_SETTINGS)
    if SETTINGS_FILE.exists():
        try:
            with open(SETTINGS_FILE) as f:
                s.update(json.load(f))
        except Exception:
            pass
    # ensure int types
    s["C_rotation"] = int(s["C_rotation"])
    s["scan_detail_level"] = int(s["scan_detail_level"])
    return s

def persist_settings(s):
    SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(SETTINGS_FILE, "w") as f:
        json.dump(s, f, indent=2)

def apply_picam_settings(s):
    picam.SAVE_JPG = s["SAVE_JPG"]
    picam.SAVE_DNG = s["SAVE_DNG"]
    w, h = map(int, s["C_res"].split("x"))
    picam.C_res = (w, h)
    picam.C_rotation = int(s["C_rotation"])
    picam.C_AwbMode = s["C_AwbMode"]

app_settings = load_app_settings()
apply_picam_settings(app_settings)

# ── Scan state ─────────────────────────────────────────────────────────────
scan_cancel_event = Event()
scan_pause_event = Event()
scan_in_progress = False
scan_paused = False
scan_complete = False
current_scan_step = 0
total_scan_steps = DETAIL_LEVELS[app_settings["scan_detail_level"]]["steps"]

# ── Preview state ──────────────────────────────────────────────────────────
streaming = False
output_frame_0 = None
output_frame_1 = None

app = Flask(__name__)

# ── Locks ──────────────────────────────────────────────────────────────────
frame_lock_0 = Lock()
frame_lock_1 = Lock()
camera_lock_0 = Lock()
camera_lock_1 = Lock()
focus_lock_0 = Lock()
focus_lock_1 = Lock()

zoom_levels = [1.0, 1.0]
ZOOM_STEP = 0.3
ZOOM_MIN = 0.5
ZOOM_MAX = 10.0
focus_values = [2.0, 2.0]
FOCUS_MIN = 0.0
FOCUS_MAX = 10.0
FOCUS_STEP = 0.1

# ── Rotation helper ────────────────────────────────────────────────────────
def rotate_frame(frame, rotation):
    if rotation == 90:
        return cv2.rotate(frame, cv2.ROTATE_90_CLOCKWISE)
    if rotation == 180:
        return cv2.rotate(frame, cv2.ROTATE_180)
    if rotation == 270:
        return cv2.rotate(frame, cv2.ROTATE_90_COUNTERCLOCKWISE)
    return frame

# ── Preview worker ─────────────────────────────────────────────────────────
def preview_worker(cam_id):
    global output_frame_0, output_frame_1, streaming
    lock = camera_lock_0 if cam_id == 0 else camera_lock_1
    if not lock.acquire(timeout=5):
        return
    try:
        cam = get_camera(cam_id)
        cam.configure(cam.create_video_configuration(main={"size": (640, 480)}))
        cam.start()
        while streaming:
            raw = cam.capture_array()
            raw = cv2.cvtColor(raw, cv2.COLOR_RGB2BGR)
            h, w, _ = raw.shape
            zoom = zoom_levels[cam_id]
            zoom_w = int(w / zoom)
            zoom_h = int(h / zoom)
            x1 = (w - zoom_w) // 2
            y1 = (h - zoom_h) // 2
            cropped = raw[y1:y1 + zoom_h, x1:x1 + zoom_w]
            frame = cv2.resize(cropped, (w, h))
            frame = rotate_frame(frame, picam.C_rotation)
            encoded = cv2.imencode(".jpg", frame)[1].tobytes()
            if cam_id == 0:
                with frame_lock_0:
                    output_frame_0 = encoded
            else:
                with frame_lock_1:
                    output_frame_1 = encoded
            time.sleep(0.03)
        cam.stop()
    except Exception as e:
        print(f"[PREVIEW] Camera {cam_id} error: {e}")
    finally:
        lock.release()

# ── Preview routes ─────────────────────────────────────────────────────────
@app.route("/start_preview")
def start_preview():
    global streaming
    if not streaming:
        streaming = True
        Thread(target=preview_worker, args=(0,), daemon=True).start()
        Thread(target=preview_worker, args=(1,), daemon=True).start()
    return "", 204

@app.route("/stop_preview")
def stop_preview():
    global streaming
    streaming = False
    return "", 204

@app.route("/scan_preview/<int:cam_id>")
def scan_preview(cam_id):
    frame = picam.last_preview.get(cam_id)
    if frame:
        return Response(frame, mimetype="image/jpeg")
    return send_file(Path(app.static_folder) / "no_signal.png")

@app.route("/video_feed/<int:cam_id>")
def video_feed(cam_id):
    def generate():
        while streaming:
            if cam_id == 0:
                with frame_lock_0:
                    frame = output_frame_0
            else:
                with frame_lock_1:
                    frame = output_frame_1
            if frame:
                yield (b"--frame\r\n"
                       b"Content-Type: image/jpeg\r\n\r\n" + frame + b"\r\n")
            time.sleep(0.03)
    return Response(generate(), mimetype="multipart/x-mixed-replace; boundary=frame")

# ── Index ──────────────────────────────────────────────────────────────────
@app.route("/")
def index():
    return render_template("index.html",
        FOCUS_MIN=FOCUS_MIN,
        FOCUS_MAX=FOCUS_MAX,
        FOCUS_STEP=FOCUS_STEP,
        focus_values=focus_values,
        active_folder=current_scan_folder.name,
        scan_complete=scan_complete)

# ── Zoom ───────────────────────────────────────────────────────────────────
@app.route("/zoom/<int:cam_id>/<action>")
def zoom(cam_id, action):
    if cam_id not in [0, 1]:
        return "Invalid camera ID", 400
    current = zoom_levels[cam_id]
    if action == "in":
        zoom_levels[cam_id] = min(current + ZOOM_STEP, ZOOM_MAX)
    elif action == "out":
        zoom_levels[cam_id] = max(current - ZOOM_STEP, ZOOM_MIN)
    elif action == "reset":
        zoom_levels[cam_id] = 1.0
    return "", 204

# ── Focus ──────────────────────────────────────────────────────────────────
@app.route("/autofocus/<int:cam_id>")
def autofocus(cam_id):
    if cam_id not in [0, 1]:
        return "Invalid camera ID", 400
    lock = focus_lock_0 if cam_id == 0 else focus_lock_1
    if not lock.acquire(timeout=2):
        return "Focus busy", 503
    try:
        cam = get_camera(cam_id)
        cam.autofocus_cycle()
        return "", 204
    except Exception:
        return "Error", 500
    finally:
        lock.release()

@app.route("/set_focus/<int:cam_id>", methods=["POST"])
def set_focus(cam_id):
    if cam_id not in [0, 1]:
        return "Invalid camera ID", 400
    lock = focus_lock_0 if cam_id == 0 else focus_lock_1
    if not lock.acquire(timeout=2):
        return "Focus busy", 503
    try:
        value = float(request.form.get("value", 2.0))
        value = max(FOCUS_MIN, min(value, FOCUS_MAX))
        cam = get_camera(cam_id)
        cam.set_controls({"AfMode": 0, "LensPosition": value})
        return "", 204
    except Exception:
        return "Error", 500
    finally:
        lock.release()

# ── Scan ───────────────────────────────────────────────────────────────────
@app.route("/start_scan")
def start_scan():
    if not scan_in_progress:
        Thread(target=scan_worker, daemon=True).start()
    return "", 204

@app.route("/cancel_scan")
def cancel_scan():
    scan_cancel_event.set()
    scan_pause_event.clear()
    return "", 204

@app.route("/pause_scan")
def pause_scan():
    global scan_paused
    scan_paused = True
    scan_pause_event.set()
    return "", 204

@app.route("/resume_scan")
def resume_scan():
    global scan_paused
    scan_paused = False
    scan_pause_event.clear()
    return "", 204

@app.route("/scan_status")
def scan_status():
    return jsonify({
        "scan_in_progress": scan_in_progress,
        "scan_paused": scan_paused,
        "scan_complete": scan_complete,
        "current_scan_step": current_scan_step,
        "total_scan_steps": total_scan_steps,
        "active_folder": current_scan_folder.name,
    })

def _wait_for_done(ser, timeout_s=10):
    """Pošalji STEP i čekaj DONE od Arduina. Vraća False ako timeout."""
    ser.write(b"STEP\n")
    t0 = time.time()
    while True:
        if ser.in_waiting:
            if ser.readline().decode().strip() == "DONE":
                return True
        elif time.time() - t0 > timeout_s:
            print("[SCAN] Arduino timeout.")
            return False
        time.sleep(0.01)

def scan_worker():
    global streaming, scan_in_progress, scan_paused, scan_complete
    global current_scan_step, total_scan_steps

    level = int(app_settings.get("scan_detail_level", 2))
    level_info = DETAIL_LEVELS.get(level, DETAIL_LEVELS[2])
    num_photos       = level_info["photos"]
    steps_per_photo  = level_info["steps_per_photo"]
    total_scan_steps = num_photos

    scan_in_progress = True
    scan_complete = False
    current_scan_step = 0
    scan_cancel_event.clear()
    scan_pause_event.clear()

    try:
        ser = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=1)
        time.sleep(2)
    except Exception as e:
        print(f"[SCAN] Serial error: {e}")
        scan_in_progress = False
        return

    was_streaming = streaming
    if streaming:
        streaming = False
        # Wait until both preview workers have actually stopped the cameras
        # and released their locks, otherwise capture_both_formats() will try
        # to reconfigure a still-running camera and crash the scan.
        for lock in (camera_lock_0, camera_lock_1):
            if lock.acquire(timeout=5):
                lock.release()

    for i in range(num_photos):
        # Check pause before each photo position
        while scan_pause_event.is_set():
            if scan_cancel_event.is_set():
                break
            time.sleep(0.1)

        if scan_cancel_event.is_set():
            print("[SCAN] Cancelled.")
            break

        current_scan_step = i + 1
        print(f"[SCAN] Photo {current_scan_step}/{num_photos} — rotating {steps_per_photo} × 5.625°")

        # Rotate: send steps_per_photo STEP commands, wait for each DONE
        for _ in range(steps_per_photo):
            if scan_cancel_event.is_set():
                break
            if not _wait_for_done(ser):
                ser.close()
                scan_in_progress = False
                return

        if scan_cancel_event.is_set():
            print("[SCAN] Cancelled mid-rotation.")
            break

        try:
            capture_both_formats(current_scan_folder, zoom_levels)
        except Exception as e:
            print(f"[SCAN] Capture failed at photo {current_scan_step}: {e}")

    ser.close()
    scan_in_progress = False
    scan_paused = False

    if not scan_cancel_event.is_set():
        scan_complete = True
        print("[SCAN] Complete.")

    current_scan_step = 0

    if was_streaming:
        streaming = True
        Thread(target=preview_worker, args=(1,), daemon=True).start()
        time.sleep(0.5)
        Thread(target=preview_worker, args=(0,), daemon=True).start()

# ── Folder ─────────────────────────────────────────────────────────────────
def get_next_scan_folder():
    i = 1
    while True:
        folder = base_path / f"Scan{i:03d}"
        if not folder.exists():
            folder.mkdir(parents=True, exist_ok=True)
            return folder
        i += 1

@app.route("/new_folder")
def new_folder():
    global current_scan_folder, scan_complete
    current_scan_folder = get_next_scan_folder()
    scan_complete = False
    return "", 204

def find_latest_scan_folder():
    if not base_path.exists():
        base_path.mkdir(parents=True, exist_ok=True)
    folder = base_path / "Scan001"
    max_num = 0
    for f in base_path.iterdir() if base_path.exists() else []:
        if f.is_dir() and f.name.startswith("Scan"):
            try:
                num = int(f.name[4:])
                if num > max_num:
                    max_num = num
                    folder = f
            except ValueError:
                continue
    folder.mkdir(parents=True, exist_ok=True)
    return folder

current_scan_folder = find_latest_scan_folder()

# ── Download ZIP ───────────────────────────────────────────────────────────
@app.route("/download_scan_zip")
def download_scan_zip():
    folder = current_scan_folder
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as zf:
        for f in sorted(folder.iterdir()):
            if f.is_file():
                zf.write(f, f.name)
    buf.seek(0)
    return send_file(buf, mimetype="application/zip", as_attachment=True,
                     download_name=f"{folder.name}.zip")

# ── Settings ───────────────────────────────────────────────────────────────
@app.route("/settings")
def settings():
    return render_template("settings.html",
        settings=app_settings,
        detail_levels=DETAIL_LEVELS)

@app.route("/save_settings", methods=["POST"])
def save_settings():
    global total_scan_steps
    app_settings["SAVE_JPG"] = "SAVE_JPG" in request.form
    app_settings["SAVE_DNG"] = "SAVE_DNG" in request.form
    app_settings["C_res"] = request.form.get("C_res", "4056x3040")
    app_settings["C_rotation"] = int(request.form.get("C_rotation", 90))
    app_settings["C_AwbMode"] = request.form.get("C_AwbMode", "incandescent")
    app_settings["scan_detail_level"] = int(request.form.get("scan_detail_level", 2))
    persist_settings(app_settings)
    apply_picam_settings(app_settings)
    total_scan_steps = DETAIL_LEVELS[app_settings["scan_detail_level"]]["steps"]
    return redirect(url_for("index"))

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001)
