from flask import Flask, render_template, request, redirect, session,flash
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
import os
from werkzeug.utils import secure_filename


app = Flask(__name__)
app.secret_key = "secret123"

UPLOAD_FOLDER = "static/uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

# ---------------- DATABASE CONNECTION ----------------
def get_db():
    conn = sqlite3.connect("database.db")
    conn.row_factory = sqlite3.Row
    return conn


# ---------------- INIT DATABASE ----------------
def init_db():
    conn = get_db()
    cur = conn.cursor()

    # USERS
    cur.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        phone TEXT UNIQUE,
        address TEXT,
        city TEXT,
        state TEXT,
        pincode TEXT,
        password TEXT,
        role TEXT
    )
    """)

    # SCRAP REQUESTS (GLOBAL)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS scrap_requests (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        scrap_type TEXT,
        quantity TEXT,
        address TEXT,
        pincode TEXT,
        status TEXT,
        image TEXT
    )
    """)

    # OFFERS
    cur.execute("""
    CREATE TABLE IF NOT EXISTS offers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        request_id INTEGER,
        dealer_id INTEGER,
        offered_price TEXT,
        status TEXT
    )
    """)

    # MATERIAL REQUESTS (NEW)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS material_requests (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        material_name TEXT,
        quantity TEXT,
        description TEXT,
        status TEXT,
        image TEXT
    )
    """)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS request_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id INTEGER,
    material TEXT,
    quantity TEXT,
    price TEXT,
    status TEXT,
    image TEXT
    )
    """)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS offer_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    offer_id INTEGER,
    material TEXT,
    price TEXT
)
    """)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS scrap_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id INTEGER,
    material TEXT,
    quantity TEXT,
    image TEXT
    )       
    """)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS sourcing_matches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id INTEGER,
    dealer_id INTEGER,
    status TEXT
    )       
    """)
    conn.commit()
    conn.close()


init_db()


# ---------------- HOME ----------------
@app.route("/")
def home():
    if "user_id" not in session:
        return redirect("/login")

    if session["role"] == "user":
        return redirect("/user")
    else:
        return redirect("/dealer")


# ---------------- REGISTER ----------------
@app.route("/register", methods=["POST"])
def register():
    data = request.form

    # SAFE GET
    name = data.get("name")
    phone = data.get("phone").strip()
    address = data.get("address")
    city = data.get("city").strip()
    state = data.get("state").strip()
    pincode = data.get("pincode").strip()
    role = data.get("role")
    password = data.get("password")
    confirm_password = data.get("confirm_password")

    # VALIDATION
    if not all([name, phone, address, city, state, pincode, role, password, confirm_password]):
        return render_template("login.html", error="All fields are required", show_register=True)

    if password != confirm_password:
        return render_template("login.html", error="Passwords do not match", show_register=True)

    conn = get_db()
    cur = conn.cursor()

    # CHECK PHONE
    cur.execute("SELECT * FROM users WHERE phone=?", (phone,))
    if cur.fetchone():
        return render_template("login.html", error="Phone already exists", show_register=True)

    hashed_password = generate_password_hash(password)

    try:
        cur.execute("""
        INSERT INTO users (name, phone, address, city, state, pincode, password, role)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            name, phone, address, city, state, pincode, hashed_password, role
        ))
        conn.commit()
    except Exception as e:
        return f"Error: {str(e)}"

    return redirect("/login")

# ---------------- LOGIN ----------------
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        phone = request.form["phone"]
        password = request.form["password"]

        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT * FROM users WHERE phone=?", (phone,))
        user = cur.fetchone()

        if user and check_password_hash(user["password"], password):
            session["user_id"] = user["id"]
            session["role"] = user["role"]
            session["name"] = user["name"]
            return redirect("/")
        else:
            flash("Incorrect Password or Phone Number", "error")
    return render_template("login.html")


# ---------------- LOGOUT ----------------
@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")


