import zipfile
import shutil
from io import BytesIO
from flask import send_file
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Image as RLImage
)

from dotenv import load_dotenv
load_dotenv()

from reportlab.lib.styles import getSampleStyleSheet
import csv
from PIL import Image
from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    Response,
    send_file
)
from flask_login import (
    LoginManager,
    login_user,
    login_required,
    logout_user,
    current_user
)
from werkzeug.security import generate_password_hash, check_password_hash
from models.models import db, User, QRCode, ScanHistory
import qrcode
import uuid
import os
from sqlalchemy.engine import URL
import cv2




app = Flask(__name__)
os.makedirs("static/qr_codes", exist_ok=True)
os.makedirs("static/uploads", exist_ok=True)

app.config["SECRET_KEY"] = os.environ.get(
    "SECRET_KEY", "mysecretkey"
)

if os.environ.get("TIDB_HOST"):
    database_url = URL.create(
        drivername="mysql+pymysql",
        username=os.environ["TIDB_USER"],
        password=os.environ["TIDB_PASSWORD"],
        host=os.environ["TIDB_HOST"],
        port=int(os.environ.get("TIDB_PORT", "4000")),
        database=os.environ["TIDB_DB_NAME"],
    )

    app.config["SQLALCHEMY_DATABASE_URI"] = database_url

    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
        "pool_recycle": 300,
        "pool_pre_ping": True,
        "connect_args": {
            "ssl_verify_cert": True,
            "ssl_verify_identity": True,
            "ssl_ca": os.path.join(
                os.path.dirname(os.path.abspath(__file__)),
                "isrgrootx1.pem"
            ),
        },
    }

else:
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///app.db"

app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False


db.init_app(app)

login_manager = LoginManager()
login_manager.init_app(app)

login_manager.login_view = "login"


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


with app.app_context():
    db.create_all()


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        username = request.form.get("username")
        email = request.form.get("email")
        password = request.form.get("password")

        existing_user = User.query.filter_by(email=email).first()

        if existing_user:
            flash("Email already exists", "danger")
            return redirect(url_for("register"))

        hashed_password = generate_password_hash(password)

        new_user = User(
            username=username,
            email=email,
            password=hashed_password
        )

        db.session.add(new_user)
        db.session.commit()

        flash("Registration successful. Please login.", "success")
        return redirect(url_for("login"))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form.get("email")
        password = request.form.get("password")

        user = User.query.filter_by(email=email).first()

        if not user:
            flash("User not found", "danger")
            return redirect(url_for("login"))

        if check_password_hash(user.password, password):

            login_user(user)

            flash("Login successful", "success")

            return redirect(url_for("dashboard"))

        flash("Invalid Password", "danger")
        return redirect(url_for("login"))

    return render_template("login.html")


@app.route("/dashboard")
@login_required
def dashboard():

    total_qrs = QRCode.query.filter_by(
        user_id=current_user.id
    ).count()

    total_scans = ScanHistory.query.filter_by(
        user_id=current_user.id
    ).count()

    latest_qr = QRCode.query.filter_by(
        user_id=current_user.id
    ).order_by(
        QRCode.id.desc()
    ).first()

    latest_scan = ScanHistory.query.filter_by(
        user_id=current_user.id
    ).order_by(
        ScanHistory.id.desc()
    ).first()

    work_count = QRCode.query.filter_by(
         user_id=current_user.id,
        category="Work"
    ).count()

    personal_count = QRCode.query.filter_by(
        user_id=current_user.id,
        category="Personal"
    ).count()

    business_count = QRCode.query.filter_by(
        user_id=current_user.id,
        category="Business"
    ).count()

    social_count = QRCode.query.filter_by(
        user_id=current_user.id,
        category="Social"
    ).count()

    general_count = QRCode.query.filter_by(
        user_id=current_user.id,
        category="General"
    ).count()

    categories_used = QRCode.query.filter_by(
    user_id=current_user.id
    ).count()

    category_counts = {
        "Work": work_count,
        "Personal": personal_count,
        "Business": business_count,
        "Social": social_count,
        "General": general_count
    }

    most_used_category = max(
        category_counts,
        key=category_counts.get
    )

    if max(category_counts.values()) == 0:
        most_used_category = "No Data"

    return render_template(
        "dashboard.html",
        username=current_user.username,
        total_qrs=total_qrs,
        total_scans=total_scans,
        latest_qr=latest_qr,
        latest_scan=latest_scan,
        work_count=work_count,
        personal_count=personal_count,
        business_count=business_count,
        social_count=social_count,
        general_count=general_count,
        most_used_category=most_used_category,
        categories_used=categories_used
    )
    most_used_category = db.session.query(
        QRCode.category,
        db.func.count(QRCode.id)
    ).filter_by(
        user_id=current_user.id
    ).group_by(
        QRCode.category
    ).order_by(
        db.func.count(QRCode.id).desc()
    ).first()

    if most_used_category:
        most_used_category = most_used_category[0]
    else:
        most_used_category = "No Data"

    total_categories = db.session.query(
        QRCode.category
    ).filter_by(
        user_id=current_user.id
    ).distinct().count()
    categories_used = QRCode.query.filter_by(
        user_id=current_user.id
    ).with_entities(
        QRCode.category
    ).distinct().count()
    


