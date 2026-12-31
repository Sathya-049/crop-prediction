
from database import get_db_connection

from flask import (
    Flask,
    request,
    jsonify,
    render_template,
    session,
    redirect,
    flash,
    url_for,
    send_file
)
import os

from werkzeug.security import generate_password_hash, check_password_hash

import joblib
import pandas as pd
import secrets

from crop_recommendation import recommend_crops

from io import BytesIO
from functools import wraps

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "local-development-secret")
def ensure_admin_table():
    connection = get_db_connection()
    cursor = connection.cursor()

    try:
        if os.getenv("DATABASE_URL"):
            # PostgreSQL version
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS admin_users (
                    id BIGSERIAL PRIMARY KEY,
                    username VARCHAR(100) UNIQUE NOT NULL,
                    password_hash VARCHAR(255) NOT NULL
                )
            """)
        else:
            # Local MySQL version
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS admin_users (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    username VARCHAR(100) UNIQUE NOT NULL,
                    password_hash VARCHAR(255) NOT NULL
                )
            """)

        cursor.execute(
            "SELECT id FROM admin_users WHERE username = %s",
            ("admin",)
        )

        admin = cursor.fetchone()

        if not admin:
            password_hash = generate_password_hash("admin123")

            cursor.execute(
                """
                INSERT INTO admin_users (username, password_hash)
                VALUES (%s, %s)
                """,
                ("admin", password_hash)
            )

        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        cursor.close()
        connection.close()

# Load saved ML files
model = joblib.load("random_forest_model.pkl")
encoder = joblib.load("column_transformer.pkl")
scaler = joblib.load("scaler.pkl")


# HOME PAGE
@app.route("/")
def home():
    return render_template("index.html")






# ==========================================
# ADMIN LOGIN
# ==========================================

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        connection = None
        cursor = None

        try:
            # Ensure admin table exists
            ensure_admin_table()

            # Connect to database
            connection = get_db_connection()
            cursor = connection.cursor(dictionary=True)

            # Find admin account
            cursor.execute(
                """
                SELECT *
                FROM admin_users
                WHERE username = %s
                """,
                (username,)
            )

            admin = cursor.fetchone()

            # Verify password
            if admin and check_password_hash(
                admin["password_hash"], password
            ):

                session["admin"] = True
                session["username"] = username

                flash("Admin login successful!", "success")

                return redirect("/dashboard")

            else:
                flash("Invalid username or password.", "danger")

        except Exception as e:

            print("ADMIN LOGIN ERROR:", e)

            flash("Unable to login. Please try again.", "danger")

        finally:

            if cursor:
                cursor.close()

            if connection:
                connection.close()

    return render_template("login.html")


# ==========================================
# ADMIN LOGOUT
# ==========================================

@app.route("/logout")
def logout():

    session.pop("admin", None)
    session.pop("username", None)

    flash("Admin logged out successfully.", "success")

    return redirect("/login")




# CHANGE ADMIN PASSWORD
@app.route("/change-password", methods=["GET", "POST"])
def change_password():

    if not session.get("admin"):
        return redirect("/login")

    if request.method == "POST":

        current_password = request.form.get("current_password")
        new_password = request.form.get("new_password")
        confirm_password = request.form.get("confirm_password")

        if len(new_password) < 8:
            flash("New password must contain at least 8 characters.", "error")
            return redirect("/change-password")

        if new_password != confirm_password:
            flash("New passwords do not match.", "error")
            return redirect("/change-password")

        if current_password == new_password:
            flash("New password must be different.", "error")
            return redirect("/change-password")

        connection = None
        cursor = None

        try:
            ensure_admin_table()

            connection = get_db_connection()
            cursor = connection.cursor(dictionary=True)

            username = session.get("username", "admin")

            cursor.execute(
                "SELECT * FROM admin_users WHERE username = %s",
                (username,)
            )

            admin = cursor.fetchone()

            if not admin or not check_password_hash(
                admin["password_hash"], current_password
            ):
                flash("Current password is incorrect.", "error")
                return redirect("/change-password")

            new_hash = generate_password_hash(new_password)

            cursor.execute(
                "UPDATE admin_users SET password_hash = %s WHERE username = %s",
                (new_hash, username)
            )

            connection.commit()

            flash("Password changed successfully!", "success")
            return redirect("/change-password")

        except Exception as e:
            if connection:
                connection.rollback()

            print("PASSWORD CHANGE ERROR:", e)
            flash("Unable to change password. Please try again.", "error")

        finally:
            if cursor:
                cursor.close()
            if connection and connection.is_connected():
                connection.close()

    return render_template("change_password.html")


    # PREDICTION PAGE
