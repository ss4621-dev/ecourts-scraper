#!/usr/bin/env python3
"""
Court Case Management System - Real Integration with New Delhi District Courts
"""
import os
import sys
from flask import Flask, render_template, request, jsonify, session, flash, send_file, redirect, url_for
import json
from datetime import datetime
import logging
from io import BytesIO

# Add src to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from src.court_scraper import CourtScraper
from src.captcha_handler import CaptchaHandler
from src.pdf_generator import PDFGenerator

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.secret_key = 'court_system_real_2024_secret'
app.config['SESSION_TYPE'] = 'filesystem'

# Initialize handlers
scraper = CourtScraper()
captcha_handler = CaptchaHandler()
pdf_generator = PDFGenerator()

def now():
    return datetime.now()

@app.context_processor
def utility_processor():
    return {
        'now': datetime.now,
        'current_year': datetime.now().year
    }

@app.route('/')
def index():
    """Home page"""
    return render_template('index.html')

@app.route('/search')
def search():
    """Case search page"""
    return render_template('search.html')

@app.route('/causelist')
def causelist():
    """Cause list page"""
    return render_template('causelist.html')

@app.route('/get-captcha')
def get_captcha():
    """Get fresh captcha from court website"""
    try:
        captcha_data = captcha_handler.get_real_captcha()
        
        if captcha_data['success']:
            # Store session info for form submission
            session['court_session'] = captcha_data.get('session_data', {})
            session['captcha_source'] = captcha_data.get('source', 'Unknown')
            
            return jsonify({
                'success': True,
                'captcha_image': captcha_data['captcha_image'],
                'message': 'Real captcha from New Delhi District Courts'
            })
        else:
            return jsonify({
                'success': False,
                'error': captcha_data['error'],
                'message': 'Failed to fetch captcha from court website'
            })
            
    except Exception as e:
        logger.error(f"Captcha error: {str(e)}")
        return jsonify({
            'success': False,
            'error': str(e)
        })

@app.route('/search-cases', methods=['POST'])
def search_cases():
    """Perform real case search with court website"""
    try:
        # Get form data
        cnr_number = request.form.get('cnr_number', '').strip()
        case_type = request.form.get('case_type', '').strip()
        case_number = request.form.get('case_number', '').strip()
        case_year = request.form.get('case_year', '').strip()
        captcha_text = request.form.get('captcha_text', '').strip()
        
        # Validate inputs
        if not captcha_text:
            flash('Please enter the captcha text', 'error')
            return redirect('/search')
        
        if not cnr_number and not (case_type and case_number and case_year):
            flash('Please provide either CNR number OR Case Type + Case Number + Case Year', 'error')
            return redirect('/search')
        
        logger.info(f"Searching cases: CNR={cnr_number}, Case={case_type}/{case_number}/{case_year}")
        
        # Perform search with court website
        search_params = {
            'cnr_number': cnr_number,
            'case_type': case_type,
            'case_number': case_number, 
            'case_year': case_year,
            'captcha_text': captcha_text,
            'session_data': session.get('court_session', {})
        }
        
        results = scraper.search_cases(search_params)
        
        if results['success']:
            cases = results['cases']
            session['last_search_results'] = cases
            session['search_params'] = search_params
            
            if cases:
                flash(f'Found {len(cases)} case(s) from court records', 'success')
            else:
                flash('No cases found matching your criteria in court records', 'warning')
                
            return render_template('results.html', 
                                 cases=cases, 
                                 search_type='case_search',
                                 search_params=search_params)
        else:
            flash(f'Search failed: {results["error"]}', 'error')
            return redirect('/search')
            
    except Exception as e:
        logger.error(f"Search error: {str(e)}")
        flash(f'Search error: {str(e)}', 'error')
        return redirect('/search')

