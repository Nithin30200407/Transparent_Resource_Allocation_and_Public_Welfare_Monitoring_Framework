from flask import Flask, render_template, request, redirect, url_for, session, flash
import mysql.connector
import pandas as pd
from anomaly_detector import detect_anomalies
from mysql.connector import Error
from flask_bcrypt import Bcrypt

from config import (
    MYSQL_HOST,
    MYSQL_USER,
    MYSQL_PASSWORD,
    MYSQL_DATABASE,
    MYSQL_PORT
)


app = Flask(__name__)

# Secret key for Flask sessions
app.secret_key = "change-this-secret-key"

bcrypt = Bcrypt(app)


def get_db_connection():

    try:

        connection = mysql.connector.connect(
            host=MYSQL_HOST,
            user=MYSQL_USER,
            password=MYSQL_PASSWORD,
            database=MYSQL_DATABASE,
            port=MYSQL_PORT
        )

        if connection.is_connected():
            return connection

    except Error as e:

        print("Database connection error:", e)

    return None


@app.route("/")
def home():

    if "user_id" in session:
        return redirect(url_for("dashboard"))

    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form["email"].strip()
        password = request.form["password"]

        connection = get_db_connection()

        if connection is None:

            flash(
                "Database connection failed.",
                "danger"
            )

            return render_template("login.html")


        cursor = connection.cursor(dictionary=True)

        query = """
            SELECT
                user_id,
                name,
                email,
                password_hash,
                role,
                beneficiary_id
            FROM users
            WHERE email = %s
        """

        cursor.execute(query, (email,))

        user = cursor.fetchone()

        cursor.close()
        connection.close()


        if user and bcrypt.check_password_hash(
            user["password_hash"],
            password
        ):

            session["user_id"] = user["user_id"]

            session["user_name"] = user["name"]

            session["role"] = user["role"]

            session["beneficiary_id"] = user["beneficiary_id"]


            # Beneficiary login

            if user["role"] == "BENEFICIARY":

                return redirect(
                    url_for("beneficiary_dashboard")
                )


            # Admin / Officer login

            return redirect(
                url_for("dashboard")
            )


        flash(
            "Invalid email or password.",
            "danger"
        )


    return render_template("login.html")

@app.route("/dashboard")
def dashboard():

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed."

    cursor = connection.cursor()

    # Total schemes
    cursor.execute(
        "SELECT COUNT(*) FROM schemes"
    )

    total_schemes = cursor.fetchone()[0]


    # Total budget
    cursor.execute(
        "SELECT COALESCE(SUM(allocated_budget), 0) FROM schemes"
    )

    total_budget = cursor.fetchone()[0]


    # Total released
    cursor.execute("""
        SELECT COALESCE(SUM(amount), 0)
        FROM transactions
        WHERE transaction_type = 'RELEASE'
    """)

    total_released = cursor.fetchone()[0]


    # Total utilized
    cursor.execute("""
        SELECT COALESCE(SUM(amount), 0)
        FROM transactions
        WHERE transaction_type = 'UTILIZATION'
    """)

    total_utilized = cursor.fetchone()[0]


    # Remaining funds
    total_remaining = total_budget - total_utilized


    # Total beneficiaries
    cursor.execute(
        "SELECT COUNT(*) FROM beneficiaries"
    )

    total_beneficiaries = cursor.fetchone()[0]


    # Total benefit distributions
    cursor.execute(
        "SELECT COUNT(*) FROM benefit_distributions"
    )

    total_distributions = cursor.fetchone()[0]


    # Total amount distributed
    cursor.execute("""
        SELECT COALESCE(SUM(benefit_amount), 0)
        FROM benefit_distributions
        WHERE status = 'DISTRIBUTED'
    """)

    total_distributed_amount = cursor.fetchone()[0]


    cursor.close()
    connection.close()


    return render_template(
    "dashboard.html",

    total_schemes=total_schemes,

    total_allocation=total_budget,

    total_budget=total_budget,

    total_released=total_released,

    total_utilized=total_utilized,

    total_remaining=total_remaining,

    total_beneficiaries=total_beneficiaries,

    total_distributions=total_distributions,

    total_distributed_amount=total_distributed_amount
)