@app.route("/prediction")
def prediction_page():
    return render_template("prediction.html")


# ADMIN DASHBOARD

# DYNAMIC ADMIN DASHBOARD
@app.route("/dashboard")
def dashboard():

    if not session.get("admin"):
        return redirect("/login")

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # Total Predictions
        cursor.execute("""
            SELECT COUNT(*) AS total
            FROM profit_predictions
        """)
        total_predictions = cursor.fetchone()["total"]

        # Profit Predictions
        cursor.execute("""
            SELECT COUNT(*) AS total
            FROM profit_predictions
            WHERE profit > 0
        """)
        profit_predictions = cursor.fetchone()["total"]

        # Loss Predictions
        cursor.execute("""
            SELECT COUNT(*) AS total
            FROM profit_predictions
            WHERE profit <= 0
        """)
        loss_predictions = cursor.fetchone()["total"]

        # Total Farmers
        cursor.execute("""
            SELECT COUNT(*) AS total
            FROM farmers
        """)
        total_farmers = cursor.fetchone()["total"]

        # Recent Prediction Activity
        cursor.execute("""
            SELECT crop, state, profit, created_at
            FROM profit_predictions
            ORDER BY id DESC
            LIMIT 5
        """)
        recent_predictions = cursor.fetchall()

        return render_template(
            "dashboard.html",
            total_farmers=total_farmers,
            total_predictions=total_predictions,
            profit_predictions=profit_predictions,
            loss_predictions=loss_predictions,
            recent_predictions=recent_predictions
        )

    except Exception as e:
        print("DASHBOARD DATABASE ERROR:", e)
        return f"Dashboard Database Error: {e}"

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# ML PREDICTION API

# ML PREDICTION API WITH MYSQL STORAGE
@app.route("/predict", methods=["POST"])
def predict():
    connection = None
    cursor = None

    try:
        data = request.get_json()

        if not data:
            return jsonify({"error": "No input data received"}), 400

        farmer_data = pd.DataFrame([{
            "Crop": data["crop"],
            "State": data["state"],
            "Cost of Cultivation (`/Hectare) A2+FL": float(data["cost_a2_fl"]),
            "Cost of Cultivation (`/Hectare) C2": float(data["cost_c2"]),
            "Cost of Production (`/Quintal) C2": float(data["production_cost"]),
            "Support price": float(data["support_price"])
        }])

        # Existing preprocessing and Random Forest model
        encoded_data = encoder.transform(farmer_data)
        scaled_data = scaler.transform(encoded_data)

        prediction = int(model.predict(scaled_data)[0])
        result = "Profit" if prediction == 1 else "Loss"

        # Save prediction in MySQL
        connection = get_db_connection()
        cursor = connection.cursor()

        sql = """
            INSERT INTO profit_predictions
            (crop, state, cost_a2_fl, cost_c2,
             production_cost, support_price, prediction, result)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """

        values = (
            data["crop"],
            data["state"],
            float(data["cost_a2_fl"]),
            float(data["cost_c2"]),
            float(data["production_cost"]),
            float(data["support_price"]),
            prediction,
            result
        )

        cursor.execute(sql, values)
        connection.commit()

        return jsonify({
            "prediction": prediction,
            "result": result,
            "message": "Prediction saved successfully!"
        })

    except Exception as e:
        if connection:
            connection.rollback()

        return jsonify({"error": str(e)}), 400

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# =====================================
# FARMER MANAGEMENT
# =====================================