# ---------------- USER DASHBOARD ----------------
@app.route("/user")
def user_dashboard():
    if "user_id" not in session or session["role"] != "user":
        return redirect("/login")

    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
    SELECT * FROM scrap_requests 
    WHERE user_id=?
    """, (session["user_id"],))

    requests_raw = cur.fetchall()

    requests_data = []

    for r in requests_raw:
        cur.execute("""
            SELECT material, quantity,price,image
            FROM request_items 
            WHERE request_id=?
        """, (r["id"],))

        items = cur.fetchall()

        r_dict = dict(r)
        r_dict["items"] = [dict(i) for i in items]

        requests_data.append(r_dict)

    # TOTAL OFFERS
    cur.execute("""
        SELECT COUNT(*) as total
        FROM offers 
        JOIN scrap_requests ON offers.request_id = scrap_requests.id
        WHERE scrap_requests.user_id=?
    """, (session["user_id"],))
    total_offers = cur.fetchone()["total"]

    # EARNINGS (only accepted)
    cur.execute("""
        SELECT SUM(offered_price) as total
        FROM offers 
        JOIN scrap_requests ON offers.request_id = scrap_requests.id
        WHERE scrap_requests.user_id=? AND offers.status='accepted'
    """, (session["user_id"],))
    earnings = cur.fetchone()["total"] or 0
    return render_template("user.html",
                       requests=requests_data,
                       total_offers=total_offers,
                       earnings=earnings)

@app.route("/user_details/<int:user_id>")
def user_details(user_id):
    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
        SELECT name, phone, address, city, pincode 
        FROM users WHERE id=?
    """, (user_id,))

    user = cur.fetchone()

    return {"user": dict(user)}
# ---------------- ADD SCRAP ----------------
@app.route("/add", methods=["POST"])
def add_scrap():

    if "user_id" not in session or session.get("role") != "user":
        return redirect("/login")

    conn = get_db()
    cur = conn.cursor()

    # ---------------- GET FORM DATA ----------------
    materials = request.form.getlist("materials[]")
    quantities = request.form.getlist("quantities[]")
    images = request.files.getlist("images[]")
    address = request.form.get("address")
    units = request.form.getlist("units[]")

    if not materials or not quantities or not address:
        flash("All fields are required", "error")
        return redirect("/user")

    # ---------------- CLEAN ITEMS ----------------
    clean_items = []

    custom_materials = request.form.getlist("materials_custom[]")

    for m, q, u, cm in zip(materials, quantities, units, custom_materials):

        # 🔥 FIX: replace "custom"
        if m == "custom":
            m = cm.strip()

        if not m or not q:
            continue

        import re
        num = re.findall(r'\d+', q)

        if not num:
            continue

        q = num[0]

        if not q.isdigit() or int(q) <= 0:
            continue

        full_quantity = f"{q} {u}"

        clean_items.append((m.strip(), full_quantity))

    if not clean_items:
        flash("Enter valid material and quantity", "error")
        return redirect("/user")

    # ---------------- GET PINCODE ----------------
    cur.execute("SELECT pincode FROM users WHERE id=?", (session["user_id"],))
    user = cur.fetchone()

    if not user:
        flash("Session expired. Please login again.", "error")
        return redirect("/login")

    pincode = user["pincode"]

    # ---------------- INSERT MAIN REQUEST FIRST ----------------
    cur.execute("""
        INSERT INTO scrap_requests (user_id, scrap_type, quantity, address, pincode, status)
        VALUES (?, ?, ?, ?, ?, 'open')
    """, (
        session["user_id"],
        "multiple",
        "multiple",
        address,
        pincode
    ))

    req_id = cur.lastrowid

    # ---------------- IMAGE FOLDER ----------------
    upload_folder = "static/uploads"
    os.makedirs(upload_folder, exist_ok=True)

    # ---------------- INSERT ITEMS ----------------
    for i, (material, qty) in enumerate(clean_items):

        filename = None

        if i < len(images):
            img = images[i]

            if img and img.filename:
                filename = secure_filename(f"{req_id}_{i}_{img.filename}")
                img.save(os.path.join(upload_folder, filename))

        cur.execute("""
            INSERT INTO request_items (request_id, material, quantity, image)
            VALUES (?, ?, ?, ?)
        """, (req_id, material, qty, filename))

    conn.commit()

    flash("Scrap request added successfully", "success")
    return redirect("/user")