@app.route("/schemes")
def schemes():

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed."

    cursor = connection.cursor(dictionary=True)

    query = """
        SELECT
            s.scheme_id,
            s.scheme_name,
            s.description,
            s.start_date,
            s.end_date,
            s.allocated_budget,
            s.status,
            d.department_name
        FROM schemes s
        JOIN departments d
            ON s.department_id = d.department_id
        ORDER BY s.scheme_id DESC
    """

    cursor.execute(query)

    schemes_data = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "schemes.html",
        schemes=schemes_data
    )


@app.route("/schemes/add", methods=["GET", "POST"])
def add_scheme():

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed."

    cursor = connection.cursor(dictionary=True)

    if request.method == "POST":

        scheme_name = request.form["scheme_name"]
        description = request.form["description"]
        department_id = request.form["department_id"]
        start_date = request.form["start_date"]
        end_date = request.form["end_date"]
        allocated_budget = request.form["allocated_budget"]
        status = request.form["status"]

        query = """
            INSERT INTO schemes
            (
                scheme_name,
                description,
                department_id,
                start_date,
                end_date,
                allocated_budget,
                status
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """

        values = (
            scheme_name,
            description,
            department_id,
            start_date,
            end_date,
            allocated_budget,
            status
        )

        cursor.execute(query, values)

        connection.commit()

        cursor.close()
        connection.close()

        flash(
            "Welfare scheme created successfully.",
            "success"
        )

        return redirect(url_for("schemes"))


    cursor.execute(
        """
        SELECT department_id, department_name
        FROM departments
        ORDER BY department_name
        """
    )

    departments = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "add_scheme.html",
        departments=departments
    )


@app.route("/schemes/delete/<int:scheme_id>")
def delete_scheme(scheme_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed."

    cursor = connection.cursor()

    cursor.execute(
        "DELETE FROM schemes WHERE scheme_id = %s",
        (scheme_id,)
    )

    connection.commit()

    cursor.close()
    connection.close()

    flash(
        "Welfare scheme deleted successfully.",
        "success"
    )

    return redirect(url_for("schemes"))

@app.route("/allocations")
def allocations():

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed."

    cursor = connection.cursor(dictionary=True)

    query = """
        SELECT
            a.allocation_id,
            a.amount,
            a.financial_year,
            a.allocation_date,
            a.purpose,
            s.scheme_name
        FROM allocations a
        JOIN schemes s
            ON a.scheme_id = s.scheme_id
        ORDER BY a.allocation_id DESC
    """

    cursor.execute(query)

    allocations_data = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "allocations.html",
        allocations=allocations_data
    )


@app.route("/allocations/add", methods=["GET", "POST"])
def add_allocation():

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed."

    cursor = connection.cursor(dictionary=True)

    if request.method == "POST":

        scheme_id = request.form["scheme_id"]
        amount = request.form["amount"]
        financial_year = request.form["financial_year"]
        allocation_date = request.form["allocation_date"]
        purpose = request.form["purpose"]

        query = """
            INSERT INTO allocations
            (
                scheme_id,
                amount,
                financial_year,
                allocation_date,
                purpose
            )
            VALUES (%s, %s, %s, %s, %s)
        """

        values = (
            scheme_id,
            amount,
            financial_year,
            allocation_date,
            purpose
        )

        cursor.execute(query, values)

        connection.commit()

        cursor.close()
        connection.close()

        flash(
            "Resource allocation added successfully.",
            "success"
        )

        return redirect(url_for("allocations"))


    cursor.execute(
        """
        SELECT scheme_id, scheme_name
        FROM schemes
        ORDER BY scheme_name
        """
    )

    schemes_data = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "add_allocation.html",
        schemes=schemes_data
    )

