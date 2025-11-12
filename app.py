from flask import Flask, render_template, request, jsonify
import sqlite3
import re
import datetime

app = Flask(__name__)

# --- Database init ---
def init_db():
    conn = sqlite3.connect('chatbot.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS bookings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT,
                    phone TEXT,
                    service TEXT,
                    sub_service TEXT,
                    time TEXT,
                    price TEXT
                )''')
    conn.commit()
    conn.close()

init_db()

def save_booking(name, phone, service, sub_service, time, price):
    conn = sqlite3.connect('chatbot.db')
    c = conn.cursor()
    c.execute("INSERT INTO bookings (name, phone, service, sub_service, time, price) VALUES (?, ?, ?, ?, ?, ?)",
              (name, phone, service, sub_service, time, price))
    conn.commit()
    conn.close()

# --- Service catalog ---
service_options = {
    "cắt tóc": {
        "Cắt cơ bản": "200.000đ",
        "Cắt + gội + massage": "300.000đ",
        "Cắt tạo kiểu cao cấp": "400.000đ"
    },
    "uốn tóc": {
        "Uốn lạnh": "500.000đ",
        "Uốn nóng": "700.000đ",
        "Uốn setting": "900.000đ"
    },
    "nhuộm tóc": {
        "Nhuộm thường": "400.000đ",
        "Nhuộm highlight": "600.000đ",
        "Nhuộm phủ bạc": "450.000đ"
    }
}

# --- In-memory session store ---
user_sessions = {}

def normalize_text(s):
    return re.sub(r'\s+', ' ', s.strip().lower())

# ✅ Hàm chuyển đổi ngôn ngữ tự nhiên sang thời gian thực tế
def parse_time_expression(text):
    now = datetime.datetime.now()
    text = text.lower().strip()

    # --- Bước 1: Tách giờ ---
    hour_match = re.search(r'(\d{1,2})h', text)
    hour = int(hour_match.group(1)) if hour_match else 9  # mặc định 9h nếu không có

    # --- Bước 2: Xác định ngày ---
    if "mai" in text:
        target_day = now + datetime.timedelta(days=1)
    elif "mốt" in text:
        target_day = now + datetime.timedelta(days=2)
    elif "hôm nay" in text:
        target_day = now
    else:
        # Tự động dò thứ (thứ hai, ba, tư...)
        days_map = {
            "thứ hai": 0, "thứ 2": 0,
            "thứ ba": 1, "thứ 3": 1,
            "thứ tư": 2, "thứ 4": 2,
            "thứ năm": 3, "thứ 5": 3,
            "thứ sáu": 4, "thứ 6": 4,
            "thứ bảy": 5, "thứ 7": 5,
            "chủ nhật": 6
        }
        today_weekday = now.weekday()
        target_day = now
        for key, val in days_map.items():
            if key in text:
                days_ahead = (val - today_weekday + 7) % 7
                if days_ahead == 0:
                    days_ahead = 7
                target_day = now + datetime.timedelta(days=days_ahead)
                break

    # --- Bước 3: Gộp giờ + ngày ---
    result_dt = target_day.replace(hour=hour, minute=0, second=0, microsecond=0)
    formatted = result_dt.strftime("%H:%M - %d/%m/%Y")
    return formatted


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/get", methods=["POST"])
def chatbot_response():
    payload = request.get_json() or {}
    user_msg = normalize_text(payload.get("message", ""))
    user_id = "default_user"

    if user_id not in user_sessions:
        user_sessions[user_id] = {"step": 0, "data": {}}

    session = user_sessions[user_id]
    step = session["step"]
    data = session["data"]

    def send(resp_text, options=None):
        return jsonify({"response": resp_text, "options": options or []})

    if step == 0:
        session["step"] = 1
        opts = list(service_options.keys())
        msg = "Xin chào! Bạn muốn sử dụng dịch vụ nào? Vui lòng chọn hoặc gõ tên dịch vụ."
        return send(msg, opts)

    if step == 1:
        chosen_service = None
        for svc in service_options:
            if svc in user_msg:
                chosen_service = svc
                break
        if not chosen_service:
            return send("Xin chào, salon hiện có: " + ", ".join(service_options.keys()) + ". Bạn chọn dịch vụ nào?", list(service_options.keys()))
        data["service"] = chosen_service
        session["step"] = 2
        subs = list(service_options[chosen_service].keys())
        msg = f"Bạn chọn **{chosen_service}**. Mời chọn gói dịch vụ:"
        return send(msg, subs)

    if step == 2:
        subs = service_options.get(data.get("service"), {})
        chosen_sub = None
        for k in subs:
            if k.lower() in user_msg:
                chosen_sub = k
                break
        if not chosen_sub:
            return send("Vui lòng chọn đúng tên gói dịch vụ (nhấn nút gợi ý hoặc gõ chính xác).", list(subs.keys()))
        data["sub_service"] = chosen_sub
        data["price"] = subs[chosen_sub]
        session["step"] = 3
        return send(f"Bạn chọn **{chosen_sub}** (Giá {data['price']}). Mời nhập thời gian muốn đến (ví dụ: 15h ngày mai).")

    if step == 3:
        if not user_msg:
            return send("Vui lòng nhập thời gian bạn muốn (ví dụ: 15h ngày mai).")
        # ✅ Chuyển '15h ngày mai' → thời gian thực tế
        data["time"] = parse_time_expression(user_msg)
        session["step"] = 4
        return send(f"Đã ghi nhận thời gian: {data['time']}. Cho mình xin tên của bạn nhé?")

    if step == 4:
        if not user_msg:
            return send("Vui lòng nhập tên của bạn.")
        data["name"] = payload.get("message", "").strip().title()
        session["step"] = 5
        return send("Cảm ơn! Cho mình xin số điện thoại để hoàn tất nhé?")

    if step == 5:
        phone_raw = payload.get("message", "").strip()
        if not phone_raw:
            return send("Vui lòng nhập số điện thoại.")
        data["phone"] = phone_raw
        summary = (
            f"Vui lòng xác nhận thông tin:\n"
            f"👤 Tên: {data['name']}\n"
            f"📞 SĐT: {data['phone']}\n"
            f"💇 Dịch vụ: {data['service']} - {data['sub_service']}\n"
            f"🕒 Thời gian: {data['time']}\n"
            f"💰 Giá: {data['price']}\n\n"
            f"Bạn có muốn xác nhận đặt lịch không?"
        )
        session["step"] = 6
        return send(summary, ["Xác nhận", "Hủy"])

    if step == 6:
        if any(keyword in user_msg for keyword in ["xác nhận", "có", "ok", "đồng ý", "yes"]):
            save_booking(data["name"], data["phone"], data["service"], data["sub_service"], data["time"], data["price"])
            resp = (
                f"✅ Đặt lịch thành công!\n"
                f"Xin cảm ơn {data['name']} — chúng tôi đã lưu lịch: {data['service']} - {data['sub_service']} vào {data['time']}. "
                f"Hẹn bạn tại salon! 💛"
            )
            user_sessions[user_id] = {"step": 0, "data": {}}
            return send(resp, [])
        else:
            user_sessions[user_id] = {"step": 0, "data": {}}
            return send("❌ Đã huỷ đặt lịch. Bạn có thể gõ 'bắt đầu' để đặt lịch mới.", [])

    return send("Mình chưa hiểu. Gõ 'bắt đầu' để bắt đầu đặt lịch nhé!", list(service_options.keys()))


# --- Lịch sử đặt lịch ---
@app.route("/history", methods=["GET"])
def get_history():
    conn = sqlite3.connect('chatbot.db')
    c = conn.cursor()
    c.execute("SELECT id, name, phone, service, sub_service, time, price FROM bookings ORDER BY id DESC")
    rows = c.fetchall()
    conn.close()

    bookings = []
    for r in rows:
        bookings.append({
            "id": r[0],
            "name": r[1],
            "phone": r[2],
            "service": r[3],
            "sub_service": r[4],
            "time": r[5],
            "price": r[6]
        })
    return jsonify(bookings)


@app.route("/api/history", methods=["GET"])
def api_history():
    conn = sqlite3.connect('chatbot.db')
    c = conn.cursor()
    c.execute("SELECT name, service, sub_service, time FROM bookings ORDER BY id DESC LIMIT 20")
    rows = c.fetchall()
    conn.close()

    now = datetime.datetime.now().strftime("%H:%M:%S %d/%m/%Y")
    return jsonify({
        "current_time": now,
        "bookings": [
            {"name": r[0], "service": r[1], "sub_service": r[2], "time": r[3]} for r in rows
        ]
    })


if __name__ == "__main__":
    app.run(debug=True)
