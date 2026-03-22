from flask import Flask, render_template, request, redirect, url_for, g
import sqlite3
from datetime import date, timedelta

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

app = Flask(__name__)
DATABASE = "db.sqlite"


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
# DB 初期化
# --------------------
def init_db():
    db = get_db()
    db.executescript("""
    CREATE TABLE IF NOT EXISTS settings (
        id INTEGER PRIMARY KEY,
        record_mode TEXT
    );

    CREATE TABLE IF NOT EXISTS workout_log (
        id INTEGER PRIMARY KEY,
        log_date TEXT,
        exercise TEXT,
        intensity INTEGER,
        reps INTEGER,
        sets INTEGER,
        weight REAL
    );
    """)

    cur = db.execute("SELECT COUNT(*) FROM settings")
    if cur.fetchone()[0] == 0:
        db.execute("INSERT INTO settings (record_mode) VALUES ('simple')")
    db.commit()


@app.before_request
def before_request():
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
        mode = request.form["mode"]
        db = get_db()
        db.execute("UPDATE settings SET record_mode = ?", (mode,))
        db.commit()
        return redirect(url_for("home"))
    return render_template("mode.html")


@app.route("/")
def home():
    db = get_db()
    setting = db.execute("SELECT record_mode FROM settings").fetchone()

    # 日替わりメッセージ
    today = date.today().toordinal()
    message = MOTIVATION_WORDS[today % len(MOTIVATION_WORDS)]

    # 連続記録日数を計算
    rows = db.execute("""
        SELECT DISTINCT log_date
        FROM workout_log
        ORDER BY log_date DESC
    """).fetchall()

    streak = 0
    current_day = date.today()

    for row in rows:
        log_day = date.fromisoformat(row["log_date"])
        if log_day == current_day:
            streak += 1
            current_day -= timedelta(days=1)
        else:
            break

    return render_template(
        "home.html",
        mode=setting["record_mode"],
        message=message,
        streak=streak
    )

@app.route("/log/detail", methods=["GET", "POST"])
def log_detail():
    exercise = request.args.get("exercise")
    intensity = int(request.args.get("intensity"))

    if request.method == "POST":
        reps = request.form.get("reps") or None
        sets = request.form.get("sets") or None
        weight = request.form.get("weight") or None

        db = get_db()
        db.execute("""
            INSERT INTO workout_log
            (log_date, exercise, intensity, reps, sets, weight)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            date.today().isoformat(),
            exercise,
            intensity,
            reps,
            sets,
            weight
        ))
        db.commit()

        return redirect(
            url_for(
                "log_complete",
                exercise=exercise,
                intensity=intensity
            )
        )

    return render_template(
        "log_detail.html",
        exercise=exercise,
        intensity=intensity
    )

@app.route("/log/exercise", methods=["GET", "POST"])
def log_exercise():
    if request.method == "POST":
        exercise = request.form["exercise"]
        return redirect(url_for("log_intensity", exercise=exercise))
    return render_template("log_exercise.html")


@app.route("/log/intensity", methods=["GET", "POST"])
def log_intensity():
    exercise = request.args.get("exercise")

    if request.method == "POST":
        intensity = int(request.form["intensity"])
        db = get_db()

        # ① 設定を取得
        setting = db.execute(
            "SELECT record_mode FROM settings"
        ).fetchone()

        # ② 記録モードで分岐
        if setting["record_mode"] == "detailed":
            # 詳細モード → 詳細入力へ
            return redirect(
                url_for(
                    "log_detail",
                    exercise=exercise,
                    intensity=intensity
                )
            )
        else:
            # ゆるく → そのまま保存して完了
            db.execute(
                "INSERT INTO workout_log (log_date, exercise, intensity) VALUES (?, ?, ?)",
                (date.today().isoformat(), exercise, intensity)
            )
            db.commit()

            return redirect(
                url_for(
                    "log_complete",
                    exercise=exercise,
                    intensity=intensity
                )
            )

    return render_template("log_intensity.html", exercise=exercise)

@app.route("/log/complete")
def log_complete():
    exercise = request.args.get("exercise")
    intensity = int(request.args.get("intensity"))

    messages = {
        1: "今日は体をいたわる、やさしい運動でした。",
        2: "ちょうどいいペースで体を動かせましたね。",
        3: "しっかり体を動かしました。よくがんばりました。"
    }

    return render_template(
        "log_complete.html",
        exercise=exercise,
        message=messages[intensity]
    )


@app.route("/settings", methods=["GET", "POST"])
def settings():
    db = get_db()
    if request.method == "POST":
        mode = request.form["mode"]
        db.execute("UPDATE settings SET record_mode = ?", (mode,))
        db.commit()
        return redirect(url_for("home"))
    setting = db.execute("SELECT record_mode FROM settings").fetchone()
    return render_template("settings.html", mode=setting["record_mode"])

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

    # 日付ごとにまとめる
    logs_by_date = {}
    for row in rows:
        date_key = row["log_date"]
        logs_by_date.setdefault(date_key, []).append(row)

    return render_template(
        "history.html",
        logs_by_date=logs_by_date,
        intensity_map=intensity_map
    )
if __name__ == "__main__":
    app.run()