@app.route("/transactions")
def transactions():

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed."

    cursor = connection.cursor(dictionary=True)

    # Get all transactions
    query = """
        SELECT
            t.transaction_id,
            t.transaction_type,
            t.amount,
            t.transaction_date,
            t.description,
            t.reference_number,
            s.scheme_name
        FROM transactions t
        JOIN schemes s
            ON t.scheme_id = s.scheme_id
        ORDER BY t.transaction_id DESC
    """

    cursor.execute(query)

    transactions_data = cursor.fetchall()


    # Total budget
    cursor.execute("""
        SELECT COALESCE(SUM(allocated_budget), 0)
        FROM schemes
    """)

    total_budget = cursor.fetchone()["COALESCE(SUM(allocated_budget), 0)"]


    # Total released
    cursor.execute("""
        SELECT COALESCE(SUM(amount), 0)
        FROM transactions
        WHERE transaction_type = 'RELEASE'
    """)

    total_released = cursor.fetchone()["COALESCE(SUM(amount), 0)"]


    # Total utilized
    cursor.execute("""
        SELECT COALESCE(SUM(amount), 0)
        FROM transactions
        WHERE transaction_type = 'UTILIZATION'
    """)

    total_utilized = cursor.fetchone()["COALESCE(SUM(amount), 0)"]


    total_remaining = total_budget - total_utilized


    cursor.close()
    connection.close()


    return render_template(
        "transactions.html",
        transactions=transactions_data,
        total_budget=total_budget,
        total_released=total_released,
        total_utilized=total_utilized,
        total_remaining=total_remaining
    )


@app.route("/transactions/add", methods=["GET", "POST"])
def add_transaction():

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed."

    cursor = connection.cursor(dictionary=True)


    if request.method == "POST":

        scheme_id = request.form["scheme_id"]
        transaction_type = request.form["transaction_type"]
        amount = request.form["amount"]
        transaction_date = request.form["transaction_date"]
        reference_number = request.form["reference_number"]
        description = request.form["description"]


        query = """
            INSERT INTO transactions
            (
                scheme_id,
                transaction_type,
                amount,
                transaction_date,
                description,
                reference_number
            )
            VALUES (%s, %s, %s, %s, %s, %s)
        """


        values = (
            scheme_id,
            transaction_type,
            amount,
            transaction_date,
            description,
            reference_number
        )


        cursor.execute(query, values)

        connection.commit()

        cursor.close()
        connection.close()


        flash(
            "Fund transaction added successfully.",
            "success"
        )

        return redirect(url_for("transactions"))


    cursor.execute("""
        SELECT
            scheme_id,
            scheme_name
        FROM schemes
        ORDER BY scheme_name
    """)

    schemes_data = cursor.fetchall()


    cursor.close()
    connection.close()


    return render_template(
        "add_transaction.html",
        schemes=schemes_data
    )

@app.route("/logout")
def logout():

    session.clear()

    return redirect(url_for("login"))

@app.route("/beneficiaries")
def beneficiaries():

    if "user_id" not in session:
        return redirect(url_for("login"))

    search = request.args.get("search", "")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    query = """
        SELECT *
        FROM beneficiaries
        WHERE name LIKE %s
        OR location LIKE %s
        ORDER BY beneficiary_id DESC
    """

    cursor.execute(
        query,
        (f"%{search}%", f"%{search}%")
    )

    beneficiaries = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        "beneficiaries.html",
        beneficiaries=beneficiaries,
        search=search
    )


@app.route("/beneficiaries/add", methods=["GET", "POST"])
def add_beneficiary():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if request.method == "POST":

        name = request.form["name"]
        age = request.form["age"]
        location = request.form["location"]
        income_category = request.form["income_category"]
        verification_status = request.form["verification_status"]

        conn = get_db_connection()
        cursor = conn.cursor()

        query = """
            INSERT INTO beneficiaries
            (name, age, location, income_category, verification_status)
            VALUES (%s, %s, %s, %s, %s)
        """

        cursor.execute(
            query,
            (
                name,
                age,
                location,
                income_category,
                verification_status
            )
        )

        conn.commit()

        cursor.close()
        conn.close()

        flash("Beneficiary added successfully.")

        return redirect(url_for("beneficiaries"))

    return render_template("add_beneficiary.html")

