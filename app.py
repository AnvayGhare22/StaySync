import os
import random
import string
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, session, flash
from flask_sqlalchemy import SQLAlchemy
from flask_mail import Mail, Message
from fpdf import FPDF

# --- Configuration ---
app = Flask(__name__)
app.secret_key = "staysync_secret_key_vit"

# Database
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///staysync.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# --- EMAIL CONFIGURATION ---
app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USE_TLS'] = True

# !!! REPLACE THESE WITH YOUR REAL DETAILS !!!
app.config['MAIL_USERNAME'] = 'a.droid.random06@gmail.com' 
app.config['MAIL_PASSWORD'] = 'jlxj gsgh tcuq tngg'

db = SQLAlchemy(app)
mail = Mail(app)

# --- Models ---
class Guest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    room_no = db.Column(db.String(10), nullable=False)
    booking_id = db.Column(db.String(10), unique=True, nullable=False) 
    password = db.Column(db.String(20), nullable=False) 
    entry_date = db.Column(db.Date, nullable=False)
    exit_date = db.Column(db.Date, nullable=False)
    requests = db.Column(db.Text)
    
    # cascade="all, delete" ensures items/queries are deleted if guest is deleted
    queries = db.relationship('Query', backref='guest', cascade="all, delete", lazy=True)
    items = db.relationship('Item', backref='guest', cascade="all, delete", lazy=True)

class Query(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    details = db.Column(db.String(500), nullable=False)
    is_resolved = db.Column(db.Boolean, default=False)
    timestamp = db.Column(db.DateTime, default=datetime.now)
    guest_id = db.Column(db.Integer, db.ForeignKey('guest.id'), nullable=False)

class Item(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    price = db.Column(db.Float, nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.now)
    guest_id = db.Column(db.Integer, db.ForeignKey('guest.id'), nullable=False)

# --- Helpers ---
def generate_password():
    return ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))

class PDFService(FPDF):
    def header(self):
        self.set_font('Arial', 'B', 15)
        self.set_text_color(100, 100, 255)
        self.cell(0, 10, 'StaySync Hotel Management', 0, 1, 'C')
        self.ln(5)

def send_email_with_pdf(guest, type):
    try:
        pdf = PDFService()
        pdf.add_page()
        pdf.set_font("Arial", size=12)
        pdf.set_text_color(0, 0, 0)

        if type == 'invoice':
            pdf.cell(0, 10, f"INVOICE", ln=True, align='C')
            pdf.ln(10)
            pdf.cell(0, 10, f"Guest: {guest.name} | Room: {guest.room_no}", ln=True)
            pdf.ln(5)
            
            total = 0
            pdf.set_fill_color(240, 240, 240)
            pdf.cell(140, 10, "Item", 1, 0, 'L', 1)
            pdf.cell(50, 10, "Price", 1, 1, 'R', 1)
            
            for item in guest.items:
                pdf.cell(140, 10, item.name, 1)
                pdf.cell(50, 10, f"INR {item.price}", 1, 1, 'R')
                total += item.price
                
            pdf.set_font("Arial", 'B', 12)
            pdf.cell(140, 10, "Total Due", 1, 0, 'R')
            pdf.cell(50, 10, f"INR {total}", 1, 1, 'R')
            
            subject = "Your StaySync Invoice"
            body = f"Dear {guest.name}, please find your current invoice attached."
            filename = f"invoice_{guest.booking_id}.pdf"

        else: # Guide
            pdf.cell(0, 10, f"PUNE TRAVEL GUIDE", ln=True, align='C')
            pdf.ln(10)
            pdf.multi_cell(0, 10, f"Hello {guest.name}! Here are the top attractions near our hotel:")
            pdf.ln(5)
            
            attractions = [
                ("Shaniwar Wada", "200 INR", "Historical Fortification."),
                ("Aga Khan Palace", "100 INR", "Gandhi Memorial & Italian Arches."),
                ("Sinhagad Fort", "Free", "Trekking & Local Food."),
                ("Phoenix Market City", "N/A", "Premium Shopping & Dining.")
            ]
            
            for name, cost, desc in attractions:
                pdf.set_font("Arial", 'B', 12)
                pdf.cell(0, 10, f"{name} (Est. {cost})", ln=True)
                pdf.set_font("Arial", '', 11)
                pdf.multi_cell(0, 10, desc)
                pdf.ln(3)
                
            subject = "Your Pune Travel Guide"
            body = "Explore the city with our curated guide!"
            filename = f"guide_{guest.booking_id}.pdf"

        # Save and Send
        pdf.output(filename)
        
        msg = Message(subject, sender=app.config['MAIL_USERNAME'], recipients=[guest.email])
        msg.body = body
        with app.open_resource(filename) as fp:
            msg.attach(filename, "application/pdf", fp.read())
        
        mail.send(msg)
        print(f"SUCCESS: PDF Email sent to {guest.email}")
        return True
    except Exception as e:
        print(f"ERROR Sending PDF Email: {e}")
        return False