# ---------------- ADD MATERIAL REQUEST ----------------
@app.route("/add_material", methods=["POST"])
def add_material():
    if "user_id" not in session or session.get("role") != "user":
        return redirect("/login")

    material = request.form.get("material_name")
    custom = request.form.get("material_custom")
    quantity = request.form.get("quantity")
    description = request.form.get("description")

    # ✅ HANDLE CUSTOM
    if material == "custom":
        material = custom

    if not material or not quantity or not description:
        flash("All fields are required", "error")
        return redirect("/user")

    if not quantity.isdigit():
        flash("Invalid quantity", "error")
        return redirect("/user")

    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
        INSERT INTO material_requests (user_id, material_name, quantity, description, status)
        VALUES (?, ?, ?, ?, 'open')
    """, (session["user_id"], material, quantity, description))

    conn.commit()

    flash("Material request submitted", "success")
    return redirect("/user")

@app.route("/my_material_requests")
def my_material_requests():
    if "user_id" not in session:
        return redirect("/login")

    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
        SELECT * FROM material_requests
        WHERE user_id=?
    """, (session["user_id"],))

    data = cur.fetchall()
    return {"requests": [dict(d) for d in data]}

@app.route("/delete_offer/<int:id>")
def delete_offer(id):
    if "user_id" not in session:
        return redirect("/login")

    conn = get_db()
    cur = conn.cursor()

    cur.execute("DELETE FROM offers WHERE id=? AND dealer_id=?", (id, session["user_id"]))
    conn.commit()

    return redirect("/dealer")

