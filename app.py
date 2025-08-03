import os
import json
import logging
from urllib.parse import urlparse
from flask import Flask, render_template, request, flash
import requests
import re

# Configure logging
logging.basicConfig(level=logging.DEBUG)

# Create Flask app
app = Flask(__name__)
app.secret_key = os.environ.get("SESSION_SECRET", "dev-secret-key")

# OpenRouter API setup
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY")
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1/chat/completions"

if not OPENROUTER_API_KEY:
    logging.error("OPENROUTER_API_KEY not set")
else:
    logging.info("OpenRouter API key loaded")


def validate_url(url):
    """Validates a URL's format"""
    try:
        result = urlparse(url)
        return all([result.scheme, result.netloc])
    except:
        return False


def generate_risk_assessment(business_name, location, website):
    if not OPENROUTER_API_KEY:
        raise Exception("Missing OpenRouter API key")

    prompt = f"""
You are a professional risk analyst conducting a tailored risk review for a specific business or individual.

Subject: "{business_name}", located in or near {location}.
Website: {website if website else "Not provided"}

Your goal is to gather real-world data, cross-reference online information, and produce a risk profile that is specific to this entity — not to the general industry it belongs to.

Return a concise report in clean JSON format with the following structure:

{{
  "business_name": "...",
  "known_aliases": [...],
  "overall_risk_rating": "Low/Medium/High",
  "risk_score": "1-10",
  "final_recommendation": "Proceed / Proceed with Caution / Withhold",
  "summary": "Short summary of entity-specific findings",

  "identity_presence": {{
    "registered_entity": "...",
    "abn_acn": "...",
    "registered_address": "...",
    "known_locations": [...],
    "website": "... [UNVERIFIED]",
    "social_media": [...],
    "contact_info": [...]
  }},

  "key_people": {{
    "directors_or_owners": [...],
    "known_aliases": [...],
    "connections_to_other_entities": [...],
    "potential_nominee_patterns": "..."
  }},

  "customer_perception": {{
    "review_summary": "...",
    "ratings": {{"ProductReview": "...", "Trustpilot": "..."}},
    "forum_mentions": [...],
    "sample_complaints": [...]
  }},

  "red_flags_whois": {{
    "domain_info": {{
      "domain": "...",
      "created_date": "...",
      "registrar": "...",
      "country": "...",
      "is_recent": true/false,
      "privacy_protected": true/false
    }},
    "website_anomalies": [...],
    "public_blacklists": [...],
    "warning_patterns": [...]
  }},

  "analyst_notes": {{
    "key_recommendations": [...],
    "investigator_notes": "..."
  }}
}}

⚠️ Mark all URLs and data as [UNVERIFIED - MANUAL CHECK REQUIRED].
⚠️ Based on training data only — analyst must verify all findings manually.
"""

    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        "X-Title": "RiskGPT: RiskLens [BETA]"
    }

    data = {
        "model": "anthropic/claude-3.5-sonnet:beta",
        "messages": [
            {
                "role": "system",
                "content": "You are RiskLens, a professional risk analyst. Focus on entity-specific patterns and evidence. Avoid generic industry profiles."
            },
            {
                "role": "user",
                "content": prompt
            }
        ],
        "max_tokens": 2000,
        "response_format": {"type": "json_object"}
    }

    try:
        response = requests.post(OPENROUTER_BASE_URL, headers=headers, json=data)
        response.raise_for_status()
        result = response.json()
        raw_content = result["choices"][0]["message"]["content"]
        cleaned = re.sub(r'[\x00-\x1f\x7f-\x9f]', '', raw_content)

        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', cleaned, re.DOTALL)
            if match:
                return json.loads(match.group(1))
            raise

    except Exception as e:
        logging.error(f"Risk generation error: {e}")
        raise Exception(f"Failed to generate risk assessment: {e}")


@app.route('/', methods=['GET', 'POST'])
def index():
    risk_assessment = None
    loading = False

    if request.method == 'POST':
        business_name = request.form.get('business_name', '').strip()
        location = request.form.get('location', '').strip()
        website = request.form.get('website', '').strip()

        errors = []
        if not business_name:
            errors.append("Business name is required")
        if not location:
            errors.append("Location is required")
        if website and not validate_url(website):
            errors.append("Please enter a valid website URL (http:// or https://)")

        if errors:
            for error in errors:
                flash(error, 'error')
        else:
            try:
                loading = True
                risk_assessment = generate_risk_assessment(business_name, location, website)
                flash("Risk assessment generated!", 'success')
            except Exception as e:
                flash(str(e), 'error')
                logging.error(str(e))

    return render_template('index.html', risk_assessment=risk_assessment, loading=loading)


@app.errorhandler(404)
def not_found(error):
    return render_template('index.html'), 404

@app.errorhandler(500)
def server_error(error):
    flash("Internal server error — try again.", 'error')
    return render_template('index.html'), 500

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)
