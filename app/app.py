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
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>College Fest 2026 - Events Registration Portal</title>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body {
            font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
            background: #f1f5f9;
            color: #0f172a;
            line-height: 1.5;
            min-height: 100vh;
        }
        .hero {
            background: linear-gradient(135deg, #0f172a 0%, #1e3a8a 60%, #2563eb 100%);
            color: #fff;
            padding: 32px 20px 68px;
        }
        .container { max-width: 1040px; margin: 0 auto; padding: 0 16px; }
        .hero-top {
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 16px;
        }
        .hero h1 { font-size: 1.75rem; font-weight: 700; letter-spacing: -0.02em; }
        .hero p.subtitle { color: #cbd5e1; font-size: 0.95rem; margin-top: 4px; }
        .hero-actions { display: flex; gap: 10px; flex-wrap: wrap; }
        .btn-outline {
            background: rgba(255,255,255,0.12);
            color: #fff;
            border: 1px solid rgba(255,255,255,0.28);
            padding: 9px 15px;
            border-radius: 8px;
            font-size: 0.85rem;
            font-weight: 600;
            cursor: pointer;
            transition: all 0.2s;
            text-decoration: none;
        }
        .btn-outline:hover { background: rgba(255,255,255,0.24); }
        .btn-warn {
            background: #f59e0b;
            color: #0f172a;
            border: none;
        }
        .btn-warn:hover { background: #fbbf24; }

        .infra-strip {
            margin-top: -42px;
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
            gap: 14px;
            margin-bottom: 24px;
        }
        .stat-card {
            background: #fff;
            border-radius: 12px;
            padding: 16px 18px;
            box-shadow: 0 4px 16px rgba(15, 23, 42, 0.08);
            border-left: 4px solid #2563eb;
        }
        .stat-card.az-b { border-left-color: #7c3aed; }
        .stat-card.db-ok { border-left-color: #10b981; }
        .stat-card.db-err { border-left-color: #ef4444; }
        .stat-label {
            font-size: 0.72rem;
            text-transform: uppercase;
            letter-spacing: 0.06em;
            color: #64748b;
            font-weight: 700;
        }
        .stat-value {
            font-size: 1.02rem;
            font-weight: 700;
            color: #0f172a;
            margin-top: 4px;
            word-break: break-all;
        }
        .pill {
            display: inline-flex;
            align-items: center;
            gap: 6px;
            padding: 3px 10px;
            border-radius: 999px;
            font-size: 0.78rem;
            font-weight: 600;
            margin-top: 4px;
        }
        .pill-green { background: #dcfce7; color: #166534; }
        .pill-red { background: #fee2e2; color: #991b1b; }
        .pill-blue { background: #dbeafe; color: #1e40af; }
        .pill-purple { background: #ede9fe; color: #5b21b6; }
        .dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
        .dot-green { background: #16a34a; }
        .dot-red { background: #dc2626; }

        .main-grid {
            display: grid;
            grid-template-columns: 360px 1fr;
            gap: 22px;
            align-items: start;
            padding-bottom: 40px;
        }
        @media (max-width: 820px) {
            .main-grid { grid-template-columns: 1fr; }
        }
        .card {
            background: #fff;
            border-radius: 14px;
            padding: 22px;
            box-shadow: 0 2px 12px rgba(15, 23, 42, 0.06);
        }
        .card-title {
            font-size: 1.1rem;
            font-weight: 700;
            margin-bottom: 4px;
            color: #0f172a;
        }
        .card-sub {
            font-size: 0.84rem;
            color: #64748b;
            margin-bottom: 16px;
        }
        label {
            display: block;
            font-size: 0.82rem;
            font-weight: 600;
            color: #334155;
            margin: 12px 0 5px;
        }
        input, select {
            width: 100%;
            padding: 10px 12px;
            border-radius: 8px;
            border: 1px solid #cbd5e1;
            font-size: 0.92rem;
            background: #f8fafc;
            transition: border 0.2s, background 0.2s;
        }
        input:focus, select:focus {
            outline: none;
            border-color: #2563eb;
            background: #fff;
            box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.12);
        }
        .btn-primary {
            width: 100%;
            margin-top: 18px;
            padding: 11px;
            border: none;
            border-radius: 8px;
            background: linear-gradient(135deg, #2563eb, #1d4ed8);
            color: #fff;
            font-size: 0.95rem;
            font-weight: 600;
            cursor: pointer;
            transition: transform 0.1s, opacity 0.2s;
        }
        .btn-primary:hover { opacity: 0.94; }
        .btn-primary:active { transform: scale(0.99); }

        .table-wrap { overflow-x: auto; }
        table { width: 100%; border-collapse: collapse; }
        th {
            text-align: left;
            font-size: 0.75rem;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: #64748b;
            padding: 10px 12px;
            background: #f8fafc;
            border-bottom: 1px solid #e2e8f0;
        }
        td {
            padding: 12px;
            border-bottom: 1px solid #f1f5f9;
            font-size: 0.92rem;
        }
        tr:hover td { background: #f8fafc; }
        .event-tag {
            display: inline-block;
            padding: 3px 10px;
            border-radius: 6px;
            font-size: 0.78rem;
            font-weight: 600;
            background: #eff6ff;
            color: #1d4ed8;
        }
        .empty-state {
            text-align: center;
            padding: 32px 12px;
            color: #94a3b8;
            font-size: 0.92rem;
        }
        #load-toast {
            display: none;
            margin-bottom: 16px;
            padding: 12px 16px;
            border-radius: 10px;
            background: #fef3c7;
            color: #92400e;
            border: 1px solid #fde68a;
            font-size: 0.88rem;
            font-weight: 600;
        }
        footer {
            text-align: center;
            padding: 18px;
            color: #64748b;
            font-size: 0.8rem;
            border-top: 1px solid #e2e8f0;
        }
    </style>
</head>
<body>
    <header class="hero">
        <div class="container">
            <div class="hero-top">
                <div>
                    <h1>College Fest 2026 - Events Registration Portal</h1>
                    <p class="subtitle">Highly Available AWS Architecture &bull; Multi-AZ ALB + Auto Scaling + Private RDS MySQL</p>
                </div>
                <div class="hero-actions">
                    <button class="btn-outline" onclick="window.location.reload()">&#x21bb; Refresh Node</button>
                    <button class="btn-outline btn-warn" onclick="triggerLoad()">&#x26A1; Test CPU Load</button>
                </div>
            </div>
        </div>
    </header>

    <div class="container">
        <section class="infra-strip">
            <div class="stat-card">
                <div class="stat-label">Serving EC2 Instance</div>
                <div class="stat-value">Instance: {{ instance_id }}</div>
            </div>
            <div class="stat-card {% if az.endswith('b') %}az-b{% endif %}">
                <div class="stat-label">Availability Zone</div>
                <div class="stat-value">
                    <span class="pill {% if az.endswith('b') %}pill-purple{% else %}pill-blue{% endif %}">
                        AZ: {{ az }}
                    </span>
                </div>
            </div>
            <div class="stat-card {% if db_connected %}db-ok{% else %}db-err{% endif %}">
                <div class="stat-label">Database Tier</div>
                <div class="stat-value">
                    {% if db_connected %}
                        <span class="pill pill-green"><span class="dot dot-green"></span> Connected (RDS MySQL Multi-AZ)</span>
                    {% else %}
                        <span class="pill pill-red"><span class="dot dot-red"></span> Not Connected (Running in Local/Demo Mode)</span>
                    {% endif %}
                </div>
            </div>
            <div class="stat-card">
                <div class="stat-label">Total Displayed</div>
                <div class="stat-value">{{ registrations|length }} Recent Entries</div>
            </div>
        </section>

        <div id="load-toast"></div>

        <main class="main-grid">
            <div class="card">
                <h2 class="card-title">Register for an Event</h2>
                <p class="card-sub">Data is persisted securely in Private RDS MySQL via AWS Secrets Manager.</p>
                <form method="POST" action="/register">
                    <label for="student_name">Student Name</label>
                    <input id="student_name" type="text" name="student_name" placeholder="e.g., Raj Chauhan" required>

                    <label for="roll_no">University Roll Number</label>
                    <input id="roll_no" type="text" name="roll_no" placeholder="e.g., 2300290100123" required>

                    <label for="event_name">Select Event</label>
                    <select id="event_name" name="event_name">
                        <option value="Hackathon">24-Hr Hackathon</option>
                        <option value="RoboWars">RoboWars</option>
                        <option value="CodeSprint">CodeSprint CP</option>
                        <option value="CloudJam">AWS CloudJam</option>
                    </select>

                    <button class="btn-primary" type="submit">Register Now</button>
                </form>
            </div>

            <div class="card">
                <h2 class="card-title">Recent Registrations ({{ registrations|length }})</h2>
                <p class="card-sub">Shared across all Auto Scaling EC2 instances in real time.</p>
                <div class="table-wrap">
                    <table>
                        <thead>
                            <tr>
                                <th>#</th>
                                <th>Student Name</th>
                                <th>Roll No</th>
                                <th>Event</th>
                            </tr>
                        </thead>
                        <tbody>
                            {% for r in registrations %}
                            <tr>
                                <td>{{ loop.index }}</td>
                                <td><strong>{{ r.student_name }}</strong></td>
                                <td>{{ r.roll_no }}</td>
                                <td><span class="event-tag">{{ r.event_name }}</span></td>
                            </tr>
                            {% else %}
                            <tr>
                                <td colspan="4" class="empty-state">No registrations yet. Add the first student from the form!</td>
                            </tr>
                            {% endfor %}
                        </tbody>
                    </table>
                </div>
            </div>
        </main>
    </div>

    <footer>
        Deployed via AWS CloudFormation (IaC) &bull; Automated CI/CD via GitHub Actions &bull; Monitored by Amazon CloudWatch
    </footer>

    <script>
        async function triggerLoad() {
            const toast = document.getElementById('load-toast');
            toast.style.display = 'block';
            toast.textContent = 'Generating CPU load on backend EC2 instance (/load)...';
            try {
                const res = await fetch('/load');
                const data = await res.json();
                toast.textContent = 'CPU Load Burst Complete (' + data.status + ')! Refresh CloudWatch / ASG to observe scaling.';
            } catch (err) {
                toast.textContent = 'Failed to reach /load endpoint.';
            }
        }
    </script>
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
                    "SELECT student_name, roll_no, event_name FROM registrations ORDER BY id DESC LIMIT 15"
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