@app.route("/beneficiaries/edit/<int:beneficiary_id>", methods=["GET", "POST"])
def edit_beneficiary(beneficiary_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == "POST":

        name = request.form["name"]
        age = request.form["age"]
        location = request.form["location"]
        income_category = request.form["income_category"]
        verification_status = request.form["verification_status"]

        query = """
            UPDATE beneficiaries
            SET name = %s,
                age = %s,
                location = %s,
                income_category = %s,
                verification_status = %s
            WHERE beneficiary_id = %s
        """

        cursor.execute(
            query,
            (
                name,
                age,
                location,
                income_category,
                verification_status,
                beneficiary_id
            )
        )

        conn.commit()

        cursor.close()
        conn.close()

        flash("Beneficiary updated successfully.")

        return redirect(url_for("beneficiaries"))

    query = """
        SELECT *
        FROM beneficiaries
        WHERE beneficiary_id = %s
    """

    cursor.execute(query, (beneficiary_id,))

    beneficiary = cursor.fetchone()

    cursor.close()
    conn.close()

    if beneficiary is None:
        flash("Beneficiary not found.")
        return redirect(url_for("beneficiaries"))

    return render_template(
        "edit_beneficiary.html",
        beneficiary=beneficiary
    )

@app.route("/beneficiaries/delete/<int:beneficiary_id>")
def delete_beneficiary(beneficiary_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db_connection()
    cursor = conn.cursor()

    query = """
        DELETE FROM beneficiaries
        WHERE beneficiary_id = %s
    """

    cursor.execute(query, (beneficiary_id,))

    conn.commit()

    cursor.close()
    conn.close()

    flash("Beneficiary deleted successfully.")

    return redirect(url_for("beneficiaries"))

@app.route("/distributions")
def distributions():

    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    query = """
        SELECT
            bd.distribution_id,
            s.scheme_name,
            b.name AS beneficiary_name,
            bd.benefit_amount,
            bd.distribution_date,
            bd.status,
            bd.reference_id
        FROM benefit_distributions bd
        JOIN schemes s
            ON bd.scheme_id = s.scheme_id
        JOIN beneficiaries b
            ON bd.beneficiary_id = b.beneficiary_id
        ORDER BY bd.distribution_id DESC
    """

    cursor.execute(query)

    distributions = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        "distributions.html",
        distributions=distributions
    )

@app.route("/distributions/add", methods=["GET", "POST"])
def add_distribution():

    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == "POST":

        scheme_id = request.form["scheme_id"]
        beneficiary_id = request.form["beneficiary_id"]
        benefit_amount = request.form["benefit_amount"]
        distribution_date = request.form["distribution_date"]
        status = request.form["status"]
        reference_id = request.form["reference_id"]

        query = """
            INSERT INTO benefit_distributions
            (
                scheme_id,
                beneficiary_id,
                benefit_amount,
                distribution_date,
                status,
                reference_id
            )
            VALUES (%s, %s, %s, %s, %s, %s)
        """

        cursor.execute(
            query,
            (
                scheme_id,
                beneficiary_id,
                benefit_amount,
                distribution_date,
                status,
                reference_id
            )
        )

        conn.commit()

        cursor.close()
        conn.close()

        flash("Benefit distribution recorded successfully.")

        return redirect(url_for("distributions"))

    # Get schemes
    cursor.execute("""
        SELECT scheme_id, scheme_name
        FROM schemes
        ORDER BY scheme_name
    """)

    schemes = cursor.fetchall()

    # Get beneficiaries
    cursor.execute("""
        SELECT beneficiary_id, name
        FROM beneficiaries
        ORDER BY name
    """)

    beneficiaries = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        "add_distribution.html",
        schemes=schemes,
        beneficiaries=beneficiaries
    )

@app.route("/monitoring")
def monitoring():

    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    query = """
        SELECT
            m.monitoring_id,
            s.scheme_name,
            m.progress_percentage,
            m.utilization_percentage,
            m.beneficiaries_target,
            m.beneficiaries_reached,
            m.remarks,
            m.updated_at
        FROM monitoring m
        JOIN schemes s
            ON m.scheme_id = s.scheme_id
        ORDER BY m.monitoring_id DESC
    """

    cursor.execute(query)

    monitoring_records = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        "monitoring.html",
        monitoring=monitoring_records
    )