@app.route("/generate", methods=["POST"])
@login_required
def generate():

    qr_text = request.form.get("qr_text")   
    category = request.form.get("category")
    qr_color = request.form.get("qr_color")
    logo_file = request.files.get("logo")


    filename = f"{uuid.uuid4()}.png"

    filepath = f"static/qr_codes/{filename}"

    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_H,
        box_size=10,
        border=5
    )

    qr.add_data(qr_text)
    qr.make(fit=True)

    img = qr.make_image(
    fill_color=qr_color,
    back_color="white"
    )

    img.save(filepath)

    img = img.convert("RGB")

    if logo_file and logo_file.filename != "":

        os.makedirs(
            os.path.join("static", "logos"),
            exist_ok=True
        )
            
        logo_path = os.path.join(
            "static",
            "logos",
            logo_file.filename
        )

        logo_file.save(logo_path)

        qr_image = Image.open(filepath)

        logo = Image.open(logo_path).convert("RGBA")

        logo_size = qr_image.size[0] // 10

        logo = logo.resize(
            (logo_size, logo_size)
        )


        position = (
            (qr_image.size[0] - logo_size) // 2,
            (qr_image.size[1] - logo_size) // 2
        )

        qr_image = qr_image.convert("RGBA")

        qr_image.paste(
        logo,
        position,
        logo    
        )

        qr_image.save(filepath)
    else:

        img.save(filepath)
        
    qr_record = QRCode(
    qr_text=qr_text,
    image_name=filename,
    category=category,
    user_id=current_user.id
    )

    db.session.add(qr_record)
    db.session.commit()

    return render_template(
        "qr_result.html",
        filename=filename
    )


@app.route("/history")
@login_required
def history():

    search_query = request.args.get("search", "")

    category = request.args.get("category", "")

    qr_codes = QRCode.query.filter(
        QRCode.user_id == current_user.id,
        QRCode.qr_text.contains(search_query),
        QRCode.category.contains(category)
    ).order_by(
        QRCode.id.desc()
    ).all()

    return render_template(
        "history.html",
        qr_codes=qr_codes,
        search_query=search_query,
        category=category
    )

@app.route("/edit/<int:qr_id>", methods=["GET", "POST"])
@login_required
def edit_qr(qr_id):

    qr = QRCode.query.filter_by(
        id=qr_id,
        user_id=current_user.id
    ).first()

    if not qr:
        return "QR Not Found"

    if request.method == "POST":

        qr.qr_text = request.form.get("qr_text")
        qr.category = request.form.get("category")

        db.session.commit()

        flash("QR Updated Successfully", "success")

        return redirect(url_for("history"))

    return render_template(
        "edit_qr.html",
        qr=qr
    )

@app.route("/delete/<int:qr_id>")
@login_required
def delete_qr(qr_id):

    qr = QRCode.query.filter_by(
        id=qr_id,
        user_id=current_user.id
    ).first()

    if not qr:
        return "QR Code Not Found"

    image_path = os.path.join(
        "static",
        "qr_codes",
        qr.image_name
    )

    if os.path.exists(image_path):
        os.remove(image_path)

    db.session.delete(qr)
    db.session.commit()

    return redirect(url_for("history"))


@app.route("/scan-image", methods=["GET", "POST"])
@login_required
def scan_image():

    if request.method == "POST":

        file = request.files.get("qr_image")

        if not file:
            flash("Please select an image", "danger")
            return redirect(url_for("scan_image"))

        filename = file.filename

        filepath = os.path.join(
            "static",
            "uploads",
            filename
        )

        file.save(filepath)

        image = cv2.imread(filepath)

        detector = cv2.QRCodeDetector()

        qr_data, points, _ = detector.detectAndDecode(image)

        if not qr_data:

            flash("No QR code found in image", "danger")

            return render_template(
                "scan_result.html",
                result=None
            )

        new_scan = ScanHistory(
            scanned_text=qr_data,
            user_id=current_user.id
        )

        db.session.add(new_scan)
        db.session.commit()

        return render_template(
            "scan_result.html",
            result=qr_data
        )

    return render_template("scan_image.html")
    

@app.route("/scan-camera")
@login_required
def scan_camera():

    return render_template(
        "scan_camera.html"
    )