@app.route("/request_items/<int:req_id>")
def get_request_items(req_id):
    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
        SELECT material, quantity, image 
        FROM request_items 
        WHERE request_id=?
    """, (req_id,))

    items = cur.fetchall()

    return {"items": [dict(i) for i in items]}
# ---------------- DEALER DASHBOARD (GLOBAL VIEW) ----------------
@app.route("/dealer")
def dealer_dashboard():
    if "user_id" not in session or session["role"] != "dealer":
        return redirect("/login")

    conn = get_db()
    cur = conn.cursor()

    # GET DEALER PINCODE
    cur.execute("SELECT pincode FROM users WHERE id=?", (session["user_id"],))
    dealer_pin = cur.fetchone()["pincode"]

    # GET REQUESTS
    cur.execute("""
        SELECT * FROM scrap_requests 
        WHERE status='open'
        ORDER BY 
            CASE WHEN pincode=? THEN 0 ELSE 1 END,
            id DESC
    """, (dealer_pin,))
    requests_data = cur.fetchall()

    # 🔥 ATTACH ITEMS
    full_requests = []
    for r in requests_data:
        cur.execute("""
            SELECT material, quantity, image
            FROM request_items
            WHERE request_id=?
        """, (r["id"],))

        items = cur.fetchall()
        r_dict = dict(r)
        r_dict["items"] = [dict(i) for i in items]

        full_requests.append(r_dict)

    # INVESTED
    cur.execute("""
        SELECT SUM(offered_price) as total
        FROM offers
        WHERE dealer_id=? AND status='accepted'
    """, (session["user_id"],))

    invested = cur.fetchone()["total"] or 0

    return render_template("dealer.html",
                           requests=full_requests,
                           invested=invested,
                           user=session["user_id"],
                           role=session["role"],
                           name=session["name"])


# ---------------- MAKE OFFER ----------------
@app.route("/offer/<int:req_id>", methods=["POST"])
def make_offer(req_id):
    if "user_id" not in session or session.get("role") != "dealer":
        return redirect("/login")

    conn = get_db()
    cur = conn.cursor()

    # check request still open
    cur.execute("SELECT status FROM scrap_requests WHERE id=?", (req_id,))
    status = cur.fetchone()

    if not status or status[0] != "open":
        flash("Request already closed", "error")
        return redirect("/dealer")

    # prevent duplicate
    cur.execute("""
        SELECT * FROM offers 
        WHERE request_id=? AND dealer_id=?
    """, (req_id, session["user_id"]))

    if cur.fetchone():
        flash("You already offered", "error")
        return redirect("/dealer")

    prices = request.form.getlist("prices[]")
    materials = request.form.getlist("materials[]")

    total_price = request.form.get("total_price")

    if not total_price or not total_price.isdigit():
        flash("Invalid total", "error")
        return redirect("/dealer")

    total_price = 0

    for p in prices:
        if not p.isdigit():
            flash("Invalid price", "error")
            return redirect("/dealer")
        total_price += int(p)

    # ✅ SINGLE INSERT ONLY
    cur.execute("""
        INSERT INTO offers (request_id, dealer_id, offered_price, status)
        VALUES (?, ?, ?, 'pending')
    """, (req_id, session["user_id"], total_price))

    offer_id = cur.lastrowid

    # save item-wise prices
    for mat, price in zip(materials, prices):
        cur.execute("""
            INSERT INTO offer_items (offer_id, material, price)
            VALUES (?, ?, ?)
        """, (offer_id, mat, price))

    conn.commit()

    flash("Offer submitted successfully", "success")
    return redirect("/dealer")

# ---------------- VIEW OFFERS ----------------
@app.route("/offers/<int:req_id>")
def view_offers(req_id):
    if "user_id" not in session:
        return {"offers": []}

    conn = get_db()
    cur = conn.cursor()

    # 🔒 SECURITY: If user → only own request
    if session.get("role") == "user":
        cur.execute("SELECT user_id FROM scrap_requests WHERE id=?", (req_id,))
        owner = cur.fetchone()

        if not owner or owner["user_id"] != session["user_id"]:
            return {"offers": []}

    # ✅ Fetch offers
    cur.execute("""
        SELECT 
            offers.*, 
            users.name, 
            users.phone, 
            users.address
        FROM offers 
        JOIN users ON offers.dealer_id = users.id
        WHERE request_id=?
    """, (req_id,))

    offers = cur.fetchall()
    # ✅ Fetch items for each offer
    result = []

    for o in offers:
        offer_dict = dict(o)

        cur.execute("SELECT material, price FROM offer_items WHERE offer_id=?", (o["id"],))
        items = cur.fetchall()

        offer_dict["items"] = [dict(i) for i in items]

        result.append(offer_dict)

    return {"offers": result}

@app.route("/sourcing_matches/<int:req_id>")
def sourcing_matches_view(req_id):

    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
        SELECT users.name, users.phone, users.address, users.city, users.pincode
        FROM sourcing_matches
        JOIN users ON users.id = sourcing_matches.dealer_id
        WHERE sourcing_matches.request_id=?
    """, (req_id,))

    data = cur.fetchall()

    return {"dealers": [dict(d) for d in data]}
# ---------------- ACCEPT OFFER (SECURE) ----------------
@app.route("/accept/<int:offer_id>/<int:req_id>")
def accept_offer(offer_id, req_id):

    # 🔒 AUTH CHECK
    if "user_id" not in session or session.get("role") != "user":
        return redirect("/login")

    conn = get_db()
    cur = conn.cursor()

    # 🔒 CHECK REQUEST STATUS
    cur.execute("SELECT status, user_id FROM scrap_requests WHERE id=?", (req_id,))
    req = cur.fetchone()

    if not req:
        flash("Request not found", "error")
        return redirect("/user")

    if req["status"] != "open":
        flash("Request already processed", "error")
        return redirect("/user")

    # 🔒 CHECK OWNERSHIP
    if req["user_id"] != session["user_id"]:
        flash("You are not allowed to accept this request", "error")
        return redirect("/user")

    # 🔒 CHECK OFFER BELONGS TO REQUEST
    cur.execute("SELECT request_id FROM offers WHERE id=?", (offer_id,))
    offer = cur.fetchone()

    if not offer or offer["request_id"] != req_id:
        flash("Invalid offer selected", "error")
        return redirect("/user")

    # ✅ STEP 1: ACCEPT SELECTED OFFER
    cur.execute("""
        UPDATE offers 
        SET status='accepted' 
        WHERE id=?
    """, (offer_id,))

    # ✅ STEP 2: REJECT ALL OTHER OFFERS
    cur.execute("""
        UPDATE offers 
        SET status='rejected'
        WHERE request_id=? AND id!=?
    """, (req_id, offer_id))

    # ✅ STEP 3: CLOSE REQUEST
    cur.execute("""
        UPDATE scrap_requests 
        SET status='closed' 
        WHERE id=?
    """, (req_id,))

    conn.commit()

    flash("✅ Offer accepted successfully!", "success")
    return redirect("/user")
