import os
from flask import Flask, render_template, request, redirect, url_for, session, flash
import mysql.connector
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = 'super_secret_key'

# --- IMAGE UPLOAD CONFIGURATION ---
UPLOAD_FOLDER = 'static/uploads'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# Ensure the upload folder exists
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# Database Configuration
db_config = {
    'host': 'localhost',
    'user': 'root',
    'password': '',
    'database': 'recipe_db'
}

def get_db_connection():
    conn = mysql.connector.connect(**db_config)
    return conn

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# --- ROUTES ---

@app.route('/')
def index():
    # 1. Check if Admin is already logged in
    if 'user_id' in session and session.get('role') == 'admin':
        return redirect(url_for('admin_dashboard'))
    
    # 2. If not admin, show the normal index page
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM recipes ORDER BY created_at DESC LIMIT 3")
    recipes = cursor.fetchall()
    conn.close()
    return render_template('index.html', recipes=recipes)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE username = %s AND password = %s", (username, password))
        user = cursor.fetchone()
        conn.close()

        if user:
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['role'] = user['role']
            
            if user['role'] == 'admin':
                return redirect(url_for('admin_dashboard'))
            elif user['role'] == 'user':
                return redirect(url_for('user_dashboard'))
        else:
            flash('Invalid credentials', 'danger')
            
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

@app.route('/user_dashboard')
def user_dashboard():
    if 'user_id' not in session: return redirect(url_for('login'))
    
    category = request.args.get('category')
    search_query = request.args.get('q')
    
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    
    sql = "SELECT * FROM recipes WHERE 1=1"
    params = []

    if category and category != 'All':
        sql += " AND category = %s"
        params.append(category)
    if search_query:
        sql += " AND title LIKE %s"
        params.append(f"%{search_query}%")
        
    cursor.execute(sql, params)
    recipes = cursor.fetchall()
    conn.close()
    return render_template('user_dashboard.html', recipes=recipes)

@app.route('/admin_dashboard')
def admin_dashboard():
    if 'user_id' not in session or session.get('role') != 'admin':
        return redirect(url_for('login'))
    
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM recipes ORDER BY created_at DESC")
    recipes = cursor.fetchall()
    conn.close()
    return render_template('admin_dashboard.html', recipes=recipes)

# --- ADD RECIPE ROUTE (File Upload + Time Fields) ---
@app.route('/add_recipe', methods=['GET', 'POST'])
def add_recipe():
    if 'user_id' not in session or session.get('role') != 'admin':
        return redirect(url_for('login'))
    
    if request.method == 'POST':
        title = request.form['title']
        category = request.form['category']
        description = request.form['description']
        ingredients = request.form['ingredients']
        instructions = request.form['instructions']
        
        # Handle Time Fields (Set to 0 if empty)
        prep_time = request.form.get('prep_time')
        cook_time = request.form.get('cook_time')
        
        if not prep_time: prep_time = 0
        if not cook_time: cook_time = 0
        
        # --- HANDLE FILE UPLOAD ---
        image_path = None # Default value
        
        if 'image' in request.files:
            file = request.files['image']
            if file and allowed_file(file.filename):
                filename = secure_filename(file.filename)
                # Save file to static/uploads/filename.jpg
                file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
                # Save the PATH to the database
                image_path = f"static/uploads/{filename}"
        
        # If no file uploaded, use a placeholder or handle error
        if not image_path:
            image_path = "https://via.placeholder.com/150?text=No+Image"

        # --- DATABASE INSERT ---
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Note: We insert into 'image_url' because that is the column name in your DB
        sql_query = """
            INSERT INTO recipes 
            (title, image_url, category, description, ingredients, instructions, prep_time, cook_time, created_at) 
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NOW())
        """
        
        cursor.execute(sql_query, (title, image_path, category, description, ingredients, instructions, prep_time, cook_time))
        
        conn.commit()
        conn.close()
        
        flash('Recipe added successfully!', 'success')
        return redirect(url_for('admin_dashboard'))
        
    return render_template('add_recipe.html')

@app.route('/delete_recipe/<int:id>')
def delete_recipe(id):
    if 'user_id' not in session or session.get('role') != 'admin': return redirect(url_for('login'))
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM recipes WHERE id = %s", (id,))
    conn.commit()
    conn.close()
    flash('Recipe deleted.', 'warning')
    return redirect(url_for('admin_dashboard'))

@app.route('/recipe/<int:id>')
def view_recipe(id):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM recipes WHERE id = %s", (id,))
    recipe = cursor.fetchone()
    conn.close()
    return render_template('view_recipe.html', recipe=recipe)

# --- TOGGLE FEATURED ROUTE ---
@app.route('/toggle_featured/<int:id>')
def toggle_featured(id):
    # Security Check
    if 'user_id' not in session or session.get('role') != 'admin':
        return redirect(url_for('login'))
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # This SQL command flips the value: NOT 0 = 1, NOT 1 = 0
    cursor.execute("UPDATE recipes SET featured = NOT featured WHERE id = %s", (id,))
    
    conn.commit()
    conn.close()
    
    # Don't flash a message to keep it fast and smooth
    return redirect(url_for('admin_dashboard'))

# --- SIGN UP ROUTE ---
@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # 1. Check if username already exists
        cursor.execute("SELECT * FROM users WHERE username = %s", (username,))
        existing_user = cursor.fetchone()
        
        if existing_user:
            flash('Username already exists! Please choose another.', 'danger')
            conn.close()
            return redirect(url_for('signup'))
        
        # 2. Insert new user (Default role is 'user')
        # NOTE: For a real app, you should hash passwords using werkzeug.security
        insert_query = "INSERT INTO users (username, password, role) VALUES (%s, %s, 'user')"
        cursor.execute(insert_query, (username, password))
        
        conn.commit()
        conn.close()
        
        flash('Account created successfully! Please login.', 'success')
        return redirect(url_for('login'))
        
    return render_template('signup.html')

if __name__ == '__main__':
    app.run(debug=True)