@app.route("/scan-history")
@login_required
def scan_history():

    scans = ScanHistory.query.filter_by(
        user_id=current_user.id
    ).all()

    return render_template(
        "scan_history.html",
        scans=scans
    )

@app.route("/export-history")
@login_required
def export_history():

    qr_codes = QRCode.query.filter_by(
        user_id=current_user.id
    ).all()

    def generate():

        data = [["ID", "QR Text"]]

        for qr in qr_codes:

            data.append([
                qr.id,
                qr.qr_text
            ])

        for row in data:
            yield ",".join(map(str, row)) + "\n"

    return Response(
        generate(),
        mimetype="text/csv",
        headers={
            "Content-Disposition":
            "attachment; filename=qr_history.csv"
        }
    )

@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():

    if request.method == "POST":

        current_user.username = request.form.get("username")

        current_user.email = request.form.get("email")

        db.session.commit()

        flash("Profile updated successfully", "success")

        return redirect(url_for("profile"))

    total_qrs = QRCode.query.filter_by(
        user_id=current_user.id
    ).count()

    total_scans = ScanHistory.query.filter_by(
        user_id=current_user.id
    ).count()

    return render_template(
        "profile.html",
        total_qrs=total_qrs,
        total_scans=total_scans
    )

@app.route("/bulk-qr")
@login_required
def bulk_qr():

    return render_template(
        "bulk_qr.html"
    )

@app.route("/bulk-generate", methods=["POST"])
@login_required
def bulk_generate():

    csv_file = request.files.get("csv_file")

    if not csv_file:

        flash("Please upload a CSV file", "danger")

        return redirect(url_for("bulk_qr"))

    csv_data = csv_file.read().decode("utf-8").splitlines()

    reader = csv.reader(csv_data)

    next(reader, None)

    count = 0

    for row in reader:

        if not row:
            continue

        qr_text = row[0]

        filename = f"{uuid.uuid4()}.png"

        filepath = os.path.join(
            "static",
            "qr_codes",
            filename
        )

        img = qrcode.make(qr_text)

        img.save(filepath)

        qr_record = QRCode(
            qr_text=qr_text,
            image_name=filename,
            category="Bulk",
            user_id=current_user.id
        )

        db.session.add(qr_record)

        count += 1

    db.session.commit()

    flash(
        f"{count} QR Codes Generated Successfully",
        "success"
    )

    return redirect(url_for("history"))


@app.route("/export-pdf")
@login_required
def export_pdf():

    pdf_path = "qr_report.pdf"

    doc = SimpleDocTemplate(pdf_path)

    styles = getSampleStyleSheet()

    elements = []

    elements.append(
        Paragraph(
            "Smart QR Platform Report",
            styles["Title"]
        )
    )

    elements.append(Spacer(1, 20))

    qr_codes = QRCode.query.filter_by(
        user_id=current_user.id
    ).all()

    for qr in qr_codes:

        elements.append(
            Paragraph(
                f"<b>QR ID:</b> {qr.id}",
                styles["Normal"]
            )
        )

        elements.append(
            Paragraph(
                f"<b>Category:</b> {qr.category}",
                styles["Normal"]
            )
        )

        elements.append(
            Paragraph(
                f"<b>Text:</b> {qr.qr_text}",
                styles["Normal"]
            )
        )

        image_path = os.path.join(
            "static",
            "qr_codes",
            qr.image_name
        )

        if os.path.exists(image_path):

            qr_img = RLImage(
                image_path,
                width=120,
                height=120
            )

            elements.append(qr_img)

        elements.append(Spacer(1, 20))

    doc.build(elements)

    return send_file(
        pdf_path,
        as_attachment=True
    )

@app.route("/download-all-qrs")
@login_required
def download_all_qrs():

    memory_file = BytesIO()

    with zipfile.ZipFile(
        memory_file,
        "w",
        zipfile.ZIP_DEFLATED
    ) as zf:

        qr_codes = QRCode.query.filter_by(
            user_id=current_user.id
        ).all()

        for qr in qr_codes:

            file_path = os.path.join(
                "static",
                "qr_codes",
                qr.image_name
            )

            if os.path.exists(file_path):

                zf.write(
                    file_path,
                    arcname=qr.image_name
                )

    memory_file.seek(0)

    return send_file(
        memory_file,
        download_name="all_qr_codes.zip",
        as_attachment=True
    )


@app.route("/favorite/<int:qr_id>")
@login_required
def favorite_qr(qr_id):

    qr = QRCode.query.filter_by(
        id=qr_id,
        user_id=current_user.id
    ).first()

    if qr:

        qr.favorite = not qr.favorite

        db.session.commit()

    return redirect(url_for("history"))


@app.route("/logout")
@login_required
def logout():

    logout_user()

    flash("Logged out successfully", "info")

    return redirect(url_for("login"))


if __name__ == "__main__":
    app.run(debug=True)