# --- Routes ---

@app.route('/', methods=['GET', 'POST'])
def dashboard():
    if not session.get('role'):
        return render_template('dashboard.html', view='login')

    # ADMIN VIEW
    if session['role'] == 'admin':
        guests = Guest.query.all()
        queries = Query.query.order_by(Query.timestamp.desc()).all()
        
        total_guests = len(guests)
        total_revenue = sum(item.price for guest in guests for item in guest.items)
        pending_issues = Query.query.filter_by(is_resolved=False).count()
        recent_activity = Query.query.order_by(Query.timestamp.desc()).limit(5).all()

        active_tab = request.args.get('tab', 'overview')
        return render_template('dashboard.html', view='admin', tab=active_tab, 
                               guests=guests, queries=queries, 
                               stats={'guests': total_guests, 'revenue': total_revenue, 'issues': pending_issues},
                               recent=recent_activity)

    # GUEST VIEW
    elif session['role'] == 'guest':
        guest_id = session['user_id']
        guest = Guest.query.get(guest_id)
        if not guest: # Safety check if guest was deleted while logged in
            session.clear()
            return redirect(url_for('dashboard'))

        active_tab = request.args.get('tab', 'my_stay')
        my_total = sum(item.price for item in guest.items)
        
        return render_template('dashboard.html', view='guest', tab=active_tab, guest=guest, total=my_total)

@app.route('/login', methods=['POST'])
def login():
    role_type = request.form.get('role_type') 
    
    if role_type == 'admin':
        # CHANGED: Gets 'admin_password' specifically
        pwd = request.form.get('admin_password', '').strip()
        if pwd == 'admin123':
            session['role'] = 'admin'
            return redirect(url_for('dashboard'))
        else:
            flash("Invalid Admin Password", "danger")
            
    elif role_type == 'guest':
        bid = request.form.get('booking_id', '').strip()
        
        # CHANGED: Gets 'guest_password' specifically
        pwd = request.form.get('guest_password', '').strip()
        
        guest = Guest.query.filter_by(booking_id=bid).first()
        
        if guest and guest.password == pwd:
            session['role'] = 'guest'
            session['user_id'] = guest.id
            return redirect(url_for('dashboard'))
        else:
            flash("Invalid Booking ID or Password", "danger")
            
    return redirect(url_for('dashboard'))

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('dashboard'))

