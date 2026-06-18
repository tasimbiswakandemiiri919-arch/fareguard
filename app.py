from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify
from flask_mysqldb import MySQL
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
from datetime import datetime
import os
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv('FLASK_SECRET_KEY', 'fareguard-dev-key')

app.config['MYSQL_HOST'] = os.getenv('MYSQL_HOST', '127.0.0.1')
app.config['MYSQL_PORT'] = int(os.getenv('MYSQL_PORT', 3306))
app.config['MYSQL_USER'] = os.getenv('MYSQL_USER', 'root')
app.config['MYSQL_PASSWORD'] = os.getenv('MYSQL_PASSWORD', '')
app.config['MYSQL_DB'] = os.getenv('MYSQL_DB', 'fareguard')
app.config['MYSQL_CURSORCLASS'] = 'DictCursor'

mysql = MySQL(app)

# ── AI: Fare Anomaly Detection ───────────────────────────────────────────────

def calculate_risk_score(kombi_id):
    """Simple rule-based risk scoring based on report history."""
    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT COUNT(*) as total,
               SUM(CASE WHEN status='Verified' THEN 1 ELSE 0 END) as verified,
               AVG(overcharge_amount) as avg_overcharge
        FROM reports WHERE kombi_id = %s
    """, (kombi_id,))
    data = cur.fetchone()
    cur.close()

    total = data['total'] or 0
    verified = data['verified'] or 0
    avg_overcharge = float(data['avg_overcharge'] or 0)

    # Score: weighted combination of report count, verified ratio, and avg overcharge
    score = min(100, (verified * 20) + (avg_overcharge * 15) + (total * 5))
    if score >= 70:
        level = 'High'
    elif score >= 35:
        level = 'Medium'
    else:
        level = 'Low'
    return round(score, 2), level

def detect_fare_anomaly(reported_fare, official_fare):
    """Flag if reported fare exceeds official by more than 20%."""
    if official_fare == 0:
        return False
    return ((reported_fare - official_fare) / official_fare) > 0.20

# ── Auth ─────────────────────────────────────────────────────────────────────

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        cur = mysql.connection.cursor()
        cur.execute("SELECT * FROM users WHERE username = %s", (username,))
        user = cur.fetchone()
        cur.close()
        if user and check_password_hash(user['password_hash'], password):
            session['user_id'] = user['user_id']
            session['username'] = user['username']
            session['role'] = user['role']
            return redirect(url_for('dashboard'))
        flash('Invalid username or password.', 'danger')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# ── Dashboard ─────────────────────────────────────────────────────────────────

@app.route('/')
@login_required
def dashboard():
    cur = mysql.connection.cursor()
    cur.execute("SELECT COUNT(*) as total FROM reports")
    total_reports = cur.fetchone()['total']
    cur.execute("SELECT COUNT(*) as total FROM reports WHERE status='Pending'")
    pending = cur.fetchone()['total']
    cur.execute("SELECT COUNT(*) as total FROM kombis WHERE status='Flagged'")
    flagged = cur.fetchone()['total']
    cur.execute("SELECT COUNT(*) as total FROM kombis WHERE status='Suspended'")
    suspended = cur.fetchone()['total']
    cur.execute("""
        SELECT r.report_id, k.registration, k.driver_name, ro.route_name,
               r.reported_fare, r.official_fare, r.overcharge_amount,
               r.is_student, r.report_time, r.status
        FROM reports r
        JOIN kombis k ON r.kombi_id = k.kombi_id
        JOIN routes ro ON k.route_id = ro.route_id
        ORDER BY r.report_time DESC LIMIT 5
    """)
    recent_reports = cur.fetchall()
    cur.close()
    return render_template('dashboard.html',
        total_reports=total_reports, pending=pending,
        flagged=flagged, suspended=suspended,
        recent_reports=recent_reports)

# ── Public Report ─────────────────────────────────────────────────────────────

@app.route('/report', methods=['GET', 'POST'])
def report():
    cur = mysql.connection.cursor()
    cur.execute("SELECT kombi_id, registration, driver_name FROM kombis WHERE status != 'Suspended'")
    kombis = cur.fetchall()
    cur.execute("SELECT route_id, route_name, official_fare, student_fare FROM routes")
    routes = cur.fetchall()
    cur.close()
    if request.method == 'POST':
        kombi_id = request.form['kombi_id']
        reported_fare = float(request.form['reported_fare'])
        is_student = 'is_student' in request.form
        cur = mysql.connection.cursor()
        cur.execute("SELECT official_fare, student_fare FROM routes JOIN kombis ON routes.route_id = kombis.route_id WHERE kombi_id = %s", (kombi_id,))
        route = cur.fetchone()
        official = float(route['student_fare'] if is_student else route['official_fare'])
        overcharge = max(0, reported_fare - official)
        anomaly = detect_fare_anomaly(reported_fare, official)
        cur.execute("""
            INSERT INTO reports (kombi_id, reported_fare, official_fare, overcharge_amount, is_student, status)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (kombi_id, reported_fare, official, overcharge, is_student, 'Pending'))
        mysql.connection.commit()
        cur.close()
        if anomaly:
            flash(f'⚠️ Report submitted! Anomaly detected — fare is {round(((reported_fare-official)/official)*100)}% above official rate.', 'warning')
        else:
            flash('✅ Report submitted successfully. Thank you!', 'success')
        return redirect(url_for('report'))
    return render_template('report.html', kombis=kombis, routes=routes)