from database import get_db_connection


# VIEW ALL FARMERS


# VIEW ALL FARMERS
@app.route("/farmers")
def farmers():
    if not session.get("admin"):
        return redirect("/login")

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("SELECT * FROM farmers ORDER BY id DESC")
        farmer_list = cursor.fetchall()

        print("TOTAL FARMERS:", len(farmer_list))

        return render_template("farmers.html", farmers=farmer_list)

    except Exception as e:
        print("FARMER DATABASE ERROR:", e)
        return f"Farmer Database Error: {e}"

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()

# ADD NEW FARMER
@app.route("/add_farmer", methods=["POST"])
def add_farmer():

    if not session.get("admin"):
        return redirect("/login")

    name = request.form.get("name", "").strip()
    phone = request.form.get("phone", "").strip()
    email = request.form.get("email", "").strip()
    address = request.form.get("address", "").strip()
    village = request.form.get("village", "").strip()
    district = request.form.get("district", "").strip()
    state = request.form.get("state", "").strip()
    land_area = request.form.get("land_area", "").strip()

    if not name or not phone or not state or not district:
        return "Please fill all required fields."

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        sql = """
            INSERT INTO farmers
            (name, phone, email, address, village,
             district, state, land_area)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """

        values = (
            name,
            phone,
            email,
            address,
            village,
            district,
            state,
            float(land_area) if land_area else None
        )

        cursor.execute(sql, values)
        connection.commit()

        return redirect("/farmers")

    except Exception as e:
        if connection:
            connection.rollback()
        return f"Unable to add farmer: {e}"

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# EDIT FARMER
@app.route("/edit_farmer/<int:farmer_id>")
def edit_farmer(farmer_id):

    if not session.get("admin"):
        return redirect("/login")

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute(
        "SELECT * FROM farmers WHERE id = %s",
        (farmer_id,)
    )

    farmer = cursor.fetchone()

    cursor.close()
    connection.close()

    if farmer is None:
        return "Farmer not found"

    return render_template("edit_farmer.html", farmer=farmer)


# UPDATE FARMER
@app.route("/update_farmer/<int:farmer_id>", methods=["POST"])
def update_farmer(farmer_id):

    if not session.get("admin"):
        return redirect("/login")

    name = request.form.get("name", "").strip()
    phone = request.form.get("phone", "").strip()
    email = request.form.get("email", "").strip()
    address = request.form.get("address", "").strip()
    village = request.form.get("village", "").strip()
    district = request.form.get("district", "").strip()
    state = request.form.get("state", "").strip()
    land_area = request.form.get("land_area", "").strip()

    if not name or not phone or not district or not state:
        return "Please fill all required fields."

    connection = get_db_connection()
    cursor = connection.cursor()

    try:
        sql = """
            UPDATE farmers
            SET name=%s, phone=%s, email=%s, address=%s,
                village=%s, district=%s, state=%s, land_area=%s
            WHERE id=%s
        """

        values = (
            name, phone, email, address, village,
            district, state,
            float(land_area) if land_area else None,
            farmer_id
        )

        cursor.execute(sql, values)
        connection.commit()

        return redirect("/farmers")

    except Exception as e:
        connection.rollback()
        return f"Unable to update farmer: {e}"

    finally:
        cursor.close()
        connection.close()



@app.route("/delete_farmer/<int:farmer_id>", methods=["POST"])
def delete_farmer(farmer_id):
    if not session.get("admin"):
        return redirect("/login")

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute(
            "DELETE FROM farmers WHERE id = %s",
            (farmer_id,)
        )

        connection.commit()
        return redirect("/farmers")

    except Exception as e:
        if connection:
            connection.rollback()
        return f"Unable to delete farmer: {e}"

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()





