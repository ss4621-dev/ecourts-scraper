import requests
import base64
import re
import time
import random
from bs4 import BeautifulSoup
import logging
from urllib.parse import urljoin

logger = logging.getLogger(__name__)

class CaptchaHandler:
    def __init__(self):
        self.base_url = "https://newdelhi.dcourts.gov.in"
    
    def get_real_captcha(self):
        """
        Get fresh captcha from New Delhi District Courts with proper session handling
        """
        try:
            # Create new session for each request to avoid caching
            session = requests.Session()
            session.headers.update({
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,image/apng,*/*;q=0.8',
                'Accept-Language': 'en-US,en;q=0.9',
                'Cache-Control': 'no-cache',
                'Pragma': 'no-cache'
            })
            
            logger.info("🔄 Creating new session for fresh captcha...")
            
            # Try multiple endpoints that might have captcha
            endpoints = [
                "/cause-list-%e2%81%84-daily-board/",
                "/case-status/", 
                "/ecourts/",
                "/judgments/",
                "/"
            ]
            
            for endpoint in endpoints:
                try:
                    url = self.base_url + endpoint
                    logger.info(f"🔍 Trying endpoint: {url}")
                    
                    response = session.get(url, timeout=10)
                    if response.status_code != 200:
                        continue
                    
                    # Look for captcha in the page
                    captcha_data = self.extract_captcha_from_response(session, response, url)
                    if captcha_data and captcha_data['success']:
                        logger.info("✅ Successfully fetched fresh captcha")
                        return captcha_data
                        
                except Exception as e:
                    logger.warning(f"Endpoint {endpoint} failed: {str(e)}")
                    continue
            
            return {
                'success': False, 
                'error': 'Could not find captcha on any court website page',
                'message': 'Court website might be temporarily unavailable'
            }
            
        except Exception as e:
            logger.error(f"❌ Captcha fetch failed: {str(e)}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def extract_captcha_from_response(self, session, response, page_url):
        """Extract captcha from HTTP response"""
        try:
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Look for captcha images with multiple strategies
            captcha_selectors = [
                'img[src*="captcha"]',
                'img[src*="Captcha"]', 
                'img[src*="CAPTCHA"]',
                'img[src*="security"]',
                'img[src*="code"]',
                'img[alt*="captcha"]',
                'img[alt*="Captcha"]',
            ]
            
            captcha_img = None
            for selector in captcha_selectors:
                captcha_img = soup.select_one(selector)
                if captcha_img:
                    break
            
            if not captcha_img:
                logger.warning("No captcha image found with standard selectors")
                # Try to find any image that might be captcha
                all_images = soup.find_all('img')
                for img in all_images:
                    src = img.get('src', '').lower()
                    if any(keyword in src for keyword in ['captcha', 'security', 'code', 'verify']):
                        captcha_img = img
                        break
            
            if not captcha_img:
                return {'success': False, 'error': 'No captcha image found on page'}
            
            # Get captcha image URL
            captcha_src = captcha_img.get('src', '')
            if not captcha_src:
                return {'success': False, 'error': 'Captcha image has no source'}
            
            # Build absolute URL
            if captcha_src.startswith('//'):
                captcha_url = 'https:' + captcha_src
            elif captcha_src.startswith('/'):
                captcha_url = self.base_url + captcha_src
            elif captcha_src.startswith('http'):
                captcha_url = captcha_src
            else:
                captcha_url = urljoin(page_url, captcha_src)
            
            logger.info(f"📷 Found captcha at: {captcha_url}")
            
            # Add cache busting parameter
            if '?' in captcha_url:
                captcha_url += f"&_t={int(time.time())}"
            else:
                captcha_url += f"?_t={int(time.time())}"
            
            # Download captcha image
            captcha_response = session.get(captcha_url, timeout=10)
            
            if captcha_response.status_code == 200:
                # Verify it's an image
                content_type = captcha_response.headers.get('content-type', '')
                if not content_type.startswith('image/'):
                    return {'success': False, 'error': 'Captcha URL did not return an image'}
                
                # Convert to base64 for web display
                captcha_base64 = base64.b64encode(captcha_response.content).decode('utf-8')
                data_format = f"data:{content_type};base64,{captcha_base64}"
                
                # Extract form details
                form_data = self.extract_form_details(soup, page_url)
                
                return {
                    'success': True,
                    'captcha_image': data_format,
                    'session_data': {
                        'cookies': dict(session.cookies),
                        'form_action': form_data.get('action', page_url),
                        'form_fields': form_data.get('fields', {}),
                        'captcha_field': form_data.get('captcha_field', 'captcha_input'),
                        'user_agent': session.headers['User-Agent']
                    },
                    'source': page_url,
                    'timestamp': time.time(),
                    'message': 'Fresh captcha from New Delhi District Courts'
                }
            else:
                return {'success': False, 'error': f'Failed to download captcha: HTTP {captcha_response.status_code}'}
                
        except Exception as e:
            logger.error(f"Captcha extraction error: {str(e)}")
            return {'success': False, 'error': f'Extraction failed: {str(e)}'}
    
    def extract_form_details(self, soup, page_url):
        """Extract form details for submission"""
        try:
            forms = soup.find_all('form')
            target_form = None
            
            # Find form that likely contains captcha
            for form in forms:
                form_html = str(form).lower()
                if any(keyword in form_html for keyword in ['captcha', 'security', 'code', 'verify']):
                    target_form = form
                    break
            
            # If no specific form found, use the first form or main form
            if not target_form:
                target_form = soup.find('form', id=re.compile(r'main|search|form', re.I))
                if not target_form and forms:
                    target_form = forms[0]
            
            if not target_form:
                return {
                    'action': page_url,
                    'fields': {},
                    'captcha_field': 'captcha_input'
                }
            
            # Get form action
            form_action = target_form.get('action', '')
            if form_action:
                if form_action.startswith('//'):
                    form_action = 'https:' + form_action
                elif form_action.startswith('/'):
                    form_action = self.base_url + form_action
                elif not form_action.startswith('http'):
                    form_action = urljoin(page_url, form_action)
            else:
                form_action = page_url
            
            # Extract form fields
            fields = {}
            for input_tag in target_form.find_all(['input', 'select']):
                name = input_tag.get('name')
                value = input_tag.get('value', '')
                input_type = input_tag.get('type', '').lower()
                
                if name and input_type not in ['submit', 'button', 'image']:
                    fields[name] = value
            
            # Identify captcha field
            captcha_field = 'captcha_input'
            for field_name in fields.keys():
                if any(keyword in field_name.lower() for keyword in ['captcha', 'code', 'security', 'verify']):
                    captcha_field = field_name
                    break
            
            return {
                'action': form_action,
                'fields': fields,
                'captcha_field': captcha_field
            }
            
        except Exception as e:
            logger.warning(f"Form extraction failed: {str(e)}")
            return {
                'action': page_url,
                'fields': {},
                'captcha_field': 'captcha_input'
            }