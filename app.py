from flask import Flask, render_template, request, redirect, url_for, g, session
import sqlite3
from datetime import date, timedelta

app = Flask(__name__)
app.secret_key = "replace-this-with-a-secure-random-key"

DATABASE = "db.sqlite"

MOTIVATION_WORDS = [
    "今日は、体を大切にできた日。",
    "少しでも動いた自分を、ちゃんと認めて。",
    "できたことに目を向けていこう。",
    "今日の一歩は、ちゃんと意味がある。",
    "完璧じゃなくていい日。",
    "体と向き合えた、それだけで十分。",
    "今日のあなた、ちゃんとえらい。",
    "続けようとしている気持ちが、すでにすごい。",
    "今日は今日のペースで。",
    "「やった」という事実が、いちばん大事。"
]

# --------------------
# DB 接続
# --------------------
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(error):
    db = g.pop("db", None)
    if db:
        db.close()


# --------------------
# DB 初期化（起動時のみ）
# --------------------
def init_db():
    db = get_db()
    db.executescript("""
    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT
    );

    CREATE TABLE IF NOT EXISTS workout_log (
        id INTEGER PRIMARY KEY,
        log_date DATE NOT NULL,
        exercise TEXT NOT NULL,
        intensity INTEGER NOT NULL,
        reps INTEGER,
        sets INTEGER,
        weight REAL
    );

    CREATE INDEX IF NOT EXISTS idx_log_date ON workout_log(log_date);
    """)

    db.execute("""
    INSERT INTO settings (key, value)
    VALUES ('record_mode', 'simple')
    ON CONFLICT(key) DO NOTHING
    """)

    db.commit()


# --------------------
# ヘルパー
# --------------------
def get_setting(key):
    db = get_db()
    row = db.execute(
        "SELECT value FROM settings WHERE key = ?", (key,)
    ).fetchone()
    return row["value"] if row else None


def set_setting(key, value):
    db = get_db()
    db.execute(
        "INSERT INTO settings (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value)
    )
    db.commit()


def calculate_streak(rows):
    streak = 0
    current_day = date.today()

    if not rows:
        return 0

    first_day = date.fromisoformat(rows[0]["log_date"])

    # 今日ログがなければ昨日からスタート
    if first_day != current_day:
        current_day -= timedelta(days=1)

    for row in rows:
        log_day = date.fromisoformat(row["log_date"])
        if log_day == current_day:
            streak += 1
            current_day -= timedelta(days=1)
        else:
            break

    return streak


def get_streak_message(streak):
    if streak == 0:
        return "また今日からゆっくり始めましょう。"
    elif streak < 3:
        return "いい流れ、続いています。"
    elif streak < 7:
        return "習慣になりつつありますね。"
    else:
        return "もう立派な習慣です。"


# --------------------
# 起動時初期化
# --------------------
with app.app_context():
    init_db()


# --------------------
# ルーティング
# --------------------

@app.route("/onboarding")
def onboarding():
    return render_template("onboarding.html")


@app.route("/onboarding/mode", methods=["GET", "POST"])
def mode():
    if request.method == "POST":
        mode = request.form.get("mode")
        if mode not in ["simple", "detailed"]:
            return "Invalid mode", 400

        set_setting("record_mode", mode)
        return redirect(url_for("home"))

    return render_template("mode.html")


@app.route("/")
def home():
    db = get_db()

    mode = get_setting("record_mode")

    # 日替わりメッセージ
    today = date.today().toordinal()
    daily_message = MOTIVATION_WORDS[today % len(MOTIVATION_WORDS)]

    # streak取得
    rows = db.execute("""
        SELECT DISTINCT log_date
        FROM workout_log
        ORDER BY log_date DESC
    """).fetchall()

    streak = calculate_streak(rows)
    streak_message = get_streak_message(streak)

    return render_template(
        "home.html",
        mode=mode,
        message=daily_message,
        streak=streak,
        streak_message=streak_message
    )


# --------------------
# ログ記録（セッション管理）
# --------------------

@app.route("/log/exercise", methods=["GET", "POST"])
def log_exercise():
    if request.method == "POST":
        exercise = request.form.get("exercise")
        if not exercise:
            return "Invalid exercise", 400

        session["exercise"] = exercise
        return redirect(url_for("log_intensity"))

    return render_template("log_exercise.html")


@app.route("/log/intensity", methods=["GET", "POST"])
def log_intensity():
    if "exercise" not in session:
        return redirect(url_for("log_exercise"))

    if request.method == "POST":
        intensity = request.form.get("intensity", type=int)

        if intensity not in [1, 2, 3]:
            return "Invalid intensity", 400

        session["intensity"] = intensity

        mode = get_setting("record_mode")

        if mode == "detailed":
            return redirect(url_for("log_detail"))
        else:
            db = get_db()
            db.execute(
                "INSERT INTO workout_log (log_date, exercise, intensity) VALUES (?, ?, ?)",
                (
                    date.today().isoformat(),
                    session["exercise"],
                    intensity
                )
            )
            db.commit()

            return redirect(url_for("log_complete"))

    return render_template("log_intensity.html", exercise=session["exercise"])


@app.route("/log/detail", methods=["GET", "POST"])
def log_detail():
    if "exercise" not in session or "intensity" not in session:
        return redirect(url_for("log_exercise"))

    if request.method == "POST":
        reps = request.form.get("reps", type=int)
        sets = request.form.get("sets", type=int)
        weight = request.form.get("weight", type=float)

        db = get_db()
        db.execute("""
            INSERT INTO workout_log
            (log_date, exercise, intensity, reps, sets, weight)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            date.today().isoformat(),
            session["exercise"],
            session["intensity"],
            reps,
            sets,
            weight
        ))
        db.commit()

        return redirect(url_for("log_complete"))

    return render_template(
        "log_detail.html",
        exercise=session["exercise"],
        intensity=session["intensity"]
    )


@app.route("/log/complete")
def log_complete():
    intensity = session.get("intensity")

    messages = {
        1: "今日は体をいたわる、やさしい運動でした。",
        2: "ちょうどいいペースで体を動かせましたね。",
        3: "しっかり体を動かしました。よくがんばりました。"
    }

    # セッション掃除
    session.pop("exercise", None)
    session.pop("intensity", None)

    return render_template(
        "log_complete.html",
        message=messages.get(intensity, "お疲れさまでした！")
    )


# --------------------
# 設定
# --------------------

@app.route("/settings", methods=["GET", "POST"])
def settings():
    if request.method == "POST":
        mode = request.form.get("mode")
        if mode not in ["simple", "detailed"]:
            return "Invalid mode", 400

        set_setting("record_mode", mode)
        return redirect(url_for("home"))

    mode = get_setting("record_mode")
    return render_template("settings.html", mode=mode)


# --------------------
# 履歴
# --------------------

@app.route("/history")
def history():
    db = get_db()

    rows = db.execute("""
        SELECT log_date, exercise, intensity, reps, sets, weight
        FROM workout_log
        ORDER BY log_date DESC, id DESC
    """).fetchall()

    intensity_map = {
        1: "ゆるい",
        2: "ふつう",
        3: "きつめ"
    }

    logs_by_date = {}
    for row in rows:
        logs_by_date.setdefault(row["log_date"], []).append(row)

    return render_template(
        "history.html",
        logs_by_date=logs_by_date,
        intensity_map=intensity_map
    )


# --------------------
# 起動
# --------------------
if __name__ == "__main__":
    app.run(debug=True)