@app.route("/history")
def history():
    if not session.get("admin"):
        return redirect("/login")

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT id, crop, state, result, created_at
            FROM profit_predictions
            ORDER BY id DESC
        """)

        predictions = cursor.fetchall()

        return render_template(
            "history.html",
            predictions=predictions
        )

    except Exception as e:
        print("HISTORY DATABASE ERROR:", e)
        return f"History Database Error: {e}"

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()




@app.route("/delete_prediction/<int:prediction_id>", methods=["POST"])
def delete_prediction(prediction_id):
    if not session.get("admin"):
        return redirect("/login")

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute(
            "DELETE FROM profit_predictions WHERE id = %s",
            (prediction_id,)
        )

        connection.commit()

        return redirect("/history")

    except Exception as e:
        if connection:
            connection.rollback()

        return f"Unable to delete prediction: {e}"

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()
            

# CROP SUGGESTION
@app.route("/crop-suggestion", methods=["GET", "POST"])
def crop_suggestion():

    if not session.get("admin"):
        return redirect("/login")

    recommendations = []
    error = None

    if request.method == "POST":

        try:
            state = request.form.get("state", "").strip()
            district = request.form.get("district", "").strip()
            soil_type = request.form.get("soil_type", "")
            rainfall = float(request.form.get("rainfall", ""))
            temperature = float(request.form.get("temperature", ""))

            if not state or not district:
                raise ValueError("Please enter state and district.")

            if soil_type not in ["Loamy", "Sandy", "Clay", "Black", "Any"]:
                raise ValueError("Please select a valid soil type.")

            if not 0 <= rainfall <= 5000:
                raise ValueError("Rainfall must be between 0 and 5000 mm.")

            if not -5 <= temperature <= 60:
                raise ValueError("Enter a valid temperature.")

            recommendations = recommend_crops(
                soil_type,
                rainfall,
                temperature
            )

            if not recommendations:
                error = "No suitable crops found for these inputs."

        except ValueError as e:
            error = str(e)

        except Exception as e:
            print("CROP SUGGESTION ERROR:", e)
            error = "Something went wrong. Please check your inputs."

    return render_template(
        "crop_suggestion.html",
        recommendations=recommendations,
        error=error
    )


# CROP PROFIT COMPARISON
@app.route("/crop-profit-comparison", methods=["GET", "POST"])
def crop_profit_comparison():

    if not session.get("admin"):
        return redirect("/login")

    results = []
    error = None
    best_crop = None

    if request.method == "POST":

        connection = None
        cursor = None

        try:
            for i in range(1, 4):

                crop = request.form.get(f"crop_{i}", "").strip()
                yield_value = request.form.get(f"yield_{i}", "").strip()
                cost_value = request.form.get(f"cost_{i}", "").strip()
                price_value = request.form.get(f"price_{i}", "").strip()

                if not any([crop, yield_value, cost_value, price_value]):
                    continue

                if not all([crop, yield_value, cost_value, price_value]):
                    raise ValueError(
                        f"Please complete all fields for option {i}."
                    )

                if len(crop) > 100:
                    raise ValueError("Crop name is too long.")

                production = float(yield_value)
                cultivation_cost = float(cost_value)
                selling_price = float(price_value)

                if not all(map(lambda x: x == x and abs(x) != float("inf"),
                               [production, cultivation_cost, selling_price])):
                    raise ValueError("Please enter valid numbers.")

                if production <= 0 or cultivation_cost < 0 or selling_price < 0:
                    raise ValueError("Enter valid positive yield and non-negative cost and price.")

                if production > 100000 or cultivation_cost > 100000000 or selling_price > 1000000:
                    raise ValueError("One of the entered values is too large.")

                revenue = production * selling_price
                profit = revenue - cultivation_cost

                results.append({
                    "crop": crop,
                    "yield": production,
                    "cost": cultivation_cost,
                    "price": selling_price,
                    "revenue": revenue,
                    "profit": profit
                })

            if len(results) < 2:
                raise ValueError("Enter at least two crops to compare.")

            best_crop = max(results, key=lambda item: item["profit"])

            results.sort(
                key=lambda item: item["profit"],
                reverse=True
            )

            # SAVE COMPARISON IN MYSQL
            comparison_ref = secrets.token_hex(8)

            connection = get_db_connection()
            cursor = connection.cursor()

            for item in results:
                cursor.execute("""
                    INSERT INTO crop_comparisons
                    (comparison_ref, crop, expected_yield,
                     cultivation_cost, selling_price, revenue, profit)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                """, (
                    comparison_ref,
                    item["crop"],
                    item["yield"],
                    item["cost"],
                    item["price"],
                    item["revenue"],
                    item["profit"]
                ))

            connection.commit()

        except ValueError as e:
            error = str(e)
            results = []
            best_crop = None

        except Exception as e:
            if connection:
                connection.rollback()

            print("CROP COMPARISON ERROR:", e)
            error = "Unable to save comparison. Check database connection."
            results = []
            best_crop = None

        finally:
            if cursor:
                cursor.close()

            if connection and connection.is_connected():
                connection.close()

    return render_template(
        "crop_profit_comparison.html",
        results=results,
        error=error,
        best_crop=best_crop
    )


# CROP COMPARISON HISTORY
@app.route("/crop-comparison-history")
def crop_comparison_history():

    if not session.get("admin"):
        return redirect("/login")

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT comparison_ref,
                   COUNT(*) AS crop_count,
                   MAX(created_at) AS created_at,
                   MAX(profit) AS highest_profit
            FROM crop_comparisons
            GROUP BY comparison_ref
            ORDER BY MAX(created_at) DESC
        """)

        comparisons = cursor.fetchall()

        return render_template(
            "crop_comparison_history.html",
            comparisons=comparisons
        )

    except Exception as e:
        print("COMPARISON HISTORY ERROR:", e)
        return f"Unable to load comparison history: {e}"

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# VIEW ONE COMPARISON
@app.route("/crop-comparison-details/<comparison_ref>")
def crop_comparison_details(comparison_ref):

    if not session.get("admin"):
        return redirect("/login")

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT *
            FROM crop_comparisons
            WHERE comparison_ref = %s
            ORDER BY profit DESC
        """, (comparison_ref,))

        crops = cursor.fetchall()

        if not crops:
            return "Comparison not found.", 404

        return render_template(
            "crop_comparison_details.html",
            crops=crops
        )

    except Exception as e:
        print("COMPARISON DETAILS ERROR:", e)
        return f"Unable to load comparison: {e}"

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# DELETE A COMPLETE COMPARISON
@app.route("/delete-crop-comparison/<comparison_ref>", methods=["POST"])
def delete_crop_comparison(comparison_ref):

    if not session.get("admin"):
        return redirect("/login")

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute("""
            DELETE FROM crop_comparisons
            WHERE comparison_ref = %s
        """, (comparison_ref,))

        connection.commit()

        return redirect("/crop-comparison-history")

    except Exception as e:
        if connection:
            connection.rollback()

        print("DELETE COMPARISON ERROR:", e)
        return "Unable to delete comparison."

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()



# DOWNLOAD CROP COMPARISON PDF
@app.route("/download-crop-comparison/<comparison_ref>")
def download_crop_comparison(comparison_ref):

    if not session.get("admin"):
        return redirect("/login")

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT crop, expected_yield, cultivation_cost,
                   selling_price, revenue, profit, created_at
            FROM crop_comparisons
            WHERE comparison_ref = %s
            ORDER BY profit DESC
        """, (comparison_ref,))

        crops = cursor.fetchall()

        if not crops:
            return "Comparison not found.", 404

        best_crop = max(crops, key=lambda item: float(item["profit"]))

        # Create PDF in memory
        buffer = BytesIO()

        pdf = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            rightMargin=18 * mm,
            leftMargin=18 * mm,
            topMargin=20 * mm,
            bottomMargin=20 * mm
        )

        styles = getSampleStyleSheet()
        elements = []

        elements.append(
            Paragraph("FarmPredict", styles["Title"])
        )

        elements.append(
            Paragraph("Crop Profit Comparison Report", styles["Heading2"])
        )

        elements.append(Spacer(1, 12))

        elements.append(
            Paragraph(
                "Comparison Reference: " + comparison_ref,
                styles["Normal"]
            )
        )

        elements.append(
            Paragraph(
                "Report Date: " + str(crops[0]["created_at"]),
                styles["Normal"]
            )
        )

        elements.append(Spacer(1, 18))

        # Crop comparison table
        data = [[
            "Crop",
            "Yield (Q/ha)",
            "Price (Rs/Q)",
            "Revenue (Rs)",
            "Cost (Rs)",
            "Profit/Loss (Rs)"
        ]]

        for item in crops:
            data.append([
                item["crop"],
                f'{float(item["expected_yield"]):.2f}',
                f'{float(item["selling_price"]):.2f}',
                f'{float(item["revenue"]):.2f}',
                f'{float(item["cultivation_cost"]):.2f}',
                f'{float(item["profit"]):.2f}'
            ])

        table = Table(
            data,
            repeatRows=1,
            colWidths=[27*mm, 25*mm, 25*mm, 28*mm, 27*mm, 30*mm]
        )

        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#176b3e")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 7),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1),
             [colors.white, colors.HexColor("#edf6ef")]),
            ("TOPPADDING", (0, 0), (-1, -1), 8),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8)
        ]))

        elements.append(table)
        elements.append(Spacer(1, 20))

        elements.append(
            Paragraph("Highest Estimated Profit", styles["Heading2"])
        )

        elements.append(
            Paragraph(
                f'Best crop: {best_crop["crop"]}',
                styles["Normal"]
            )
        )

        elements.append(
            Paragraph(
                f'Estimated profit: Rs. {float(best_crop["profit"]):,.2f} per hectare',
                styles["Normal"]
            )
        )

        elements.append(Spacer(1, 20))

        elements.append(
            Paragraph(
                "Disclaimer: This report contains estimates based on "
                "user-entered yield, cultivation cost and selling price. "
                "Actual agricultural returns may vary due to weather, "
                "market prices, labour, transport and other expenses.",
                styles["Italic"]
            )
        )

        pdf.build(elements)

        buffer.seek(0)

        return send_file(
            buffer,
            as_attachment=True,
            download_name="FarmPredict_Crop_Comparison.pdf",
            mimetype="application/pdf"
        )

    except Exception as e:
        print("PDF GENERATION ERROR:", e)
        return "Unable to generate PDF report.", 500

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# MARKET PRICE MANAGEMENT

