from flask import (
    Flask, render_template, request, redirect,
    url_for, flash, session, make_response
)
import sqlite3
import os
import csv
from io import StringIO
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)

app.secret_key = os.environ.get(
    "ORGANCONNECT_SECRET",
    "development-secret-change-before-deployment"
)

DEBUG_MODE = os.environ.get("ORGANCONNECT_DEBUG", "0") == "1"

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
)

DATABASE = os.path.join(app.root_path, "organconnect.db")

ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = os.environ.get(
    "ORGANCONNECT_ADMIN_PASSWORD",
    "ChangeThisAdminPassword!"
)


# DATABASE

def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def create_table():
    conn = get_db()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS interests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            age INTEGER NOT NULL,
            email TEXT NOT NULL,
            phone TEXT NOT NULL,
            city TEXT NOT NULL
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            message TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS contact_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            message TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS hospitals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            city TEXT NOT NULL,
            address TEXT NOT NULL,
            phone TEXT,
            website TEXT,
            notes TEXT
        )
    """)

    conn.commit()
    conn.close()


create_table()


# COMMON

@app.context_processor
def inject_language():
    return {"current_language": session.get("language", "en")}


def user_required():
    return "user_id" in session


def admin_required():
    return bool(session.get("admin_logged_in"))


def msg(english, kannada):
    return kannada if session.get("language", "en") == "kn" else english


# LANGUAGE

@app.route("/set-language", methods=["POST"])
def set_language():
    language = request.form.get("language", "en")
    if language in ("kn", "en"):
        session["language"] = language
    return redirect(request.referrer or url_for("home"))


# HOME

@app.route("/")
@app.route("/home")
def home():
    return render_template("index.html")


# REGISTER

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not name or not email or len(password) < 8:
            flash(msg(
                "Enter your name, email and a password of at least 8 characters.",
                "ನಿಮ್ಮ ಹೆಸರು, ಇಮೇಲ್ ಮತ್ತು ಕನಿಷ್ಠ 8 ಅಕ್ಷರಗಳ ಪಾಸ್‌ವರ್ಡ್ ನಮೂದಿಸಿ."
            ))
            return redirect(url_for("register"))

        conn = get_db()
        try:
            conn.execute(
                "INSERT INTO users (name,email,password) VALUES (?,?,?)",
                (name, email, generate_password_hash(password))
            )
            conn.commit()
            flash(msg(
                "Account created successfully!",
                "ಖಾತೆಯನ್ನು ಯಶಸ್ವಿಯಾಗಿ ರಚಿಸಲಾಗಿದೆ!"
            ))
            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            flash(msg(
                "Email already registered!",
                "ಈ ಇಮೇಲ್ ಈಗಾಗಲೇ ನೋಂದಾಯಿಸಲಾಗಿದೆ!"
            ))
        finally:
            conn.close()

    return render_template("register.html")


# LOGIN

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        conn = get_db()
        user = conn.execute(
            "SELECT * FROM users WHERE email=?",
            (email,)
        ).fetchone()
        conn.close()

        if user and check_password_hash(user["password"], password):
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            return redirect(url_for("dashboard"))

        flash(msg(
            "Invalid email or password!",
            "ತಪ್ಪಾದ ಇಮೇಲ್ ಅಥವಾ ಪಾಸ್‌ವರ್ಡ್!"
        ))

    return render_template("login.html")


# DASHBOARD

@app.route("/dashboard")
def dashboard():
    if not user_required():
        return redirect(url_for("login"))
    return render_template("dashboard.html", name=session.get("user_name", ""))


# PROFILE

@app.route("/profile")
def profile():
    if not user_required():
        return redirect(url_for("login"))

    conn = get_db()
    user = conn.execute(
        "SELECT id,name,email FROM users WHERE id=?",
        (session["user_id"],)
    ).fetchone()
    conn.close()
    return render_template("profile.html", user=user)


# ABOUT

@app.route("/about")
def about():
    return render_template("about.html")


# ORGAN DONATION INTEREST

@app.route("/interest", methods=["GET", "POST"])
def interest():
    if not user_required():
        return redirect(url_for("login"))

    if request.method == "POST":
        try:
            age = int(request.form.get("age", "0"))
        except ValueError:
            age = 0

        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        phone = request.form.get("phone", "").strip()
        city = request.form.get("city", "").strip()

        if age < 18 or age > 120 or not all([name, email, phone, city]):
            flash(msg(
                "Please enter valid details. This awareness-interest form is for adults aged 18+.",
                "ದಯವಿಟ್ಟು ಸರಿಯಾದ ವಿವರಗಳನ್ನು ನಮೂದಿಸಿ. ಈ ಜಾಗೃತಿ ಆಸಕ್ತಿ ಫಾರ್ಮ್ 18 ವರ್ಷ ಮೇಲ್ಪಟ್ಟ ವಯಸ್ಕರಿಗಾಗಿ ಮಾತ್ರ."
            ))
            return redirect(url_for("interest"))

        conn = get_db()
        conn.execute(
            """INSERT INTO interests
            (name,age,email,phone,city) VALUES (?,?,?,?,?)""",
            (name, age, email, phone, city)
        )
        conn.commit()
        conn.close()
        return render_template("success.html")

    return render_template("interest.html")


# FEEDBACK

@app.route("/feedback", methods=["GET", "POST"])
def feedback():
    if not user_required():
        return redirect(url_for("login"))

    if request.method == "POST":
        message = request.form.get("message", "").strip()
        if not message:
            flash(msg(
                "Please enter your feedback.",
                "ದಯವಿಟ್ಟು ನಿಮ್ಮ ಅಭಿಪ್ರಾಯವನ್ನು ನಮೂದಿಸಿ."
            ))
            return redirect(url_for("feedback"))

        conn = get_db()
        user = conn.execute(
            "SELECT name,email FROM users WHERE id=?",
            (session["user_id"],)
        ).fetchone()

        if user:
            conn.execute(
                """INSERT INTO feedback
                (user_id,name,email,message) VALUES (?,?,?,?)""",
                (session["user_id"], user["name"], user["email"], message)
            )
            conn.commit()
        conn.close()

        flash(msg(
            "Thank you for your feedback!",
            "ನಿಮ್ಮ ಅಭಿಪ್ರಾಯಕ್ಕಾಗಿ ಧನ್ಯವಾದಗಳು!"
        ))
        return redirect(url_for("dashboard"))

    return render_template("feedback.html")


# FAQ DATA

FAQS_EN = [
    ("What is organ donation?",
     "Organ donation is the act of giving permission for organs or tissues to be considered for transplantation after appropriate medical and legal checks."),
    ("Can anyone become a donor?",
     "Eligibility depends on medical assessment, age, organ or tissue, and applicable rules. A qualified transplant team determines suitability."),
    ("Does this website register legal donor consent?",
     "No. OrganConnect is an educational awareness project. This form does not create legal consent or official donor registration."),
    ("Can living people donate organs?",
     "Some living donations may be possible under strict medical, ethical and legal safeguards. Speak with an authorised transplant hospital for accurate guidance."),
    ("Where can I get official information in India?",
     "Use official Government of India health resources and authorised transplant networks. Confirm current processes with an authorised transplant centre."),
    ("Can a person donate more than one organ?",
     "Depending on the medical situation and applicable rules, more than one organ or tissue may be considered for donation. An authorised medical team makes the assessment."),
    ("How can I avoid organ donation scams?",
     "Use authorised hospitals and official health information. Never trust unofficial brokers or anyone promising to buy or sell organs.")
]

FAQS_KN = [
    ("ಅಂಗಾಂಗ ದಾನ ಎಂದರೇನು?",
     "ಅಂಗಾಂಗ ದಾನ ಎಂದರೆ ವೈದ್ಯಕೀಯ ಮತ್ತು ಕಾನೂನು ಪರಿಶೀಲನೆಗಳ ನಂತರ ಕಸಿ ಮಾಡಲು ಅಂಗಾಂಗ ಅಥವಾ ಅಂಗಾಂಶಗಳನ್ನು ದಾನ ಮಾಡಲು ಒಪ್ಪಿಗೆ ನೀಡುವ ಪ್ರಕ್ರಿಯೆ."),
    ("ಯಾರಾದರೂ ಅಂಗಾಂಗ ದಾನ ಮಾಡಬಹುದೇ?",
     "ಅಂಗಾಂಗ ದಾನಕ್ಕೆ ಅರ್ಹತೆಯು ವೈದ್ಯಕೀಯ ಪರೀಕ್ಷೆ, ವಯಸ್ಸು, ಅಂಗಾಂಗದ ಪ್ರಕಾರ ಮತ್ತು ಅನ್ವಯಿಸುವ ನಿಯಮಗಳನ್ನು ಅವಲಂಬಿಸಿರುತ್ತದೆ. ಅರ್ಹ ವೈದ್ಯಕೀಯ ತಂಡ ಸೂಕ್ತತೆಯನ್ನು ನಿರ್ಧರಿಸುತ್ತದೆ."),
    ("ಈ ವೆಬ್‌ಸೈಟ್ ಕಾನೂನುಬದ್ಧ ದಾನ ಒಪ್ಪಿಗೆಯನ್ನು ನೋಂದಾಯಿಸುತ್ತದೆಯೇ?",
     "ಇಲ್ಲ. OrganConnect ಒಂದು ಶೈಕ್ಷಣಿಕ ಜಾಗೃತಿ ಯೋಜನೆಯಾಗಿದೆ. ಈ ಫಾರ್ಮ್ ಅಧಿಕೃತ ದಾನ ನೋಂದಣಿ ಅಥವಾ ಕಾನೂನುಬದ್ಧ ಒಪ್ಪಿಗೆಯಾಗುವುದಿಲ್ಲ."),
    ("ಜೀವಂತವಾಗಿರುವಾಗ ಅಂಗಾಂಗ ದಾನ ಮಾಡಬಹುದೇ?",
     "ಕೆಲವು ಜೀವಂತ ಅಂಗಾಂಗ ದಾನಗಳು ಕಟ್ಟುನಿಟ್ಟಾದ ವೈದ್ಯಕೀಯ, ನೈತಿಕ ಮತ್ತು ಕಾನೂನು ನಿಯಮಗಳ ಅಡಿಯಲ್ಲಿ ಸಾಧ್ಯವಿರಬಹುದು. ಅಧಿಕೃತ ಕಸಿ ಆಸ್ಪತ್ರೆಯಿಂದ ಮಾಹಿತಿ ಪಡೆಯಿರಿ."),
    ("ಭಾರತದಲ್ಲಿ ಅಧಿಕೃತ ಮಾಹಿತಿ ಎಲ್ಲಿ ಪಡೆಯಬಹುದು?",
     "ಭಾರತ ಸರ್ಕಾರದ ಅಧಿಕೃತ ಆರೋಗ್ಯ ಸಂಪನ್ಮೂಲಗಳು ಮತ್ತು ಅಧಿಕೃತ ಅಂಗಾಂಗ ಕಸಿ ಜಾಲಗಳಿಂದ ಮಾಹಿತಿ ಪಡೆಯಿರಿ. ಅಧಿಕೃತ ಕಸಿ ಕೇಂದ್ರದಲ್ಲಿ ಪ್ರಸ್ತುತ ಪ್ರಕ್ರಿಯೆಗಳನ್ನು ಖಚಿತಪಡಿಸಿಕೊಳ್ಳಿ."),
    ("ಒಬ್ಬ ವ್ಯಕ್ತಿ ಒಂದಕ್ಕಿಂತ ಹೆಚ್ಚು ಅಂಗಾಂಗಗಳನ್ನು ದಾನ ಮಾಡಬಹುದೇ?",
     "ವೈದ್ಯಕೀಯ ಪರಿಸ್ಥಿತಿ ಮತ್ತು ಅನ್ವಯಿಸುವ ನಿಯಮಗಳನ್ನು ಅವಲಂಬಿಸಿ ಒಂದಕ್ಕಿಂತ ಹೆಚ್ಚು ಅಂಗಾಂಗ ಅಥವಾ ಅಂಗಾಂಶಗಳನ್ನು ದಾನಕ್ಕೆ ಪರಿಗಣಿಸಬಹುದು. ಅಧಿಕೃತ ವೈದ್ಯಕೀಯ ತಂಡ ಇದನ್ನು ನಿರ್ಧರಿಸುತ್ತದೆ."),
    ("ಅಂಗಾಂಗ ದಾನದ ಹೆಸರಿನಲ್ಲಿ ನಡೆಯುವ ವಂಚನೆಗಳಿಂದ ಹೇಗೆ ಎಚ್ಚರವಾಗಿರಬೇಕು?",
     "ಅಧಿಕೃತ ಆಸ್ಪತ್ರೆಗಳು ಮತ್ತು ಸರ್ಕಾರಿ ಆರೋಗ್ಯ ಮಾಹಿತಿಯನ್ನೇ ನಂಬಿ. ಅಂಗಾಂಗಗಳನ್ನು ಖರೀದಿಸುವ ಅಥವಾ ಮಾರಾಟ ಮಾಡುವ ಭರವಸೆ ನೀಡುವ ಅನಧಿಕೃತ ವ್ಯಕ್ತಿಗಳನ್ನು ನಂಬಬೇಡಿ.")
]


# FAQ PAGE

@app.route("/faq")
def faq():
    faqs = FAQS_KN if session.get("language", "en") == "kn" else FAQS_EN
    return render_template("faq.html", faqs=faqs)


# ARTICLES DATA

ARTICLES_EN = [
    {
        "title": "Understanding Organ Donation",
        "category": "Awareness",
        "body": "Organ donation may help people with certain organ failures. Donation and transplantation require careful medical evaluation, consent, ethical safeguards and legal procedures. Not every person or organ is suitable. OrganConnect shares general awareness information only."
    },
    {
        "title": "Consent, Safety and Trust",
        "category": "Safety",
        "body": "Donation decisions should be voluntary and informed. Families and individuals should seek clear information from authorised health professionals and official government sources. Never rely on social-media claims or unofficial brokers."
    },
    {
        "title": "How to Find Reliable Information",
        "category": "Guidance",
        "body": "Check whether information comes from a government health department, an authorised transplant network or a recognised hospital. Confirm contact details directly. Be cautious of anyone asking for money in exchange for organs or transplant access."
    }
]

ARTICLES_KN = [
    {
        "title": "ಅಂಗಾಂಗ ದಾನವನ್ನು ತಿಳಿದುಕೊಳ್ಳಿ",
        "category": "ಜಾಗೃತಿ",
        "body": "ಕೆಲವು ಅಂಗಾಂಗ ವೈಫಲ್ಯದಿಂದ ಬಳಲುತ್ತಿರುವ ಜನರಿಗೆ ಅಂಗಾಂಗ ದಾನ ಸಹಾಯವಾಗಬಹುದು. ದಾನ ಮತ್ತು ಅಂಗಾಂಗ ಕಸಿ ಪ್ರಕ್ರಿಯೆಗಳಿಗೆ ವೈದ್ಯಕೀಯ ಪರಿಶೀಲನೆ, ಒಪ್ಪಿಗೆ, ನೈತಿಕ ಸುರಕ್ಷತೆ ಮತ್ತು ಕಾನೂನು ಪ್ರಕ್ರಿಯೆಗಳು ಅಗತ್ಯ. ಪ್ರತಿಯೊಬ್ಬರೂ ಅಥವಾ ಪ್ರತಿಯೊಂದು ಅಂಗಾಂಗವೂ ದಾನಕ್ಕೆ ಸೂಕ್ತವಾಗಿರುವುದಿಲ್ಲ. OrganConnect ಸಾಮಾನ್ಯ ಜಾಗೃತಿ ಮಾಹಿತಿಯನ್ನು ಮಾತ್ರ ನೀಡುತ್ತದೆ."
    },
    {
        "title": "ಒಪ್ಪಿಗೆ, ಸುರಕ್ಷತೆ ಮತ್ತು ನಂಬಿಕೆ",
        "category": "ಸುರಕ್ಷತೆ",
        "body": "ಅಂಗಾಂಗ ದಾನದ ನಿರ್ಧಾರ ಸ್ವಯಂಪ್ರೇರಿತವಾಗಿಯೂ ಸರಿಯಾದ ಮಾಹಿತಿಯ ಆಧಾರದಲ್ಲಿಯೂ ಇರಬೇಕು. ಕುಟುಂಬದವರು ಮತ್ತು ವ್ಯಕ್ತಿಗಳು ಅಧಿಕೃತ ಆರೋಗ್ಯ ತಜ್ಞರು ಹಾಗೂ ಸರ್ಕಾರಿ ಮೂಲಗಳಿಂದ ಮಾಹಿತಿ ಪಡೆಯಬೇಕು. ಸಾಮಾಜಿಕ ಮಾಧ್ಯಮದ ಪರಿಶೀಲಿಸದ ಮಾಹಿತಿಯನ್ನು ಅಥವಾ ಅನಧಿಕೃತ ಮಧ್ಯವರ್ತಿಗಳನ್ನು ನಂಬಬೇಡಿ."
    },
    {
        "title": "ವಿಶ್ವಾಸಾರ್ಹ ಮಾಹಿತಿಯನ್ನು ಪಡೆಯುವುದು ಹೇಗೆ?",
        "category": "ಮಾರ್ಗದರ್ಶನ",
        "body": "ಮಾಹಿತಿಯು ಸರ್ಕಾರಿ ಆರೋಗ್ಯ ಇಲಾಖೆ, ಅಧಿಕೃತ ಅಂಗಾಂಗ ಕಸಿ ಜಾಲ ಅಥವಾ ಮಾನ್ಯತೆ ಪಡೆದ ಆಸ್ಪತ್ರೆಯಿಂದ ಬಂದಿದೆಯೇ ಎಂದು ಪರಿಶೀಲಿಸಿ. ಸಂಪರ್ಕ ವಿವರಗಳನ್ನು ನೇರವಾಗಿ ಖಚಿತಪಡಿಸಿಕೊಳ್ಳಿ. ಅಂಗಾಂಗ ಅಥವಾ ಕಸಿ ಸೌಲಭ್ಯಕ್ಕಾಗಿ ಹಣ ಕೇಳುವವರ ಬಗ್ಗೆ ಎಚ್ಚರಿಕೆಯಿಂದಿರಿ."
    }
]


# ARTICLES PAGE

@app.route("/articles")
def articles():
    article_list = ARTICLES_KN if session.get("language", "en") == "kn" else ARTICLES_EN
    return render_template("articles.html", articles=article_list)


# CHATBOT - RULE-BASED ORGAN DONATION AWARENESS

def chatbot_answer(question, language="en"):
    q = question.lower().strip()

    if not q:
        return (
            "ದಯವಿಟ್ಟು ನಿಮ್ಮ ಪ್ರಶ್ನೆಯನ್ನು ನಮೂದಿಸಿ."
            if language == "kn"
            else "Please type a question about organ donation."
        )

    # Shared topic matching supports English and Kannada terms.
    kidney_words = ["kidney", "renal", "ಮೂತ್ರಪಿಂಡ", "ಕಿಡ್ನಿ"]
    heart_words = ["heart", "ಹೃದಯ"]
    liver_words = ["liver", "ಯಕೃತ್ತು", "ಲಿವರ್"]
    lung_words = ["lung", "lungs", "ಶ್ವಾಸಕೋಶ"]
    general_words = [
        "organ donation", "organ donor", "donate organ",
        "ಅಂಗಾಂಗ ದಾನ", "ಅಂಗದಾನ", "ಅಂಗಾಂಗ"
    ]
    living_words = ["living", "alive", "while alive", "ಜೀವಂತ", "ಬದುಕಿರುವಾಗ"]
    eligibility_words = [
        "eligible", "eligibility", "age limit", "age", "who can",
        "ಅರ್ಹತೆ", "ವಯಸ್ಸು", "ಯಾರು ದಾನ"
    ]
    consent_words = [
        "consent", "legal", "register", "registration", "pledge",
        "ಒಪ್ಪಿಗೆ", "ಕಾನೂನು", "ನೋಂದಣಿ", "ಪ್ರತಿಜ್ಞೆ"
    ]
    scam_words = ["scam", "fraud", "broker", "sell organ", "buy organ", "ವಂಚನೆ", "ಮೋಸ"]
    official_words = ["official", "government", "india", "website", "ಅಧಿಕೃತ", "ಸರ್ಕಾರ", "ಭಾರತ"]
    process_words = ["how to", "how can", "process", "procedure", "steps", "ಮಾಡುವುದು ಹೇಗೆ", "ಪ್ರಕ್ರಿಯೆ"]
    cost_words = ["cost", "price", "money", "free", "ಹಣ", "ವೆಚ್ಚ", "ಬೆಲೆ"]

    def has(words):
        return any(word in q for word in words)

    if language == "kn":
        if has(kidney_words):
            return (
                "ಮೂತ್ರಪಿಂಡ ದಾನವು ಅಗತ್ಯವಿರುವ ವ್ಯಕ್ತಿಗೆ ಕಸಿ ಮಾಡಲು ಮೂತ್ರಪಿಂಡವನ್ನು ದಾನ ಮಾಡುವ ಪ್ರಕ್ರಿಯೆಯಾಗಿದೆ. "
                "ಕೆಲವು ಸಂದರ್ಭಗಳಲ್ಲಿ ಜೀವಂತ ವ್ಯಕ್ತಿಯು ಒಂದು ಮೂತ್ರಪಿಂಡವನ್ನು ದಾನ ಮಾಡಬಹುದು. ಇದಕ್ಕೆ ಮೊದಲು "
                "ಅಧಿಕೃತ ಕಸಿ ವೈದ್ಯಕೀಯ ತಂಡವು ದಾನಿಯ ಆರೋಗ್ಯ, ಸುರಕ್ಷತೆ ಮತ್ತು ಸೂಕ್ತತೆಯನ್ನು ಪರಿಶೀಲಿಸುತ್ತದೆ. "
                "ಈ ವೆಬ್‌ಸೈಟ್ ವೈದ್ಯಕೀಯ ಅರ್ಹತೆಯನ್ನು ನಿರ್ಧರಿಸುವುದಿಲ್ಲ. ಹೆಚ್ಚಿನ ಮಾಹಿತಿಗಾಗಿ ಅಧಿಕೃತ ಕಸಿ "
                "ಆಸ್ಪತ್ರೆಯನ್ನು ಸಂಪರ್ಕಿಸಿ."
            )
        if has(heart_words) or has(lung_words) or has(liver_words):
            return (
                "ಹೃದಯ, ಶ್ವಾಸಕೋಶ ಮತ್ತು ಯಕೃತ್ತಿನಂತಹ ಅಂಗಾಂಗಗಳನ್ನು ವೈದ್ಯಕೀಯ ಮತ್ತು ಕಾನೂನು ನಿಯಮಗಳ ಪ್ರಕಾರ "
                "ದಾನಕ್ಕೆ ಪರಿಗಣಿಸಬಹುದು. ಯಾವ ಅಂಗಾಂಗವನ್ನು ಯಾವ ಸಂದರ್ಭದಲ್ಲಿ ದಾನ ಮಾಡಬಹುದು ಎಂಬುದನ್ನು "
                "ಅಧಿಕೃತ ವೈದ್ಯಕೀಯ ತಂಡ ನಿರ್ಧರಿಸುತ್ತದೆ."
            )
        if has(living_words):
            return FAQS_KN[3][1]
        if has(eligibility_words):
            return FAQS_KN[1][1]
        if has(consent_words):
            return FAQS_KN[2][1]
        if has(scam_words):
            return FAQS_KN[6][1]
        if has(official_words):
            return FAQS_KN[4][1]
        if has(cost_words):
            return (
                "ಅಂಗಾಂಗಗಳನ್ನು ಖರೀದಿಸುವುದು ಅಥವಾ ಮಾರಾಟ ಮಾಡುವುದು ಕಾನೂನುಬಾಹಿರ. "
                "ಅಂಗಾಂಗ ದಾನ ಅಥವಾ ಕಸಿ ಪ್ರಕ್ರಿಯೆಯ ವೆಚ್ಚದ ಬಗ್ಗೆ ನಿಖರ ಮಾಹಿತಿಗಾಗಿ ಅಧಿಕೃತ ಆಸ್ಪತ್ರೆಯನ್ನು ಸಂಪರ್ಕಿಸಿ. "
                "ಯಾವುದೇ ಅನಧಿಕೃತ ಮಧ್ಯವರ್ತಿಗೆ ಹಣ ನೀಡಬೇಡಿ."
            )
        if has(general_words):
            return FAQS_KN[0][1]
        if has(process_words):
            return (
                "ಅಂಗಾಂಗ ದಾನದ ಬಗ್ಗೆ ತಿಳಿದುಕೊಳ್ಳಲು ಅಧಿಕೃತ ಆರೋಗ್ಯ ಮೂಲಗಳು ಅಥವಾ ಮಾನ್ಯತೆ ಪಡೆದ ಕಸಿ "
                "ಆಸ್ಪತ್ರೆಯನ್ನು ಸಂಪರ್ಕಿಸಿ. ದಾನಕ್ಕೆ ಸಂಬಂಧಿಸಿದ ಒಪ್ಪಿಗೆ ಮತ್ತು ವೈದ್ಯಕೀಯ ಪರಿಶೀಲನೆಗಳು "
                "ಅನ್ವಯಿಸುವ ನಿಯಮಗಳ ಪ್ರಕಾರ ನಡೆಯುತ್ತವೆ. OrganConnect ಅಧಿಕೃತ ನೋಂದಣಿ ಕೇಂದ್ರವಲ್ಲ."
            )
        return (
            "ನಾನು ಅಂಗಾಂಗ ದಾನದ ಬಗ್ಗೆ ಸಾಮಾನ್ಯ ಜಾಗೃತಿ ಮಾಹಿತಿಯನ್ನು ನೀಡಬಲ್ಲೆ. "
            "ಮೂತ್ರಪಿಂಡ ದಾನ, ಹೃದಯ ದಾನ, ಜೀವಂತ ದಾನ, ಅರ್ಹತೆ, ಒಪ್ಪಿಗೆ, ನೋಂದಣಿ ಅಥವಾ "
            "ಅಧಿಕೃತ ಮಾಹಿತಿಯ ಬಗ್ಗೆ ಪ್ರಶ್ನಿಸಿ. ವೈಯಕ್ತಿಕ ವೈದ್ಯಕೀಯ ಸಲಹೆ ಅಥವಾ ತುರ್ತು ಪರಿಸ್ಥಿತಿಗೆ "
            "ಅರ್ಹ ವೈದ್ಯಕೀಯ ತಜ್ಞರನ್ನು ಸಂಪರ್ಕಿಸಿ."
        )

    # English responses
    if has(kidney_words):
        return (
            "Kidney donation is a process in which a kidney may be donated to help someone "
            "who needs a transplant. In some circumstances, a living person may be considered "
            "to donate one kidney. Before any decision, an authorised transplant team assesses "
            "the donor's health, safety and suitability. This website cannot assess medical "
            "eligibility. Contact an authorised transplant hospital for guidance."
        )
    if has(heart_words) or has(lung_words) or has(liver_words):
        return (
            "Organs such as the heart, lungs and liver may be considered for donation under "
            "applicable medical and legal procedures. Which organs can be donated, and when, "
            "is determined by authorised medical professionals."
        )
    if has(living_words):
        return FAQS_EN[3][1]
    if has(eligibility_words):
        return FAQS_EN[1][1]
    if has(consent_words):
        return FAQS_EN[2][1]
    if has(scam_words):
        return FAQS_EN[6][1]
    if has(official_words):
        return FAQS_EN[4][1]
    if has(cost_words):
        return (
            "Buying or selling human organs is illegal. Costs related to evaluation or "
            "transplant care depend on the authorised hospital and the applicable healthcare "
            "process. Contact an authorised hospital for accurate information and never pay "
            "an unofficial broker."
        )
    if has(general_words):
        return FAQS_EN[0][1]
    if has(process_words):
        return (
            "To learn about organ donation, contact an authorised transplant hospital or "
            "official health resource. Consent and medical checks must follow applicable "
            "rules. OrganConnect is an educational project, not an official donor registration "
            "service."
        )

    return (
        "I can help with general organ donation awareness. You can ask about kidney, heart "
        "or liver donation, living donation, eligibility, consent, registration, costs or "
        "official information. I cannot assess personal medical eligibility or emergencies; "
        "please contact a qualified healthcare professional for personal medical guidance."
    )


@app.route("/chatbot", methods=["GET", "POST"])
def chatbot():
    answer = None
    question = ""
    language = session.get("language", "en")

    if request.method == "POST":
        question = request.form.get("question", "").strip()
        answer = chatbot_answer(question, language)

    return render_template(
        "chatbot.html",
        answer=answer,
        question=question
    )


# HOSPITAL FINDER

CITY_ALIASES = [
    {"bengaluru", "bangalore", "bengalooru", "ಬೆಂಗಳೂರು"},
    {"mysuru", "mysore", "ಮೈಸೂರು"},
    {"hubballi", "hubli", "ಹುಬ್ಬಳ್ಳಿ"},
    {"dharwad", "dharwar", "ಧಾರವಾಡ"},
    {"belagavi", "belgaum", "ಬೆಳಗಾವಿ"},
    {"mangaluru", "mangalore", "ಮಂಗಳೂರು"},
    {"kalaburagi", "gulbarga", "ಕಲಬುರಗಿ"},
    {"vijayapura", "bijapur", "ವಿಜಯಪುರ"},
    {"ballari", "bellary", "ಬಳ್ಳಾರಿ"},
    {"shivamogga", "shimoga", "ಶಿವಮೊಗ್ಗ"},
    {"tumakuru", "tumkur", "ತುಮಕೂರು"},
    {"davanagere", "davangere", "ದಾವಣಗೆರೆ"},
    {"udupi", "ಉಡುಪಿ"},
    {"hassan", "ಹಾಸನ"},
    {"mandya", "ಮಂಡ್ಯ"},
    {"raichur", "ರಾಯಚೂರು"},
    {"bidar", "ಬೀದರ್"},
    {"chikkamagaluru", "chikmagalur", "ಚಿಕ್ಕಮಗಳೂರು"},
]


def city_search_terms(text):
    text = text.strip()
    lowered = text.lower()
    terms = {text}

    if lowered:
        for group in CITY_ALIASES:
            for alias in group:
                if lowered == alias or (len(lowered) >= 3 and alias.startswith(lowered)):
                    terms.update(group)
                    break

    return sorted(terms)


@app.route("/hospitals")
def hospitals():
    search = request.args.get("city", "").strip()
    conn = get_db()

    if search:
        terms = city_search_terms(search)
        conditions = " OR ".join(
            ["city LIKE ? OR name LIKE ? OR address LIKE ?"] * len(terms)
        )
        params = []
        for term in terms:
            like = f"%{term}%"
            params.extend([like, like, like])

        records = conn.execute(
            f"SELECT * FROM hospitals WHERE {conditions} ORDER BY city, name",
            params
        ).fetchall()
    else:
        records = conn.execute(
            "SELECT * FROM hospitals ORDER BY city, name"
        ).fetchall()

    cities = conn.execute("""
        SELECT DISTINCT city FROM hospitals
        WHERE city IS NOT NULL AND TRIM(city) != ''
        ORDER BY city
    """).fetchall()

    conn.close()
    return render_template(
        "hospitals.html",
        hospitals=records,
        city=search,
        cities=cities
    )


# CONTACT

@app.route("/contact", methods=["GET", "POST"])
def contact():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        message = request.form.get("message", "").strip()

        if not all([name, email, message]):
            flash(msg(
                "Please complete all fields.",
                "ದಯವಿಟ್ಟು ಎಲ್ಲಾ ವಿವರಗಳನ್ನು ಭರ್ತಿ ಮಾಡಿ."
            ))
            return redirect(url_for("contact"))

        conn = get_db()
        conn.execute(
            """INSERT INTO contact_messages
            (name,email,message) VALUES (?,?,?)""",
            (name, email, message)
        )
        conn.commit()
        conn.close()

        flash(msg(
            "Your message has been submitted.",
            "ನಿಮ್ಮ ಸಂದೇಶವನ್ನು ಸಲ್ಲಿಸಲಾಗಿದೆ."
        ))
        return redirect(url_for("contact"))

    return render_template("contact.html")


# QUIZ DATA

QUIZ_EN = [
    {
        "q": "What is the main purpose of organ donation awareness?",
        "options": ["To share reliable information", "To sell organs", "To replace doctors"],
        "answer": 0
    },
    {
        "q": "Does an OrganConnect interest form create legal donor consent?",
        "options": ["Yes", "No", "Only for hospitals"],
        "answer": 1
    },
    {
        "q": "Who determines medical suitability for donation?",
        "options": ["A social-media poll", "An authorised medical team", "A website chatbot"],
        "answer": 1
    },
    {
        "q": "Where should people confirm official transplant information?",
        "options": ["Unverified messages", "Authorised health sources", "Anonymous brokers"],
        "answer": 1
    },
    {
        "q": "Should anyone pay an unofficial broker for an organ?",
        "options": ["Yes", "No"],
        "answer": 1
    }
]


QUIZ_KN = [
    {
        "q": "ಅಂಗಾಂಗ ದಾನ ಜಾಗೃತಿಯ ಮುಖ್ಯ ಉದ್ದೇಶವೇನು?",
        "options": ["ವಿಶ್ವಾಸಾರ್ಹ ಮಾಹಿತಿಯನ್ನು ಹಂಚುವುದು", "ಅಂಗಾಂಗಗಳನ್ನು ಮಾರಾಟ ಮಾಡುವುದು", "ವೈದ್ಯರನ್ನು ಬದಲಿಸುವುದು"],
        "answer": 0
    },
    {
        "q": "OrganConnect ಆಸಕ್ತಿ ಫಾರ್ಮ್ ಕಾನೂನುಬದ್ಧ ದಾನ ಒಪ್ಪಿಗೆಯನ್ನು ನೀಡುತ್ತದೆಯೇ?",
        "options": ["ಹೌದು", "ಇಲ್ಲ", "ಆಸ್ಪತ್ರೆಗಳಿಗೆ ಮಾತ್ರ"],
        "answer": 1
    },
    {
        "q": "ಅಂಗಾಂಗ ದಾನಕ್ಕೆ ವೈದ್ಯಕೀಯವಾಗಿ ಸೂಕ್ತವೇ ಎಂದು ಯಾರು ನಿರ್ಧರಿಸುತ್ತಾರೆ?",
        "options": ["ಸಾಮಾಜಿಕ ಮಾಧ್ಯಮದ ಸಮೀಕ್ಷೆ", "ಅಧಿಕೃತ ವೈದ್ಯಕೀಯ ತಂಡ", "ವೆಬ್‌ಸೈಟ್ ಚಾಟ್‌ಬಾಟ್"],
        "answer": 1
    },
    {
        "q": "ಅಧಿಕೃತ ಅಂಗಾಂಗ ಕಸಿ ಮಾಹಿತಿಯನ್ನು ಎಲ್ಲಿ ಖಚಿತಪಡಿಸಿಕೊಳ್ಳಬೇಕು?",
        "options": ["ಪರಿಶೀಲಿಸದ ಸಂದೇಶಗಳು", "ಅಧಿಕೃತ ಆರೋಗ್ಯ ಮೂಲಗಳು", "ಅನಾಮಧೇಯ ಮಧ್ಯವರ್ತಿಗಳು", "ವದಂತಿಗಳು"],
        "answer": 1
    },
    {
        "q": "ಅನಧಿಕೃತ ಮಧ್ಯವರ್ತಿಗಳಿಗೆ ಅಂಗಾಂಗಕ್ಕಾಗಿ ಹಣ ನೀಡಬೇಕೇ?",
        "options": ["ಹೌದು", "ಇಲ್ಲ"],
        "answer": 1
    }
]


# QUIZ PAGE

@app.route("/quiz", methods=["GET", "POST"])
def quiz():
    questions = QUIZ_KN if session.get("language", "en") == "kn" else QUIZ_EN
    score = None

    if request.method == "POST":
        score = 0
        for i, question in enumerate(questions):
            selected = request.form.get(f"answer_{i}")
            if selected is not None:
                try:
                    if int(selected) == question["answer"]:
                        score += 1
                except ValueError:
                    pass

    return render_template("quiz.html", questions=questions, score=score)


# USER LOGOUT

@app.route("/logout")
def logout():
    session.pop("user_id", None)
    session.pop("user_name", None)
    flash(msg(
        "You have logged out successfully.",
        "ನೀವು ಯಶಸ್ವಿಯಾಗಿ ಲಾಗ್ ಔಟ್ ಆಗಿದ್ದೀರಿ."
    ))
    return redirect(url_for("home"))


# ADMIN LOGIN

@app.route("/admin-login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
            session["admin_logged_in"] = True
            return redirect(url_for("admin"))

        flash(msg(
            "Invalid admin username or password.",
            "ತಪ್ಪಾದ ನಿರ್ವಾಹಕರ ಬಳಕೆದಾರ ಹೆಸರು ಅಥವಾ ಪಾಸ್‌ವರ್ಡ್."
        ))

    return render_template("admin_login.html")


# ADMIN DASHBOARD

@app.route("/admin")
def admin():
    if not admin_required():
        return redirect(url_for("admin_login"))

    conn = get_db()
    total_users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    total_interests = conn.execute("SELECT COUNT(*) FROM interests").fetchone()[0]
    total_feedback = conn.execute("SELECT COUNT(*) FROM feedback").fetchone()[0]

    interests = conn.execute(
        "SELECT * FROM interests ORDER BY id DESC"
    ).fetchall()
    latest_interests = conn.execute(
        "SELECT * FROM interests ORDER BY id DESC LIMIT 5"
    ).fetchall()
    city_stats = conn.execute("""
        SELECT city, COUNT(*) AS total
        FROM interests
        WHERE city IS NOT NULL AND TRIM(city) != ''
        GROUP BY city
        ORDER BY total DESC
    """).fetchall()
    conn.close()

    return render_template(
        "admin.html",
        total_users=total_users,
        total_interests=total_interests,
        total_feedback=total_feedback,
        interests=interests,
        latest_interests=latest_interests,
        city_stats=city_stats
    )


# ADMIN FEEDBACK

@app.route("/admin-feedback")
def admin_feedback():
    if not admin_required():
        return redirect(url_for("admin_login"))

    conn = get_db()
    feedbacks = conn.execute(
        "SELECT * FROM feedback ORDER BY id DESC"
    ).fetchall()
    conn.close()
    return render_template("admin_feedback.html", feedbacks=feedbacks)


# ADMIN REPORTS

@app.route("/admin-reports")
def admin_reports():
    if not admin_required():
        return redirect(url_for("admin_login"))

    conn = get_db()
    totals = {
        "users": conn.execute("SELECT COUNT(*) FROM users").fetchone()[0],
        "interests": conn.execute("SELECT COUNT(*) FROM interests").fetchone()[0],
        "feedback": conn.execute("SELECT COUNT(*) FROM feedback").fetchone()[0],
        "contacts": conn.execute("SELECT COUNT(*) FROM contact_messages").fetchone()[0],
        "hospitals": conn.execute("SELECT COUNT(*) FROM hospitals").fetchone()[0]
    }
    city_stats = conn.execute("""
        SELECT city, COUNT(*) AS total
        FROM interests
        GROUP BY city
        ORDER BY total DESC
    """).fetchall()
    conn.close()

    return render_template(
        "admin_reports.html",
        totals=totals,
        city_stats=city_stats
    )


# ADMIN EXPORT CSV

@app.route("/admin-export")
def admin_export():
    if not admin_required():
        return redirect(url_for("admin_login"))

    conn = get_db()
    records = conn.execute("""
        SELECT id, name, age, email, phone, city
        FROM interests
        ORDER BY id DESC
    """).fetchall()
    conn.close()

    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(["ID", "Name", "Age", "Email", "Phone", "City"])

    for record in records:
        writer.writerow([
            record["id"], record["name"], record["age"],
            record["email"], record["phone"], record["city"]
        ])

    response = make_response(output.getvalue())
    response.headers["Content-Disposition"] = (
        "attachment; filename=organconnect_interests.csv"
    )
    response.headers["Content-Type"] = "text/csv; charset=utf-8"
    return response


# ADMIN DELETE INTEREST

@app.route("/admin-delete/<int:interest_id>", methods=["POST"])
def admin_delete(interest_id):
    if not admin_required():
        return redirect(url_for("admin_login"))

    conn = get_db()
    conn.execute("DELETE FROM interests WHERE id = ?", (interest_id,))
    conn.commit()
    conn.close()

    flash(msg(
        "Registration deleted successfully.",
        "ನೋಂದಣಿಯನ್ನು ಯಶಸ್ವಿಯಾಗಿ ಅಳಿಸಲಾಗಿದೆ."
    ))
    return redirect(url_for("admin"))


# ADMIN HOSPITAL MANAGEMENT

@app.route("/admin-hospitals", methods=["GET", "POST"])
def admin_hospitals():
    if not admin_required():
        return redirect(url_for("admin_login"))

    conn = get_db()

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        city = request.form.get("city", "").strip()
        address = request.form.get("address", "").strip()
        phone = request.form.get("phone", "").strip()
        website = request.form.get("website", "").strip()
        notes = request.form.get("notes", "").strip()

        if not (name and city and address):
            flash(msg(
                "Hospital name, city and address are required.",
                "ಆಸ್ಪತ್ರೆಯ ಹೆಸರು, ನಗರ ಮತ್ತು ವಿಳಾಸ ಕಡ್ಡಾಯ."
            ))
        elif website and not website.lower().startswith(("http://", "https://")):
            flash(msg(
                "Website must start with http:// or https://",
                "ವೆಬ್‌ಸೈಟ್ ವಿಳಾಸ http:// ಅಥವಾ https:// ನಿಂದ ಪ್ರಾರಂಭವಾಗಬೇಕು."
            ))
        else:
            conn.execute("""
                INSERT INTO hospitals
                (name, city, address, phone, website, notes)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (name, city, address, phone, website, notes))
            conn.commit()
            flash(msg(
                "Hospital added successfully!",
                "ಆಸ್ಪತ್ರೆಯನ್ನು ಯಶಸ್ವಿಯಾಗಿ ಸೇರಿಸಲಾಗಿದೆ!"
            ))

    hospitals_list = conn.execute(
        "SELECT * FROM hospitals ORDER BY id DESC"
    ).fetchall()
    conn.close()

    return render_template("admin_hospitals.html", hospitals=hospitals_list)


# ADMIN HOSPITAL DELETE

@app.route("/admin-hospital-delete/<int:hospital_id>", methods=["POST"])
def admin_hospital_delete(hospital_id):
    if not admin_required():
        return redirect(url_for("admin_login"))

    conn = get_db()
    conn.execute("DELETE FROM hospitals WHERE id = ?", (hospital_id,))
    conn.commit()
    conn.close()

    flash(msg(
        "Hospital deleted successfully.",
        "ಆಸ್ಪತ್ರೆಯನ್ನು ಯಶಸ್ವಿಯಾಗಿ ಅಳಿಸಲಾಗಿದೆ."
    ))
    return redirect(url_for("admin_hospitals"))


# ADMIN LOGOUT

@app.route("/admin-logout")
def admin_logout():
    session.pop("admin_logged_in", None)
    return redirect(url_for("admin_login"))


# RUN APPLICATION

if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=DEBUG_MODE
    )
