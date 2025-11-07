from flask import Flask, render_template, request, redirect, url_for, session
from flask_login import LoginManager, current_user, login_required
from db_models import db, User, SearchHistory, create_tables, insert_sample
from auth_config import Config
from auth_routes import auth_bp, init_oauth
import pandas as pd
from scrapers.amazon_scraper import scrape_amazon
from scrapers.flipkart_scraper import scrape_flipkart
from scrapers.ebay_scraper import scrape_ebay
from scrapers.snapdeal_scraper import scrape_snapdeal
import time, random
from datetime import datetime

app = Flask(__name__)
app.config.from_object(Config)

# Initialize extensions
db.init_app(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'auth.login'
login_manager.login_message = 'Please log in to access this page.'

# Initialize OAuth
init_oauth(app)

# Register blueprints
app.register_blueprint(auth_bp, url_prefix='/auth')

SCRAPERS = {
    "amazon": scrape_amazon,
    "flipkart": scrape_flipkart,
    "ebay": scrape_ebay,
    "snapdeal": scrape_snapdeal
}

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(user_id)

@app.route("/", methods=["GET", "POST"])
@login_required
def index():
    results = []
    error = None
    form_data = {}  # Initialize form data

    if request.method == "POST":
        try:
            # Store form data in session to preserve it
            session['form_data'] = {
                'brand': request.form.get("brand", "").strip(),
                'product': request.form.get("product", "").strip(),
                'website': request.form.get("website", "").lower().strip(),
                'oem_number': request.form.get("oem_number", "").strip(),
                'asin_number': request.form.get("asin_number", "").strip()
            }
            
            brand = session['form_data']['brand']
            product = session['form_data']['product']
            website = session['form_data']['website']
            oem_number = session['form_data']['oem_number']
            asin_number = session['form_data']['asin_number']
            file = request.files.get("file")

            # Save search history for manual searches
            if brand and product and not file:
                search = SearchHistory(
                    user_id=current_user.id,
                    brand=brand,
                    product=product,
                    oem_number=oem_number or None,
                    asin_number=asin_number or None,
                    website=website or None,
                    search_type='manual'
                )
                db.session.add(search)
                db.session.commit()

            # --- Bulk Upload ---
            if file and file.filename:
                # Clear form data for bulk uploads since we're not using manual form
                session.pop('form_data', None)
                
                df = pd.read_excel(file) if file.filename.endswith(".xlsx") else pd.read_csv(file)

                # Save bulk search history
                bulk_search = SearchHistory(
                    user_id=current_user.id,
                    brand="Bulk Upload",
                    product=f"{len(df)} products",
                    search_type='bulk'
                )
                db.session.add(bulk_search)
                db.session.commit()

                for _, row in df.iterrows():
                    brand = str(row.get("Brand", "")).strip()
                    product = str(row.get("Product", "")).strip()
                    site = str(row.get("Website Name", "")).lower().strip()
                    oem = str(row.get("OEM Number", "")).strip()
                    asin = str(row.get("ASIN Number", "")).strip()

                    # Skip rows missing required fields
                    if not brand or not product:
                        continue

                    sites_to_scrape = SCRAPERS.keys() if not site else [site]

                    for site_name in sites_to_scrape:
                        if site_name not in SCRAPERS:
                            continue
                        scraper = SCRAPERS[site_name]

                        if site_name == "amazon":
                            data = scraper(brand,product)
                        else:
                            data = scraper(brand, product, oem, asin)

                        if "error" not in data:
                            for d in data["data"]:
                                d["WEBSITE"] = site_name.capitalize()
                                results.append(d)
                        else:
                            error = data["error"]

                        if site_name == "amazon":
                            wait = random.uniform(10, 25)
                            time.sleep(wait)

            # --- Manual Input ---
            else:
                # Require brand and product for manual entry
                if not brand or not product:
                    error = "Both Brand and Product fields are required."
                else:
                    sites_to_scrape = SCRAPERS.keys() if not website else [website]

                    for site in sites_to_scrape:
                        if site not in SCRAPERS:
                            continue
                        scraper = SCRAPERS[site]
                        data = scraper(brand, product, oem_number, asin_number)

                        if "error" in data:
                            error = data["error"]
                        else:
                            for d in data["data"]:
                                d["WEBSITE"] = site.capitalize()
                                results.append(d)

            # --- If nothing scraped and no explicit error ---
            if not results and not error:
                error = "No results found. Please check your input or try again later."

        except Exception as e:
            error = f"Error: {str(e)}"
    else:
        # GET request - load form data from session if available
        form_data = session.get('form_data', {})
        # Clear form data after displaying it once to avoid persistence on page refresh
        session.pop('form_data', None)

    return render_template("index.html", results=results, error=error, form_data=form_data)

@app.route('/profile')
@login_required
def profile():
    search_history = SearchHistory.query.filter_by(user_id=current_user.id)\
        .order_by(SearchHistory.created_at.desc())\
        .limit(20)\
        .all()
    return render_template('profile.html', search_history=search_history)

@app.route('/delete-search/<search_id>', methods=['POST'])
@login_required
def delete_search(search_id):
    search = SearchHistory.query.filter_by(id=search_id, user_id=current_user.id).first()
    if search:
        db.session.delete(search)
        db.session.commit()
    return redirect(url_for('profile'))

if __name__ == "__main__":
    # Create tables automatically
    create_tables(app)
    insert_sample(app) 
    app.run(debug=True)
# from flask import Flask, render_template, request
# import pandas as pd
# from scrapers.amazon_scraper import scrape_amazon
# from scrapers.flipkart_scraper import scrape_flipkart
# from scrapers.ebay_scraper import scrape_ebay
# from scrapers.snapdeal_scraper import scrape_snapdeal
# import time,random

# app = Flask(__name__)

# SCRAPERS = {
#     "amazon": scrape_amazon,
#     "flipkart": scrape_flipkart,
#     "ebay": scrape_ebay,
#     "snapdeal": scrape_snapdeal
# }

# @app.route("/", methods=["GET", "POST"])
# def index():
#     results = []
#     error = None

#     if request.method == "POST":
#         try:
#             brand = request.form.get("brand", "").strip()
#             product = request.form.get("product", "").strip()
#             website = request.form.get("website", "").lower().strip()
#             oem_number = request.form.get("oem_number", "").strip()
#             asin_number = request.form.get("asin_number", "").strip()
#             file = request.files.get("file")

#             # --- Bulk Upload ---
#             if file and file.filename:
#                 df = pd.read_excel(file) if file.filename.endswith(".xlsx") else pd.read_csv(file)

#                 for _, row in df.iterrows():
#                     brand = str(row.get("Brand", "")).strip()
#                     product = str(row.get("Product", "")).strip()
#                     site = str(row.get("Website Name", "")).lower().strip()
#                     oem = str(row.get("OEM Number", "")).strip()
#                     asin = str(row.get("ASIN Number", "")).strip()

#                     # Skip rows missing required fields
#                     if not brand or not product:
#                         continue

#                     sites_to_scrape = SCRAPERS.keys() if not site else [site]

#                     for site_name in sites_to_scrape:
#                         if site_name not in SCRAPERS:
#                             continue
#                         scraper = SCRAPERS[site_name]

#                         if site_name == "amazon":
#                             data = scraper(brand,product)
#                         else:
#                             data = scraper(brand, product, oem, asin)

#                         if "error" not in data:
#                             for d in data["data"]:
#                                 d["WEBSITE"] = site_name.capitalize()
#                                 results.append(d)
#                         else:
#                             error = data["error"]

#                         if site_name == "amazon":
#                             wait = random.uniform(10, 25)
#                             time.sleep(wait)

#             # --- Manual Input ---
#             else:
#                 # Require brand and product for manual entry
#                 if not brand or not product:
#                     error = "Both Brand and Product fields are required."
#                 else:
#                     sites_to_scrape = SCRAPERS.keys() if not website else [website]

#                     for site in sites_to_scrape:
#                         if site not in SCRAPERS:
#                             continue
#                         scraper = SCRAPERS[site]
#                         data = scraper(brand, product, oem_number, asin_number)

#                         if "error" in data:
#                             error = data["error"]
#                         else:
#                             for d in data["data"]:
#                                 d["WEBSITE"] = site.capitalize()
#                                 results.append(d)

#             # --- If nothing scraped and no explicit error ---
#             if not results and not error:
#                 error = "No results found. Please check your input or try again later."

#         except Exception as e:
#             error = f"Error: {str(e)}"

#     return render_template("index.html", results=results, error=error)

# if __name__ == "__main__":
#     app.run(debug=True)