@app.route("/i_have/<int:req_id>")
def i_have(req_id):

    if "user_id" not in session:
        return {"success": False}

    conn = get_db()
    cur = conn.cursor()

    # check existing
    cur.execute("""
        SELECT * FROM sourcing_matches
        WHERE request_id=? AND dealer_id=?
    """, (req_id, session["user_id"]))

    existing = cur.fetchone()

    if existing:
        # ❌ REMOVE (I DON'T HAVE)
        cur.execute("""
            DELETE FROM sourcing_matches
            WHERE request_id=? AND dealer_id=?
        """, (req_id, session["user_id"]))
    else:
        # ✅ ADD (I HAVE)
        cur.execute("""
            INSERT INTO sourcing_matches (request_id, dealer_id, status)
            VALUES (?, ?, 'active')
        """, (req_id, session["user_id"]))

    conn.commit()
    return {"success": True}
# ---------------- COLLECT (SECURE) ----------------
@app.route("/collect/<int:req_id>")
def collect(req_id):
    if "user_id" not in session or session.get("role") != "dealer":
        return redirect("/login")

    conn = get_db()
    cur = conn.cursor()

    # check accepted dealer
    cur.execute("""
    SELECT * FROM offers 
    WHERE request_id=? AND dealer_id=? AND status='accepted'
    """, (req_id, session["user_id"]))

    if not cur.fetchone():
        return "Not allowed"

    cur.execute("UPDATE scrap_requests SET status='collected' WHERE id=?", (req_id,))
    conn.commit()

    return redirect("/dealer")


# ---------------- MY OFFERS ----------------
@app.route("/my_offers")
def my_offers():
    if "user_id" not in session or session["role"] != "dealer":
        return redirect("/login")

    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
    SELECT offers.*, scrap_requests.address
    FROM offers
    JOIN scrap_requests ON offers.request_id = scrap_requests.id
    WHERE dealer_id=?
    """, (session["user_id"],))

    offers = cur.fetchall()

    result = []

    for o in offers:
        o_dict = dict(o)

        # ✅ FETCH ITEMS
        cur.execute("""
            SELECT material, price 
            FROM offer_items 
            WHERE offer_id=?
        """, (o["id"],))

        items = cur.fetchall()
        o_dict["items"] = [dict(i) for i in items]

        result.append(o_dict)

    return {"offers": result}


# ---------------- USERS FILTER ----------------
@app.route("/users_list")
def users_list():
    if "user_id" not in session or session["role"] != "dealer":
        return redirect("/login")

    state = request.args.get("state")
    city = request.args.get("city")
    pincode = request.args.get("pincode")

    conn = get_db()
    cur = conn.cursor()

    query = "SELECT * FROM users WHERE role='user'"
    params = []

    if state:
        query += " AND state=?"
        params.append(state)
    if city:
        query += " AND city=?"
        params.append(city)
    if pincode:
        query += " AND pincode=?"
        params.append(pincode)

    cur.execute(query, params)
    users = cur.fetchall()

    return {"users": [dict(u) for u in users]}


# ---------------- MATERIAL REQUESTS (VIEW FOR DEALER) ----------------
@app.route("/material_requests")
def material_requests():
    if "user_id" not in session or session.get("role") != "dealer":
        return redirect("/login")

    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
    SELECT material_requests.*, users.name 
    FROM material_requests
    JOIN users ON users.id = material_requests.user_id
    WHERE status='open'
    """)

    data = cur.fetchall()
    return {"requests": [dict(d) for d in data]}


# ---------------- RUN ----------------
if __name__ == "__main__":
    app.run(debug=True)