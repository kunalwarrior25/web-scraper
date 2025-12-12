from flask import Flask, render_template, request, jsonify, session, send_file, abort
import os
import importlib.util
import json
import logging
from pathlib import Path
import csv
from io import StringIO, BytesIO

# Initialize Flask app
app = Flask(__name__)

# 🛑 CRITICAL: Add a secret key to use Flask's session feature
# Replace this with a strong, random key in production!
app.secret_key = 'your_super_secret_key_for_scraper_v1_2025' 

# Setup basic logging
logging.basicConfig(level=logging.INFO, format='[%(asctime)s] %(levelname)s: %(message)s')
logger = logging.getLogger(__name__)

# --- Helper Functions for Dynamic Module Loading ---

def get_available_sites():
    """Dynamically finds all subdirectories (scrapers) in the 'websites' folder."""
    base_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "websites")
    if not os.path.exists(base_path):
        return []

    folders = []
    for entry in os.scandir(base_path):
        if entry.is_dir() and not entry.name.startswith('__'):
            folders.append(entry.name)
    return folders

def load_scraper_module(site_name):
    """Dynamically loads the 'category.py' file from the specified site folder."""
    module_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 
                               f"websites/{site_name}/category.py")
    
    if not os.path.exists(module_path):
        raise FileNotFoundError(f"Scraper module not found for site: {site_name}. Expected file: {module_path}")

    spec = importlib.util.spec_from_file_location(f"websites.{site_name}.category", module_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

# --- Flask Routes ---

@app.route("/")
def home():
    """Renders the main interactive scraper UI (index.html)."""
    folders = get_available_sites()
    return render_template("index.html", folders=folders)

@app.route("/scrape", methods=["POST"])
def scrape():
    """
    Executes the scrape. Stores results or error in Flask session and returns item count.
    """
    data = request.get_json()
    url = data.get("url")
    site = data.get("site")

    if not url or not site:
        return jsonify({"error": "URL and site are required"}), 400

    try:
        logger.info(f"Scrape requested: site={site} url={url}")
        scraper_module = load_scraper_module(site)
        html = scraper_module.fetch_page(url)

        if not html:
            raise Exception("Failed to fetch page content. Check URL or connection/VPN.")

        items = scraper_module.parse_html(html)

        # Persist results to websites/<site>/results.json for later download/inspection
        base_dir = Path(os.path.dirname(os.path.abspath(__file__))) / 'websites' / site
        base_dir.mkdir(parents=True, exist_ok=True)
        out_path = base_dir / 'results.json'
        try:
            with open(out_path, 'w', encoding='utf-8') as f:
                json.dump(items, f, ensure_ascii=False, indent=2)
            logger.info(f"Saved {len(items)} items to {out_path}")
        except Exception as werr:
            logger.error(f"Failed to write results.json: {werr}")

        # Store only the site and results filename in session (avoid storing large data in cookie)
        session['scrape_site'] = site
        session['results_file'] = out_path.name

        logger.info(f"Scrape successful: site={site} items={len(items)}")
        return jsonify({"items_count": len(items), "site": site, "success": True})

    except Exception as e:
        logger.exception("Scrape failed")
        session['scrape_error'] = str(e)
        session['scrape_site'] = site
        return jsonify({"error": str(e), "site": site, "success": False}), 500


@app.route('/download/<format_type>', methods=['GET'])
def download_results(format_type):
    """Download results in JSON, CSV, or Excel format."""
    site = request.args.get('site') or session.get('scrape_site')
    
    if not site:
        abort(400, description="Site parameter is required")
    
    base_dir = Path(os.path.dirname(os.path.abspath(__file__))) / 'websites' / site
    results_path = base_dir / 'results.json'
    
    if not results_path.exists():
        logger.warning(f"Download requested but file not found: {results_path}")
        abort(404, description="Results file not found for site")
    
    try:
        with open(results_path, 'r', encoding='utf-8') as f:
            items = json.load(f)
    except Exception as e:
        logger.error(f"Failed to read results file: {e}")
        abort(500, description="Failed to read results file")
    
    if format_type == 'json':
        return send_file(
            BytesIO(json.dumps(items, ensure_ascii=False, indent=2).encode('utf-8')),
            mimetype='application/json',
            as_attachment=True,
            download_name=f"{site}-results.json"
        )
    
    elif format_type == 'csv':
        output = StringIO()
        if items:
            fieldnames = items[0].keys()
            writer = csv.DictWriter(output, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(items)
        
        return send_file(
            BytesIO(output.getvalue().encode('utf-8')),
            mimetype='text/csv',
            as_attachment=True,
            download_name=f"{site}-results.csv"
        )
    
    elif format_type == 'excel':
        try:
            from openpyxl import Workbook
            
            wb = Workbook()
            ws = wb.active
            ws.title = "Results"
            
            if items:
                fieldnames = list(items[0].keys())
                ws.append(fieldnames)
                
                for item in items:
                    row = [item.get(field, '') for field in fieldnames]
                    ws.append(row)
            
            excel_file = BytesIO()
            wb.save(excel_file)
            excel_file.seek(0)
            
            return send_file(
                excel_file,
                mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                as_attachment=True,
                download_name=f"{site}-results.xlsx"
            )
        except ImportError:
            logger.error("openpyxl is not installed")
            abort(500, description="Excel export not available. Install openpyxl.")
    
    else:
        abort(400, description="Invalid format. Use 'json', 'csv', or 'excel'.")

@app.route("/display_results", methods=["GET"])
def display_results():
    """
    Retrieves data and error from the Flask session and renders results.html.
    """
    # 🛑 Retrieve data and error from session, using .pop() to clear the session keys afterwards
    error = session.pop('scrape_error', None)
    site = session.pop('scrape_site', None)
    results_file = session.pop('results_file', None)

    items = []
    if site and results_file:
        out_path = Path(os.path.dirname(os.path.abspath(__file__))) / 'websites' / site / results_file
        if out_path.exists():
            try:
                with open(out_path, 'r', encoding='utf-8') as f:
                    items = json.load(f)
            except Exception as e:
                error = error or f"Failed to load results file: {e}"
        else:
            error = error or "Results file not found on server."

    # Ensure site display value
    site_display = site or 'N/A'

    # Render the results page
    return render_template("results.html", items=items, error=error, site=site_display)


if __name__ == "__main__":
    app.run(debug=True)