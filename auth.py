import streamlit as st
import sqlite3
import hashlib
import pandas as pd
import time

# Initialize database tables on import
def init_database():
    """Initialize database tables"""
    create_user_table()
    create_prediction_table()
    create_admin_user()

# Database functions
def create_user_table():
    """Create users table if it doesn't exist"""
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            email TEXT DEFAULT '',
            role TEXT DEFAULT 'user',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    c.execute("PRAGMA table_info(users)")
    existing_columns = {row[1] for row in c.fetchall()}
    if 'email' not in existing_columns:
        c.execute("ALTER TABLE users ADD COLUMN email TEXT DEFAULT ''")
    if 'role' not in existing_columns:
        c.execute("ALTER TABLE users ADD COLUMN role TEXT DEFAULT 'user'")
    if 'created_at' not in existing_columns:
        c.execute("ALTER TABLE users ADD COLUMN created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP")
    conn.commit()
    conn.close()

def create_prediction_table():
    """Create predictions table if it doesn't exist"""
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS predictions(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            prediction_type TEXT NOT NULL,
            input_data TEXT NOT NULL,
            result TEXT NOT NULL,
            confidence REAL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
    ''')
    conn.commit()
    conn.close()

def _get_prediction_schema(conn):
    """Return available predictions table columns and compatible field mapping."""
    c = conn.cursor()
    c.execute("PRAGMA table_info(predictions)")
    columns = {row[1] for row in c.fetchall()}

    type_col = 'prediction_type' if 'prediction_type' in columns else (
        'disease_type' if 'disease_type' in columns else None
    )
    result_col = 'result' if 'result' in columns else (
        'prediction_result' if 'prediction_result' in columns else None
    )
    input_col = 'input_data' if 'input_data' in columns else None
    confidence_col = 'confidence' if 'confidence' in columns else None
    created_at_col = 'created_at' if 'created_at' in columns else None

    return {
        'columns': columns,
        'type_col': type_col,
        'result_col': result_col,
        'input_col': input_col,
        'confidence_col': confidence_col,
        'created_at_col': created_at_col,
    }

def _get_user_schema(conn):
    """Return available users table columns."""
    c = conn.cursor()
    c.execute("PRAGMA table_info(users)")
    columns = {row[1] for row in c.fetchall()}
    return {'columns': columns}

def hash_password(password):
    """Hash password using SHA-256"""
    return hashlib.sha256(password.encode()).hexdigest()

def create_admin_user():
    """Create default admin user if not exists"""
    create_user_table()
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    
    # Check if admin exists
    c.execute("SELECT * FROM users WHERE username = 'admin'")
    if not c.fetchone():
        # Create admin user
        user_schema = _get_user_schema(conn)
        admin_password = hash_password('admin123')
        insert_columns = ['username', 'password']
        insert_values = ['admin', admin_password]

        if 'email' in user_schema['columns']:
            insert_columns.append('email')
            insert_values.append('admin@local')

        if 'role' in user_schema['columns']:
            insert_columns.append('role')
            insert_values.append('admin')

        placeholders = ", ".join(["?"] * len(insert_values))
        columns_sql = ", ".join(insert_columns)
        c.execute(f"INSERT INTO users ({columns_sql}) VALUES ({placeholders})", insert_values)
        conn.commit()
    
    conn.close()

def authenticate_user(username, password):
    """Authenticate user login"""
    create_user_table()
    create_admin_user()
    
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    
    hashed_password = hash_password(password)
    c.execute("SELECT * FROM users WHERE username = ? AND password = ?", 
             (username, hashed_password))
    user = c.fetchone()
    conn.close()
    
    if user:
        return {
            'id': user[0],
            'username': user[1],
            'role': user[3]
        }
    return None

def register_user(username, password, role='user', email=None):
    """Register a new user"""
    create_user_table()
    
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    
    try:
        if email is None and isinstance(role, str) and "@" in role:
            email = role
            role = 'user'

        hashed_password = hash_password(password)
        user_schema = _get_user_schema(conn)

        insert_columns = ['username', 'password']
        insert_values = [username, hashed_password]

        if 'email' in user_schema['columns']:
            normalized_email = (email or "").strip()
            if not normalized_email:
                normalized_email = f"{username}@local"
            insert_columns.append('email')
            insert_values.append(normalized_email)

        if 'role' in user_schema['columns']:
            insert_columns.append('role')
            insert_values.append(role)

        placeholders = ", ".join(["?"] * len(insert_values))
        columns_sql = ", ".join(insert_columns)
        c.execute(f"INSERT INTO users ({columns_sql}) VALUES ({placeholders})", insert_values)
        conn.commit()
        conn.close()
        return True
    except sqlite3.IntegrityError:
        conn.close()
        return False

def save_prediction(user_id, prediction_type, input_data, result, confidence):
    """Save prediction to database"""
    create_prediction_table()
    
    conn = sqlite3.connect('users.db')
    c = conn.cursor()

    schema = _get_prediction_schema(conn)
    type_col = schema['type_col']
    result_col = schema['result_col']

    if not type_col or not result_col:
        conn.close()
        return

    insert_columns = ['user_id', type_col]
    insert_values = [user_id, prediction_type]

    if schema['input_col']:
        insert_columns.append(schema['input_col'])
        insert_values.append(str(input_data))

    insert_columns.append(result_col)
    insert_values.append(result)

    if schema['confidence_col']:
        insert_columns.append(schema['confidence_col'])
        insert_values.append(confidence)

    placeholders = ", ".join(["?"] * len(insert_values))
    columns_sql = ", ".join(insert_columns)
    c.execute(f"INSERT INTO predictions ({columns_sql}) VALUES ({placeholders})", insert_values)
    conn.commit()
    conn.close()

def get_user_predictions(user_id):
    """Get user's prediction history"""
    create_prediction_table()
    
    conn = sqlite3.connect('users.db')
    schema = _get_prediction_schema(conn)

    if not schema['type_col'] or not schema['result_col']:
        conn.close()
        return pd.DataFrame(columns=['prediction_type', 'result', 'confidence', 'created_at'])

    confidence_select = f"{schema['confidence_col']} AS confidence" if schema['confidence_col'] else "NULL AS confidence"
    created_at_select = f"{schema['created_at_col']} AS created_at" if schema['created_at_col'] else "NULL AS created_at"
    order_clause = "ORDER BY created_at DESC" if schema['created_at_col'] else ""

    query = f"""
        SELECT
            {schema['type_col']} AS prediction_type,
            {schema['result_col']} AS result,
            {confidence_select},
            {created_at_select}
        FROM predictions
        WHERE user_id = ?
        {order_clause}
    """
    df = pd.read_sql_query(query, conn, params=(user_id,))
    conn.close()
    return df

def logout():
    """Logout user"""
    for key in ['logged_in', 'user', 'show_registration']:
        if key in st.session_state:
            del st.session_state[key]
    st.rerun()

# Modern login and registration UI
def login_page():
    """Render authentication page with sign-in and self-registration."""
    init_database()

    if 'logged_in' not in st.session_state:
        st.session_state['logged_in'] = False
    if 'user' not in st.session_state:
        st.session_state['user'] = None
    if 'auth_view' not in st.session_state:
        st.session_state['auth_view'] = "Sign in"

    st.markdown("""
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700&display=swap');
        @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&display=swap');

        :root {
            --auth-ink: #172126;
            --auth-muted: #4f6773;
            --auth-line: #dbe7ec;
            --auth-panel: #ffffff;
            --auth-bg-1: #f2fbfa;
            --auth-bg-2: #ebf3ff;
            --auth-accent: #0f766e;
            --auth-accent-dark: #115e59;
            --auth-highlight: #fb923c;
        }

        html, body, [class*="css"] {
            font-family: 'IBM Plex Sans', 'Segoe UI', sans-serif;
        }

        [data-testid="stSidebar"], [data-testid="collapsedControl"] {
            display: none !important;
        }

        .stApp {
            background:
                radial-gradient(circle at 14% 18%, rgba(15, 118, 110, 0.13), transparent 48%),
                radial-gradient(circle at 82% 16%, rgba(59, 130, 246, 0.16), transparent 44%),
                linear-gradient(160deg, var(--auth-bg-1) 0%, var(--auth-bg-2) 100%);
        }

        .main .block-container {
            max-width: 1120px;
            padding-top: 2rem;
            padding-bottom: 1.2rem;
        }

        .auth-title {
            color: var(--auth-ink);
            font-family: 'Manrope', 'Segoe UI', sans-serif;
            font-size: clamp(1.9rem, 3vw, 2.6rem);
            font-weight: 700;
            letter-spacing: -0.02em;
            margin: 0 0 0.4rem 0;
        }

        .auth-subtitle {
            color: var(--auth-muted);
            font-size: 1.02rem;
            margin: 0 0 1.2rem 0;
        }

        .auth-card {
            background: var(--auth-panel);
            border: 1px solid var(--auth-line);
            border-radius: 18px;
            padding: 1.35rem 1.2rem;
            box-shadow: 0 16px 36px rgba(12, 27, 33, 0.08);
        }

        .auth-card h3 {
            color: var(--auth-ink) !important;
            font-family: 'Manrope', 'Segoe UI', sans-serif !important;
            font-size: 1.16rem !important;
            margin-bottom: 0.55rem !important;
        }

        .auth-list {
            margin: 0;
            padding-left: 1.1rem;
            color: #2e4551;
            line-height: 1.65;
            font-size: 0.96rem;
        }

        .auth-pill {
            display: inline-block;
            padding: 0.23rem 0.58rem;
            border-radius: 999px;
            font-size: 0.75rem;
            font-weight: 600;
            color: var(--auth-accent-dark);
            background: rgba(15, 118, 110, 0.12);
            border: 1px solid rgba(15, 118, 110, 0.2);
            margin-bottom: 0.7rem;
        }

        .auth-note {
            margin-top: 0.85rem;
            padding: 0.7rem;
            border-left: 3px solid var(--auth-highlight);
            background: #fff7ed;
            color: #7c2d12;
            border-radius: 9px;
            font-size: 0.9rem;
        }

        div[data-baseweb="radio"] > div {
            background: #f4f8fb;
            border: 1px solid var(--auth-line);
            border-radius: 12px;
            padding: 0.2rem;
            gap: 0.35rem;
        }

        .stRadio label {
            color: #2e4551 !important;
            font-weight: 600 !important;
        }

        .stTextInput > div > div > input {
            border: 1px solid #cfdde3 !important;
            border-radius: 10px !important;
            padding: 0.66rem 0.8rem !important;
            background: #fbfdff !important;
            color: #172126 !important;
        }

        .stTextInput > div > div > input:focus {
            border-color: #0f766e !important;
            box-shadow: 0 0 0 3px rgba(15, 118, 110, 0.12) !important;
        }

        .stButton > button, .stFormSubmitButton > button {
            border-radius: 10px !important;
            border: none !important;
            font-weight: 600 !important;
            background: linear-gradient(135deg, #0f766e 0%, #0f5c96 100%) !important;
            color: #ffffff !important;
            min-height: 2.7rem !important;
            box-shadow: 0 8px 20px rgba(15, 118, 110, 0.25) !important;
        }

        @media (max-width: 900px) {
            .main .block-container {
                padding-top: 1.1rem;
            }
        }
    </style>
    """, unsafe_allow_html=True)

    st.markdown("""
    <div>
        <h1 class="auth-title">Health AI Studio Access</h1>
        <p class="auth-subtitle">Sign in to continue with prediction history, module analytics, and saved assessments.</p>
    </div>
    """, unsafe_allow_html=True)

    info_col, form_col = st.columns([1.05, 1], gap="large")

    with info_col:
        st.markdown("""
        <div class="auth-card">
            <span class="auth-pill">Clinical Workspace</span>
            <h3>What you get after sign in</h3>
            <ul class="auth-list">
                <li>Track predictions across diabetes, heart, and Parkinson's modules.</li>
                <li>Review confidence trends in one history dashboard.</li>
                <li>Keep your runs tied to your account session.</li>
            </ul>
            <div class="auth-note">
                This system supports screening and education only.
                Clinical diagnosis must come from licensed medical professionals.
            </div>
        </div>
        """, unsafe_allow_html=True)

    with form_col:
        st.markdown('<div class="auth-card">', unsafe_allow_html=True)
        st.radio(
            "Account flow",
            options=["Sign in", "Create account"],
            horizontal=True,
            key="auth_view",
            label_visibility="collapsed"
        )

        if st.session_state["auth_view"] == "Sign in":
            with st.form("login_form", clear_on_submit=False):
                username = st.text_input(
                    "Username",
                    placeholder="Enter your username",
                    key="login_username_input"
                )
                password = st.text_input(
                    "Password",
                    placeholder="Enter your password",
                    type="password",
                    key="login_password_input"
                )
                remember_me = st.checkbox(
                    "Keep me signed in on this browser",
                    key="remember_checkbox"
                )
                submitted = st.form_submit_button("Sign in", use_container_width=True)

            if submitted:
                cleaned_username = username.strip()
                if not cleaned_username or not password:
                    st.warning("Please enter both username and password.")
                else:
                    user = authenticate_user(cleaned_username, password)
                    if user:
                        st.session_state['user'] = user
                        st.session_state['logged_in'] = True
                        st.session_state['remember_me'] = bool(remember_me)
                        st.success("Login successful. Redirecting...")
                        time.sleep(0.6)
                        st.rerun()
                    else:
                        st.error("Invalid username or password.")
        else:
            with st.form("register_form", clear_on_submit=False):
                new_username = st.text_input(
                    "Username",
                    placeholder="Choose a username",
                    key="register_username_input"
                )
                new_email = st.text_input(
                    "Email (optional)",
                    placeholder="you@example.com",
                    key="register_email_input"
                )
                new_password = st.text_input(
                    "Password",
                    placeholder="Create a password (8+ characters)",
                    type="password",
                    key="register_password_input"
                )
                confirm_password = st.text_input(
                    "Confirm password",
                    placeholder="Re-enter password",
                    type="password",
                    key="register_confirm_password_input"
                )
                register_submitted = st.form_submit_button("Create account", use_container_width=True)

            if register_submitted:
                cleaned_username = new_username.strip()
                if not cleaned_username:
                    st.warning("Username is required.")
                elif len(cleaned_username) < 3:
                    st.warning("Username must be at least 3 characters.")
                elif " " in cleaned_username:
                    st.warning("Username cannot contain spaces.")
                elif len(new_password) < 8:
                    st.warning("Password must be at least 8 characters.")
                elif new_password != confirm_password:
                    st.warning("Passwords do not match.")
                else:
                    cleaned_email = new_email.strip() if new_email else None
                    if cleaned_email and "@" not in cleaned_email:
                        st.warning("Please enter a valid email address.")
                        return

                    registered = register_user(cleaned_username, new_password, email=cleaned_email)
                    if registered:
                        st.success("Account created successfully. Switch to Sign in and continue.")
                        st.session_state["auth_view"] = "Sign in"
                        st.session_state["register_username_input"] = ""
                        st.session_state["register_email_input"] = ""
                        st.session_state["register_password_input"] = ""
                        st.session_state["register_confirm_password_input"] = ""
                        st.rerun()
                    else:
                        st.error("This username already exists. Please choose another one.")

        st.markdown('</div>', unsafe_allow_html=True)

# Registration page (placeholder)
def registration_page():
    st.session_state['auth_view'] = "Create account"
    login_page()

# Admin panel (placeholder)
def admin_panel():
    st.title("Admin Panel")
    st.write("Admin functionality placeholder")

# User dashboard (placeholder)
def user_dashboard():
    if 'user' not in st.session_state:
        st.error("Please login to access your dashboard.")
        return
    
    user = st.session_state.get('user', {})
    st.title("User Dashboard")
    st.write(f"Welcome, {user.get('username', 'User')}!")