@app.route('/add_guest', methods=['POST'])
def add_guest():
    if session.get('role') != 'admin': return redirect(url_for('dashboard'))
    
    try:
        b_id = str(random.randint(10000, 99999))
        g_pass = generate_password()
        
        new_guest = Guest(
            name=request.form.get('name'),
            email=request.form.get('email'),
            phone=request.form.get('phone'),
            room_no=request.form.get('room_no'),
            booking_id=b_id,
            password=g_pass,
            entry_date=datetime.strptime(request.form.get('entry_date'), "%Y-%m-%d"),
            exit_date=datetime.strptime(request.form.get('exit_date'), "%Y-%m-%d"),
            requests=request.form.get('requests')
        )
        
        db.session.add(new_guest)
        db.session.commit()
        
        # Email Logic
        msg = Message("Welcome to StaySync!", sender=app.config['MAIL_USERNAME'], recipients=[new_guest.email])
        msg.body = f"""Dear {new_guest.name},
        
        Welcome to StaySync Hotel! You have been successfully checked in.
        
        Your Guest Portal Credentials:
        Booking ID: {b_id}
        Password: {g_pass}
        
        Login to view your bill and request services.
        """
        mail.send(msg)
        print(f"SUCCESS: Welcome email sent to {new_guest.email}")
        flash("Guest Checked-In & Credentials Emailed!", "success")
    except Exception as e:
        print(f"ERROR Sending Welcome Email: {e}")
        # If email fails, we still add the guest but warn the admin
        flash("Guest Added, but Email Failed. Check Console/Internet.", "warning")
        
    return redirect(url_for('dashboard', tab='guests'))

@app.route('/delete_guest/<int:guest_id>')
def delete_guest(guest_id):
    if session.get('role') != 'admin': return redirect(url_for('dashboard'))
    
    guest = Guest.query.get(guest_id)
    if guest:
        db.session.delete(guest)
        db.session.commit()
        flash("Guest removed successfully.", "success")
    else:
        flash("Guest not found.", "danger")
        
    return redirect(url_for('dashboard', tab='guests'))

@app.route('/add_service', methods=['POST'])
def add_service():
    guest_id = request.form.get('guest_id')
    guest = Guest.query.get(guest_id)
    item = Item(name=request.form.get('service_name'), price=float(request.form.get('price')), guest=guest)
    db.session.add(item)
    db.session.commit()
    flash("Service Added Successfully", "success")
    return redirect(url_for('dashboard', tab='guests'))

@app.route('/submit_query', methods=['POST'])
def submit_query():
    if session.get('role') == 'guest':
        guest_id = session['user_id']
        guest = Guest.query.get(guest_id)
        query = Query(details=request.form.get('details'), guest=guest)
        db.session.add(query)
        db.session.commit()
        flash("Issue Reported. Staff will look into it.", "info")
        return redirect(url_for('dashboard', tab='support'))
    
    return redirect(url_for('dashboard'))

@app.route('/resolve_query/<int:query_id>')
def resolve_query(query_id):
    if session.get('role') != 'admin': return redirect(url_for('dashboard'))
    
    query = Query.query.get(query_id)
    query.is_resolved = True
    db.session.commit()
    
    msg = Message("Issue Resolved - StaySync", sender=app.config['MAIL_USERNAME'], recipients=[query.guest.email])
    msg.body = f"Dear {query.guest.name},\n\nYour issue: '{query.details}' has been marked as resolved.\n\nRegards,\nStaySync Team"
    try:
        mail.send(msg)
        flash("Query Resolved & Guest Notified", "success")
    except Exception as e:
        print(f"ERROR Sending Resolution Email: {e}")
        flash("Query Resolved (Email Failed)", "warning")
        
    return redirect(url_for('dashboard', tab='queries'))

@app.route('/trigger_pdf/<type>/<int:guest_id>')
def trigger_pdf(type, guest_id):
    # Allowed: Admin OR the Guest themselves
    if session.get('role') == 'guest' and session.get('user_id') != guest_id:
        return "Unauthorized", 403

    guest = Guest.query.get(guest_id)
    if send_email_with_pdf(guest, type):
        flash(f"{type.capitalize()} sent to inbox!", "success")
    else:
        flash("Failed to send email. Check Console.", "danger")
    
    if session.get('role') == 'guest':
        return redirect(url_for('dashboard', tab='guide'))
    return redirect(url_for('dashboard', tab='guests'))

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True)