@app.route("/market-prices")
def market_prices():

    if not session.get("admin"):
        return redirect("/login")

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute("""
        SELECT * FROM market_prices
        ORDER BY price_date DESC, id DESC
    """)

    prices = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template("market_prices.html", prices=prices)


@app.route("/add-market-price", methods=["POST"])
def add_market_price():

    if not session.get("admin"):
        return redirect("/login")

    crop = request.form.get("crop", "").strip()
    state = request.form.get("state", "").strip()
    market = request.form.get("market", "").strip()
    price_date = request.form.get("price_date", "").strip()

    try:
        min_price = float(request.form.get("min_price", 0))
        max_price = float(request.form.get("max_price", 0))
        modal_price = float(request.form.get("modal_price", 0))

        if not all([crop, state, market, price_date]):
            flash("Please fill all fields.", "error")
            return redirect("/market-prices")

        if not all(map(lambda x: x > 0 and x < float("inf"), [
            min_price, max_price, modal_price
        ])):
            flash("Prices must be positive numbers.", "error")
            return redirect("/market-prices")

        if min_price > modal_price or modal_price > max_price:
            flash("Modal price must be between minimum and maximum price.", "error")
            return redirect("/market-prices")

        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute("""
            INSERT INTO market_prices
            (crop, state, market, min_price, max_price,
             modal_price, price_date)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, (
            crop, state, market, min_price,
            max_price, modal_price, price_date
        ))

        connection.commit()

        flash("Market price added successfully!", "success")

    except ValueError:
        flash("Please enter valid price values.", "error")

    except Exception as e:
        if "connection" in locals():
            connection.rollback()
        print("MARKET PRICE ERROR:", e)
        flash("Unable to save market price.", "error")

    finally:
        if "cursor" in locals() and cursor:
            cursor.close()
        if "connection" in locals() and connection and connection.is_connected():
            connection.close()

    return redirect("/market-prices")


@app.route("/delete-market-price/<int:price_id>", methods=["POST"])
def delete_market_price(price_id):

    if not session.get("admin"):
        return redirect("/login")

    connection = get_db_connection()
    cursor = connection.cursor()

    cursor.execute(
        "DELETE FROM market_prices WHERE id = %s",
        (price_id,)
    )

    connection.commit()

    cursor.close()
    connection.close()

    flash("Market price deleted successfully!", "success")

    return redirect("/market-prices")



# EDIT MARKET PRICE
@app.route("/edit-market-price/<int:price_id>", methods=["GET", "POST"])
def edit_market_price(price_id):

    if not session.get("admin"):
        return redirect("/login")

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    if request.method == "POST":

        crop = request.form.get("crop", "").strip()
        state = request.form.get("state", "").strip()
        market = request.form.get("market", "").strip()
        price_date = request.form.get("price_date", "").strip()

        try:
            min_price = float(request.form.get("min_price", 0))
            max_price = float(request.form.get("max_price", 0))
            modal_price = float(request.form.get("modal_price", 0))

            if not all([crop, state, market, price_date]):
                raise ValueError("Please fill all fields.")

            if not all(0 < x < float("inf") for x in [
                min_price, max_price, modal_price
            ]):
                raise ValueError("Prices must be positive.")

            if not min_price <= modal_price <= max_price:
                raise ValueError(
                    "Modal price must be between minimum and maximum."
                )

            cursor.execute("""
                UPDATE market_prices
                SET crop=%s, state=%s, market=%s,
                    min_price=%s, max_price=%s,
                    modal_price=%s, price_date=%s
                WHERE id=%s
            """, (
                crop, state, market, min_price,
                max_price, modal_price, price_date, price_id
            ))

            connection.commit()
            flash("Market price updated successfully!", "success")

            cursor.close()
            connection.close()

            return redirect("/market-prices")

        except ValueError as e:
            flash(str(e), "error")

    cursor.execute(
        "SELECT * FROM market_prices WHERE id=%s",
        (price_id,)
    )

    price = cursor.fetchone()

    cursor.close()
    connection.close()

    if not price:
        return "Market price not found.", 404

    return render_template("edit_market_price.html", price=price)


# WHAT-IF SIMULATOR

# WHAT-IF SIMULATOR
@app.route("/what-if-simulator", methods=["GET", "POST"])
def what_if_simulator():

    import math

    result = None
    error = None

    if request.method == "POST":

        try:
            crop = request.form.get("crop", "").strip()

            cost = float(request.form.get("cost", 0))
            yield_qty = float(request.form.get("yield_qty", 0))
            price = float(request.form.get("price", 0))

            cost_change = float(request.form.get("cost_change", 0))
            yield_change = float(request.form.get("yield_change", 0))
            price_change = float(request.form.get("price_change", 0))

            values = [
                cost, yield_qty, price,
                cost_change, yield_change, price_change
            ]

            if not crop:
                raise ValueError("Please enter a crop name.")

            if not all(math.isfinite(v) for v in values):
                raise ValueError("Please enter valid numeric values.")

            if cost <= 0 or yield_qty <= 0 or price <= 0:
                raise ValueError(
                    "Cost, yield and selling price must be greater than zero."
                )

            if any(v < -100 or v > 1000 for v in
                   [cost_change, yield_change, price_change]):
                raise ValueError(
                    "Percentage changes must be between -100% and 1000%."
                )

            # ORIGINAL CALCULATION
            original_revenue = yield_qty * price
            original_profit = original_revenue - cost

            # APPLY CHANGES
            new_cost = cost * (1 + cost_change / 100)
            new_yield = yield_qty * (1 + yield_change / 100)
            new_price = price * (1 + price_change / 100)

            # NEW CALCULATION
            new_revenue = new_yield * new_price
            new_profit = new_revenue - new_cost

            profit_difference = new_profit - original_profit

            if original_profit != 0:
                profit_change_percentage = (
                    profit_difference / abs(original_profit)
                ) * 100
            else:
                profit_change_percentage = None

            result = {
                "crop": crop,
                "original_cost": cost,
                "original_yield": yield_qty,
                "original_price": price,
                "original_revenue": original_revenue,
                "original_profit": original_profit,
                "new_cost": new_cost,
                "new_yield": new_yield,
                "new_price": new_price,
                "new_revenue": new_revenue,
                "new_profit": new_profit,
                "profit_difference": profit_difference,
                "profit_change_percentage": profit_change_percentage,
                "cost_change": cost_change,
                "yield_change": yield_change,
                "price_change": price_change
            }

        except (ValueError, TypeError) as e:
            error = str(e) or "Please enter valid values."

    return render_template(
        "what_if_simulator.html",
        result=result,
        error=error
    )







print(app.url_map)


# ==========================================
# FARMER REGISTRATION
# ==========================================

@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        username = request.form.get("username", "").strip()
        mobile = request.form.get("mobile", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not name or not username or not mobile or not password or not confirm_password:
            flash("Please fill in all fields.", "danger")
            return redirect(url_for("register"))

        if len(password) < 8:
            flash("Password must be at least 8 characters.", "danger")
            return redirect(url_for("register"))

        if password != confirm_password:
            flash("Passwords do not match.", "danger")
            return redirect(url_for("register"))

        conn = None
        cursor = None

        try:
            conn = get_db_connection()
            cursor = conn.cursor()

            cursor.execute(
                "SELECT id FROM users WHERE username = %s",
                (username,)
            )

            if cursor.fetchone():
                flash("Username already exists. Please choose another.", "warning")
                return redirect(url_for("register"))

            hashed_password = generate_password_hash(password)

            cursor.execute(
                """
                INSERT INTO users (name, username, mobile, password)
                VALUES (%s, %s, %s, %s)
                """,
                (name, username, mobile, hashed_password)
            )

            conn.commit()

            flash("Account created successfully! Please login.", "success")
            return redirect(url_for("user_login"))

        except Exception as e:
            if conn:
                conn.rollback()

            print("REGISTRATION ERROR:", e)
            flash("Registration failed. Please try again.", "danger")

        finally:
            if cursor:
                cursor.close()
            if conn:
                conn.close()

    return render_template("register.html")


# ==========================================
# FARMER LOGIN
# ==========================================

@app.route("/user-login", methods=["GET", "POST"])
def user_login():

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if not username or not password:
            flash("Enter username and password.", "danger")
            return redirect(url_for("user_login"))

        conn = None
        cursor = None

        try:
            conn = get_db_connection()
            cursor = conn.cursor()

            cursor.execute(
                """
                SELECT id, name, password
                FROM users
                WHERE username = %s
                """,
                (username,)
            )

            user = cursor.fetchone()

            if user and check_password_hash(user[2], password):

                session.pop("admin_id", None)

                session["user_id"] = user[0]
                session["user_name"] = user[1]

                flash("Login successful. Welcome!", "success")
                return redirect(url_for("user_dashboard"))

            else:
                flash("Invalid username or password.", "danger")

        except Exception as e:
            print("USER LOGIN ERROR:", e)
            flash("Login failed. Please try again.", "danger")

        finally:
            if cursor:
                cursor.close()
            if conn:
                conn.close()

    return render_template("user_login.html")


# ==========================================
# FARMER DASHBOARD
# ==========================================

@app.route("/user-dashboard")
def user_dashboard():

    if "user_id" not in session:
        flash("Please login to continue.", "warning")
        return redirect(url_for("user_login"))

    return render_template(
        "user_dashboard.html",
        username=session.get("user_name")
    )


# ==========================================
# FARMER LOGOUT
# ==========================================

@app.route("/user-logout")
def user_logout():

    session.pop("user_id", None)
    session.pop("user_name", None)

    flash("You have logged out successfully.", "success")

    return redirect(url_for("user_login"))



if __name__ == "__main__":
    app.run(debug=True, port=5000)