@app.route("/monitoring/add", methods=["GET", "POST"])
def add_monitoring():

    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == "POST":

        scheme_id = request.form["scheme_id"]
        progress_percentage = request.form["progress_percentage"]
        utilization_percentage = request.form["utilization_percentage"]
        beneficiaries_target = request.form["beneficiaries_target"]
        beneficiaries_reached = request.form["beneficiaries_reached"]
        remarks = request.form["remarks"]

        query = """
            INSERT INTO monitoring
            (
                scheme_id,
                progress_percentage,
                utilization_percentage,
                beneficiaries_target,
                beneficiaries_reached,
                remarks
            )
            VALUES (%s, %s, %s, %s, %s, %s)
        """

        cursor.execute(
            query,
            (
                scheme_id,
                progress_percentage,
                utilization_percentage,
                beneficiaries_target,
                beneficiaries_reached,
                remarks
            )
        )

        conn.commit()

        cursor.close()
        conn.close()

        flash("Monitoring record added successfully.")

        return redirect(url_for("monitoring"))

    cursor.execute("""
        SELECT scheme_id, scheme_name
        FROM schemes
        ORDER BY scheme_name
    """)

    schemes = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        "add_monitoring.html",
        schemes=schemes
    )

@app.route("/beneficiary/dashboard")
def beneficiary_dashboard():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.get("role") != "BENEFICIARY":
        return redirect(url_for("dashboard"))

    beneficiary_id = session.get("beneficiary_id")

    if beneficiary_id is None:
        return "Beneficiary account is not linked to a beneficiary record."

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed."

    cursor = connection.cursor(dictionary=True)

    # Get this beneficiary's benefit records only
    query = """
        SELECT
            bd.distribution_id,
            s.scheme_name,
            bd.benefit_amount,
            bd.distribution_date,
            bd.status,
            bd.reference_id
        FROM benefit_distributions bd
        JOIN schemes s
            ON bd.scheme_id = s.scheme_id
        WHERE bd.beneficiary_id = %s
        ORDER BY bd.distribution_date DESC
    """

    cursor.execute(query, (beneficiary_id,))

    benefits = cursor.fetchall()


    # Total number of benefits
    total_benefits = len(benefits)


    # Total benefit amount
    total_amount = sum(
        benefit["benefit_amount"]
        for benefit in benefits
    )


    # Number of distributed benefits
    distributed_benefits = sum(
        1
        for benefit in benefits
        if benefit["status"] == "DISTRIBUTED"
    )


    cursor.close()
    connection.close()


    return render_template(
        "beneficiary_dashboard.html",
        benefits=benefits,
        total_benefits=total_benefits,
        total_amount=total_amount,
        distributed_benefits=distributed_benefits
    )