# ── Fare Checker ──────────────────────────────────────────────────────────────

@app.route('/fare-check')
def fare_check():
    cur = mysql.connection.cursor()
    cur.execute("SELECT * FROM routes ORDER BY route_name")
    routes = cur.fetchall()
    cur.close()
    return render_template('fare_check.html', routes=routes)

# ── Kombis ────────────────────────────────────────────────────────────────────

@app.route('/kombis')
@login_required
def kombis():
    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT k.*, ro.route_name, ro.official_fare,
               COUNT(r.report_id) as report_count
        FROM kombis k
        JOIN routes ro ON k.route_id = ro.route_id
        LEFT JOIN reports r ON k.kombi_id = r.kombi_id
        GROUP BY k.kombi_id ORDER BY report_count DESC
    """)
    kombis = cur.fetchall()
    cur.close()
    return render_template('kombis.html', kombis=kombis)

@app.route('/kombis/update-status/<int:kombi_id>', methods=['POST'])
@login_required
def update_status(kombi_id):
    status = request.form['status']
    cur = mysql.connection.cursor()
    cur.execute("UPDATE kombis SET status = %s WHERE kombi_id = %s", (status, kombi_id))
    mysql.connection.commit()
    cur.close()
    flash(f'Kombi status updated to {status}.', 'success')
    return redirect(url_for('kombis'))

# ── Reports ───────────────────────────────────────────────────────────────────

@app.route('/reports')
@login_required
def reports():
    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT r.*, k.registration, k.driver_name, ro.route_name
        FROM reports r
        JOIN kombis k ON r.kombi_id = k.kombi_id
        JOIN routes ro ON k.route_id = ro.route_id
        ORDER BY r.report_time DESC
    """)
    reports = cur.fetchall()
    cur.close()
    return render_template('reports.html', reports=reports)

@app.route('/reports/update/<int:report_id>', methods=['POST'])
@login_required
def update_report(report_id):
    status = request.form['status']
    cur = mysql.connection.cursor()
    cur.execute("UPDATE reports SET status = %s WHERE report_id = %s", (status, report_id))
    mysql.connection.commit()
    cur.close()
    flash(f'Report marked as {status}.', 'success')
    return redirect(url_for('reports'))

# ── AI Risk Analysis ──────────────────────────────────────────────────────────

@app.route('/risk-analysis')
@login_required
def risk_analysis():
    cur = mysql.connection.cursor()
    cur.execute("SELECT kombi_id, registration, driver_name FROM kombis")
    kombis = cur.fetchall()
    cur.close()
    results = []
    for k in kombis:
        score, level = calculate_risk_score(k['kombi_id'])
        results.append({**k, 'risk_score': score, 'risk_level': level})
    results.sort(key=lambda x: x['risk_score'], reverse=True)
    return render_template('risk_analysis.html', results=results)

# ── Routes ────────────────────────────────────────────────────────────────────

@app.route('/routes')
@login_required
def routes():
    cur = mysql.connection.cursor()
    cur.execute("SELECT * FROM routes ORDER BY route_name")
    routes = cur.fetchall()
    cur.close()
    return render_template('routes.html', routes=routes)

# ── API ───────────────────────────────────────────────────────────────────────

@app.route('/api/fare-check/<int:route_id>')
def api_fare_check(route_id):
    cur = mysql.connection.cursor()
    cur.execute("SELECT * FROM routes WHERE route_id = %s", (route_id,))
    route = cur.fetchone()
    cur.close()
    if not route:
        return jsonify({'error': 'Route not found'}), 404
    return jsonify(route)

if __name__ == '__main__':
    app.run(debug=True)
