import os
import json
import math
import urllib.request
from flask import Flask, request, redirect, render_template_string, jsonify
import pymysql
import boto3

app = Flask(__name__)

# --- 1. Fetch EC2 Instance ID & AZ using IMDSv2 (for Live Multi-AZ Demo) ---
def get_ec2_metadata():
    try:
        token_req = urllib.request.Request(
            "http://169.254.169.254/latest/api/token",
            method="PUT",
            headers={"X-aws-ec2-metadata-token-ttl-seconds": "21600"},
        )
        token = urllib.request.urlopen(token_req, timeout=0.5).read().decode()
        headers = {"X-aws-ec2-metadata-token": token}

        inst_req = urllib.request.Request(
            "http://169.254.169.254/latest/meta-data/instance-id", headers=headers
        )
        az_req = urllib.request.Request(
            "http://169.254.169.254/latest/meta-data/placement/availability-zone",
            headers=headers,
        )
        instance_id = urllib.request.urlopen(inst_req, timeout=0.5).read().decode()
        az = urllib.request.urlopen(az_req, timeout=0.5).read().decode()
        return instance_id, az
    except Exception:
        return "local-dev-instance", "local-az"


# --- 2. Fetch RDS Credentials Securely from AWS Secrets Manager ---
def get_db_credentials():
    secret_arn = os.environ.get("DB_SECRET_ARN")
    region = os.environ.get("AWS_REGION", "ap-south-1")
    if secret_arn:
        client = boto3.client("secretsmanager", region_name=region)
        resp = client.get_secret_value(SecretId=secret_arn)
        secret = json.loads(resp["SecretString"])
        return secret["username"], secret["password"]
    return None, None


def get_db_connection():
    db_host = os.environ.get("DB_HOST")
    db_name = os.environ.get("DB_NAME", "eventsdb")
    if not db_host:
        return None
    user, password = get_db_credentials()
    conn = pymysql.connect(
        host=db_host,
        user=user,
        password=password,
        database=db_name,
        connect_timeout=3,
        cursorclass=pymysql.cursors.DictCursor,
    )
    with conn.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS registrations (
                id INT AUTO_INCREMENT PRIMARY KEY,
                student_name VARCHAR(100) NOT NULL,
                roll_no VARCHAR(50) NOT NULL,
                event_name VARCHAR(100) NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
    conn.commit()
    return conn


HTML_PAGE = """
<!DOCTYPE html>
<html>
<head>
    <title>College Fest Events Portal</title>
    <style>
        body { font-family: Arial, sans-serif; max-width: 720px; margin: 30px auto; padding: 0 16px; background: #f4f6f9; }
        .card { background: white; padding: 20px; border-radius: 10px; box-shadow: 0 2px 8px rgba(0,0,0,0.08); margin-bottom: 20px; }
        .badge { display: inline-block; padding: 6px 12px; border-radius: 6px; background: #e8f0fe; color: #1a73e8; font-weight: bold; margin-right: 8px; }
        input, select, button { width: 100%; padding: 10px; margin: 8px 0; border-radius: 6px; border: 1px solid #ccc; box-sizing: border-box; }
        button { background: #1a73e8; color: white; border: none; font-weight: bold; cursor: pointer; }
        button:hover { background: #1558b0; }
        table { width: 100%; border-collapse: collapse; margin-top: 10px; }
        th, td { text-align: left; padding: 8px; border-bottom: 1px solid #ddd; }
        .status-ok { color: green; font-weight: bold; }
        .status-warn { color: #c0392b; font-weight: bold; }
    </style>
</head>
<body>
    <div class="card">
        <h2>College Fest 2026 - Events Registration Portal</h2>
        <p>
            <span class="badge">Instance: {{ instance_id }}</span>
            <span class="badge">AZ: {{ az }}</span>
        </p>
        <p>Database Status:
            {% if db_connected %}
                <span class="status-ok">Connected (RDS MySQL Multi-AZ)</span>
            {% else %}
                <span class="status-warn">Not Connected (Running in Local/Demo Mode)</span>
            {% endif %}
        </p>
    </div>

    <div class="card">
        <h3>Register for an Event</h3>
        <form method="POST" action="/register">
            <input type="text" name="student_name" placeholder="Student Name" required>
            <input type="text" name="roll_no" placeholder="Roll Number" required>
            <select name="event_name">
                <option value="Hackathon">24-Hr Hackathon</option>
                <option value="RoboWars">RoboWars</option>
                <option value="CodeSprint">CodeSprint CP</option>
                <option value="CloudJam">AWS CloudJam</option>
            </select>
            <button type="submit">Register Now</button>
        </form>
    </div>

    <div class="card">
        <h3>Recent Registrations ({{ registrations|length }})</h3>
        <table>
            <tr><th>Name</th><th>Roll No</th><th>Event</th></tr>
            {% for r in registrations %}
            <tr><td>{{ r.student_name }}</td><td>{{ r.roll_no }}</td><td>{{ r.event_name }}</td></tr>
            {% else %}
            <tr><td colspan="3">No registrations yet.</td></tr>
            {% endfor %}
        </table>
    </div>
</body>
</html>
"""


@app.route("/")
def index():
    instance_id, az = get_ec2_metadata()
    registrations = []
    db_connected = False
    try:
        conn = get_db_connection()
        if conn:
            db_connected = True
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT student_name, roll_no, event_name FROM registrations ORDER BY id DESC LIMIT 10"
                )
                registrations = cur.fetchall()
            conn.close()
    except Exception:
        db_connected = False

    return render_template_string(
        HTML_PAGE,
        instance_id=instance_id,
        az=az,
        registrations=registrations,
        db_connected=db_connected,
    )


@app.route("/register", methods=["POST"])
def register():
    name = request.form.get("student_name", "").strip()
    roll = request.form.get("roll_no", "").strip()
    event = request.form.get("event_name", "").strip()
    if name and roll and event:
        try:
            conn = get_db_connection()
            if conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "INSERT INTO registrations (student_name, roll_no, event_name) VALUES (%s, %s, %s)",
                        (name, roll, event),
                    )
                conn.commit()
                conn.close()
        except Exception:
            pass
    return redirect("/")


@app.route("/health")
def health():
    return jsonify({"status": "healthy"}), 200


@app.route("/load")
def cpu_load():
    # Lightweight CPU work to cleanly demonstrate Auto Scaling during load tests
    total = 0.0
    for i in range(1, 80000):
        total += math.sqrt(i)
    return jsonify({"status": "load-generated", "result": round(total, 2)}), 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)