@app.route("/public-dashboard")
def public_dashboard():

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed."

    cursor = connection.cursor(dictionary=True)

    # --------------------------------------------------
    # 1. Total Welfare Schemes
    # --------------------------------------------------
    cursor.execute("""
        SELECT COUNT(*) AS total_schemes
        FROM schemes
    """)
    total_schemes = cursor.fetchone()["total_schemes"]

    # --------------------------------------------------
    # 2. Total Allocated Budget
    # --------------------------------------------------
    cursor.execute("""
        SELECT COALESCE(SUM(allocated_budget), 0) AS total_budget
        FROM schemes
    """)
    total_budget = cursor.fetchone()["total_budget"]

    # --------------------------------------------------
    # 3. Total Funds Released
    # --------------------------------------------------
    cursor.execute("""
        SELECT COALESCE(SUM(amount), 0) AS total_released
        FROM transactions
        WHERE transaction_type = 'RELEASE'
    """)
    total_released = cursor.fetchone()["total_released"]

    # --------------------------------------------------
    # 4. Total Funds Utilized
    # --------------------------------------------------
    cursor.execute("""
        SELECT COALESCE(SUM(amount), 0) AS total_utilized
        FROM transactions
        WHERE transaction_type = 'UTILIZATION'
    """)
    total_utilized = cursor.fetchone()["total_utilized"]

    # --------------------------------------------------
    # 5. Total Beneficiaries Reached
    # --------------------------------------------------
    cursor.execute("""
        SELECT COUNT(DISTINCT beneficiary_id) AS total_beneficiaries
        FROM benefit_distributions
        WHERE status = 'DISTRIBUTED'
    """)
    total_beneficiaries = cursor.fetchone()["total_beneficiaries"]

    # --------------------------------------------------
    # 6. Total Benefits Distributed
    # --------------------------------------------------
    cursor.execute("""
        SELECT COUNT(*) AS total_distributions
        FROM benefit_distributions
        WHERE status = 'DISTRIBUTED'
    """)
    total_distributions = cursor.fetchone()["total_distributions"]

    # --------------------------------------------------
    # 7. Total Amount Distributed
    # --------------------------------------------------
    cursor.execute("""
        SELECT COALESCE(SUM(benefit_amount), 0) AS total_distributed
        FROM benefit_distributions
        WHERE status = 'DISTRIBUTED'
    """)
    total_distributed = cursor.fetchone()["total_distributed"]

    # --------------------------------------------------
    # 8. Scheme-wise Public Statistics
    # --------------------------------------------------
    cursor.execute("""
        SELECT
            s.scheme_name,
            s.allocated_budget,

            COALESCE(
                (
                    SELECT SUM(t.amount)
                    FROM transactions t
                    WHERE t.scheme_id = s.scheme_id
                    AND t.transaction_type = 'RELEASE'
                ), 0
            ) AS released_amount,

            COALESCE(
                (
                    SELECT SUM(t.amount)
                    FROM transactions t
                    WHERE t.scheme_id = s.scheme_id
                    AND t.transaction_type = 'UTILIZATION'
                ), 0
            ) AS utilized_amount,

            COUNT(
                DISTINCT CASE
                    WHEN bd.status = 'DISTRIBUTED'
                    THEN bd.beneficiary_id
                END
            ) AS beneficiaries_reached,

            COALESCE(
                SUM(
                    CASE
                        WHEN bd.status = 'DISTRIBUTED'
                        THEN bd.benefit_amount
                        ELSE 0
                    END
                ), 0
            ) AS amount_distributed

        FROM schemes s

        LEFT JOIN benefit_distributions bd
            ON s.scheme_id = bd.scheme_id

        GROUP BY
            s.scheme_id,
            s.scheme_name,
            s.allocated_budget

        ORDER BY s.scheme_name
    """)

    scheme_statistics = cursor.fetchall()

    # --------------------------------------------------
    # 9. Public Scheme Monitoring Statistics
    # --------------------------------------------------
    cursor.execute("""
        SELECT
            s.scheme_name,
            COALESCE(m.progress_percentage, 0) AS progress_percentage,
            COALESCE(m.utilization_percentage, 0) AS utilization_percentage,
            COALESCE(m.beneficiaries_target, 0) AS beneficiaries_target,
            COALESCE(m.beneficiaries_reached, 0) AS beneficiaries_reached
        FROM schemes s
        LEFT JOIN monitoring m
            ON s.scheme_id = m.scheme_id
        ORDER BY s.scheme_name
    """)

    monitoring_statistics = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "public_dashboard.html",

        total_schemes=total_schemes,
        total_budget=total_budget,
        total_released=total_released,
        total_utilized=total_utilized,

        total_beneficiaries=total_beneficiaries,
        total_distributions=total_distributions,
        total_distributed=total_distributed,

        scheme_statistics=scheme_statistics,

        monitoring_statistics=monitoring_statistics
    )