@app.route('/get-causelist', methods=['POST'])
def get_causelist():
    """Get real cause list from court website"""
    try:
        date = request.form.get('date', '').strip()
        court_complex = request.form.get('court_complex', '').strip()
        court_type = request.form.get('court_type', '').strip()
        captcha_text = request.form.get('captcha_text', '').strip()
        
        if not captcha_text:
            flash('Please enter the captcha text', 'error')
            return redirect('/causelist')
        
        logger.info(f"Fetching cause list: Date={date}, Court={court_complex}, Type={court_type}")
        
        # Get cause list from court website
        cause_list_params = {
            'date': date,
            'court_complex': court_complex,
            'court_type': court_type,
            'captcha_text': captcha_text,
            'session_data': session.get('court_session', {})
        }
        
        results = scraper.get_cause_list(cause_list_params)
        
        if results['success']:
            cases = results['cases']
            session['last_cause_list'] = cases
            session['cause_list_params'] = cause_list_params
            
            if cases:
                flash(f'Found {len(cases)} cases in cause list', 'success')
            else:
                flash('No cases found in cause list for selected criteria', 'warning')
                
            return render_template('results.html',
                                 cases=cases,
                                 search_type='cause_list',
                                 search_params=cause_list_params)
        else:
            flash(f'Failed to fetch cause list: {results["error"]}', 'error')
            return redirect('/causelist')
            
    except Exception as e:
        logger.error(f"Cause list error: {str(e)}")
        flash(f'Error fetching cause list: {str(e)}', 'error')
        return redirect('/causelist')

@app.route('/download-pdf/<search_type>')
def download_pdf(search_type):
    """Download search results as PDF"""
    try:
        if search_type == 'case_search':
            cases = session.get('last_search_results', [])
            title = 'Case Search Results'
            params = session.get('search_params', {})
        elif search_type == 'cause_list':
            cases = session.get('last_cause_list', [])
            title = 'Cause List'
            params = session.get('cause_list_params', {})
        else:
            flash('Invalid download request', 'error')
            return redirect('/')
        
        if not cases:
            flash('No data available for download', 'warning')
            return redirect('/')
        
        # Generate PDF
        pdf_buffer = pdf_generator.generate_case_pdf(cases, title, params)
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{search_type}_{timestamp}.pdf"
        
        return send_file(
            pdf_buffer,
            as_attachment=True,
            download_name=filename,
            mimetype='application/pdf'
        )
        
    except Exception as e:
        logger.error(f"PDF generation error: {str(e)}")
        flash(f'Error generating PDF: {str(e)}', 'error')
        return redirect('/')

@app.route('/download-causelist-pdf')
def download_causelist_pdf():
    """Direct cause list PDF download"""
    try:
        # Get current cause list data
        date = request.args.get('date', datetime.now().strftime("%Y-%m-%d"))
        
        # This would fetch fresh data - you might want to implement this
        # For now, use session data
        cases = session.get('last_cause_list', [])
        
        if not cases:
            flash('No cause list data available', 'warning')
            return redirect('/causelist')
        
        pdf_buffer = pdf_generator.generate_cause_list_pdf(cases, date)
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"cause_list_{timestamp}.pdf"
        
        return send_file(
            pdf_buffer,
            as_attachment=True,
            download_name=filename,
            mimetype='application/pdf'
        )
        
    except Exception as e:
        logger.error(f"Cause list PDF error: {str(e)}")
        flash(f'Error generating cause list PDF: {str(e)}', 'error')
        return redirect('/causelist')

if __name__ == '__main__':
    # Create necessary directories
    os.makedirs('downloads', exist_ok=True)
    os.makedirs('static/css', exist_ok=True)
    os.makedirs('static/js', exist_ok=True)
    
    print("🚀 Starting Real Court Case Management System")
    print("🌐 Integrated with: New Delhi District Courts")
    print("📄 Features: Real captcha, Case search, Cause lists, PDF downloads")
    print("🔗 Access: http://localhost:5000")
    print("\n⏹️  Press Ctrl+C to stop")
    
    app.run(debug=True, host='0.0.0.0', port=5000)