@app.route("/analytics")
def analytics():
    # Detailed financial analytics are available only to authenticated
    # administrators and officers.
    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.get("role") not in ("ADMIN", "OFFICER"):
        return redirect(url_for("beneficiary_dashboard"))

    connection = get_db_connection()
    if connection is None:
        return "Database connection failed.", 500

    query = """
        SELECT
            s.scheme_id,
            s.scheme_name,
            COALESCE(s.allocated_budget, 0) AS allocated_budget,
            COALESCE(SUM(
                CASE WHEN t.transaction_type = 'RELEASE'
                     THEN t.amount ELSE 0 END
            ), 0) AS released,
            COALESCE(SUM(
                CASE WHEN t.transaction_type = 'UTILIZATION'
                     THEN t.amount ELSE 0 END
            ), 0) AS utilized,
            COUNT(t.transaction_id) AS transaction_count
        FROM schemes AS s
        LEFT JOIN transactions AS t
            ON t.scheme_id = s.scheme_id
        GROUP BY s.scheme_id, s.scheme_name, s.allocated_budget
        ORDER BY s.scheme_name
    """

    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(query)
        rows = cursor.fetchall()
    except Error:
        app.logger.exception("Analytics query failed")
        return "Unable to load analytics. Check the Flask terminal for details.", 500
    finally:
        try:
            if connection.is_connected():
                connection.close()
        except Exception:
            pass

    summary = []
    total_transactions = 0
    total_budget = 0.0
    total_released = 0.0
    total_utilized = 0.0
    chart_labels = []
    chart_budget = []
    chart_released = []
    chart_utilized = []
    discrepancy_count = 0

    for row in rows:
        budget = float(row.get("allocated_budget") or 0)
        released = float(row.get("released") or 0)
        utilized = float(row.get("utilized") or 0)
        transaction_count = int(row.get("transaction_count") or 0)

        # Utilization is measured against funds released, not total budget.
        utilization_pct = (utilized / released * 100) if released > 0 else 0.0
        release_vs_budget_pct = (released / budget * 100) if budget > 0 else 0.0
        unutilized = released - utilized

        issues = []
        if utilized > released:
            issues.append("Utilization exceeds released funds")
        if released > budget:
            issues.append("Releases exceed allocated budget")
        if budget < 0 or released < 0 or utilized < 0:
            issues.append("Negative financial value")

        if issues:
            discrepancy_count += 1

        item = {
            "scheme_name": row["scheme_name"],
            "budget": budget,
            "released": released,
            "utilized": utilized,
            "unutilized": unutilized,
            "utilization_pct": utilization_pct,
            "release_vs_budget_pct": release_vs_budget_pct,
            "transaction_count": transaction_count,
            "issues": issues,
            "has_discrepancy": bool(issues),
        }
        summary.append(item)

        total_transactions += transaction_count
        total_budget += budget
        total_released += released
        total_utilized += utilized
        chart_labels.append(row["scheme_name"])
        chart_budget.append(round(budget, 2))
        chart_released.append(round(released, 2))
        chart_utilized.append(round(utilized, 2))

    total_unutilized = total_released - total_utilized
    overall_utilization_pct = (
        total_utilized / total_released * 100 if total_released > 0 else 0.0
    )
    release_vs_budget_pct = (
        total_released / total_budget * 100 if total_budget > 0 else 0.0
    )
    average_amount = (
        (total_released + total_utilized) / total_transactions
        if total_transactions > 0 else 0.0
    )

    return render_template(
        "analytics.html",
        total_transactions=total_transactions,
        total_budget=total_budget,
        total_released=total_released,
        total_utilized=total_utilized,
        total_unutilized=total_unutilized,
        overall_utilization_pct=overall_utilization_pct,
        release_vs_budget_pct=release_vs_budget_pct,
        average_amount=average_amount,
        discrepancy_count=discrepancy_count,
        summary=summary,
        chart_labels=chart_labels,
        chart_budget=chart_budget,
        chart_released=chart_released,
        chart_utilized=chart_utilized,
    )


@app.route("/anomalies")
def anomalies():

    if "user_id" not in session:
        return redirect(url_for("login"))

    # Restrict detailed anomaly results to administrators and officers.
    if session.get("role") not in ("ADMIN", "OFFICER"):
        return redirect(url_for("beneficiary_dashboard"))

    try:
        results = detect_anomalies()

        if results.empty:
            records = []
        else:
            results = results.copy()

            results["transaction_date"] = (
                results["transaction_date"].dt.strftime("%Y-%m-%d")
            )

            results["amount"] = results["amount"].round(2)
            results["anomaly_score"] = (
                results["anomaly_score"].round(4)
            )

            records = results.to_dict(orient="records")

        total_analyzed = len(records)

        total_flagged = sum(
            1 for item in records
            if item["anomaly_status"] == "Potential Anomaly"
        )

        return render_template(
            "anomalies.html",
            records=records,
            total_analyzed=total_analyzed,
            total_flagged=total_flagged
        )

    except Exception as error:
        app.logger.exception("Anomaly analysis failed")
        return "Unable to analyze transactions. Check the Flask terminal for details.", 500

if __name__ == "__main__":

    app.run(debug=True)