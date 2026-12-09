import json
import os
import re
import urllib.parse
from datetime import datetime
import io
import base64
import time
import secrets
from collections import defaultdict

from flask import Flask, render_template, request, jsonify, abort
import requests
from urllib3.exceptions import InsecureRequestWarning
import qrcode

requests.packages.urllib3.disable_warnings(category=InsecureRequestWarning)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app = Flask(
    __name__,
    static_folder=os.path.join(BASE_DIR, "static"),
    template_folder=os.path.join(BASE_DIR, "templates"),
)


def load_or_generate_secret_key():
    """Load or generate a secret key for Flask without failing on read-only filesystems."""
    env_key = os.environ.get("FLASK_SECRET_KEY")
    if env_key and len(env_key.strip()) >= 16:
        return env_key.strip()

    if os.environ.get("VERCEL"):
        return secrets.token_hex(32)

    secret_file = os.path.join(BASE_DIR, ".flask_secret")
    try:
        if os.path.exists(secret_file):
            with open(secret_file, "r", encoding="utf-8") as f:
                key = f.read().strip()
                if len(key) >= 32:
                    return key
        new_key = secrets.token_hex(32)
        with open(secret_file, "w", encoding="utf-8") as f:
            f.write(new_key)
        try:
            os.chmod(secret_file, 0o600)
        except Exception:
            pass
        return new_key
    except Exception:
        return secrets.token_hex(32)


app.secret_key = load_or_generate_secret_key()
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024
app.config["TEMPLATES_AUTO_RELOAD"] = True


@app.after_request
def add_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline'; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com; "
        "img-src 'self' data:; "
        "connect-src 'self'; "
        "frame-ancestors 'none'; "
        "base-uri 'self'; "
        "form-action 'self';"
    )
    if request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
    return response


GLOBAL_RATE_LIMITS = defaultdict(list)
GLOBAL_RATE_MAX = 120
GLOBAL_RATE_WINDOW = 60
RATE_LIMITS = defaultdict(list)
LAST_CLEANUP = time.time()
CLEANUP_INTERVAL = 300

API_URL = "https://ios.prod.ftl.netflix.com/iosui/user/15.48"

QUERY_PARAMS = {
    "appVersion": "15.48.1",
    "config": '{"gamesInTrailersEnabled":"false","isTrailersEvidenceEnabled":"false","cdsMyListSortEnabled":"true","kidsBillboardEnabled":"true","addHorizontalBoxArtToVideoSummariesEnabled":"false","skOverlayTestEnabled":"false","homeFeedTestTVMovieListsEnabled":"false","baselineOnIpadEnabled":"true","trailersVideoIdLoggingFixEnabled":"true","postPlayPreviewsEnabled":"false","bypassContextualAssetsEnabled":"false","roarEnabled":"false","useSeason1AltLabelEnabled":"false","disableCDSSearchPaginationSectionKinds":["searchVideoCarousel"],"cdsSearchHorizontalPaginationEnabled":"true","searchPreQueryGamesEnabled":"true","kidsMyListEnabled":"true","billboardEnabled":"true","useCDSGalleryEnabled":"true","contentWarningEnabled":"true","videosInPopularGamesEnabled":"true","avifFormatEnabled":"false","sharksEnabled":"true"}',
    "device_type": "NFAPPL-02-",
    "esn": "NFAPPL-02-IPHONE8%3D1-PXA-02026U9VV5O8AUKEAEO8PUJETCGDD4PQRI9DEB3MDLEMD0EACM4CS78LMD334MN3MQ3NMJ8SU9O9MVGS6BJCURM1PH1MUTGDPF4S4200",
    "idiom": "phone",
    "iosVersion": "15.8.5",
    "isTablet": "false",
    "languages": "en-US",
    "locale": "en-US",
    "maxDeviceWidth": "375",
    "model": "saget",
    "modelType": "IPHONE8-1",
    "odpAware": "true",
    "path": '["account","token","default"]',
    "pathFormat": "graph",
    "pixelDensity": "2.0",
    "progressive": "false",
    "responseFormat": "json",
}

BASE_HEADERS = {
    "User-Agent": "Argo/15.48.1 (iPhone; iOS 15.8.5; Scale/2.00)",
    "x-netflix.request.attempt": "1",
    "x-netflix.request.client.user.guid": "A4CS633D7VCBPE2GPK2HL4EKOE",
    "x-netflix.context.profile-guid": "A4CS633D7VCBPE2GPK2HL4EKOE",
    "x-netflix.request.routing": '{"path":"/nq/mobile/nqios/~15.48.0/user","control_tag":"iosui_argo"}',
    "x-netflix.context.app-version": "15.48.1",
    "x-netflix.argo.translated": "true",
    "x-netflix.context.form-factor": "phone",
    "x-netflix.context.sdk-version": "2012.4",
    "x-netflix.client.appversion": "15.48.1",
    "x-netflix.context.max-device-width": "375",
    "x-netflix.context.ab-tests": "",
    "x-netflix.tracing.cl.useractionid": "4DC655F2-9C3C-4343-8229-CA1B003C3053",
    "x-netflix.client.type": "argo",
    "x-netflix.client.ftl.esn": "NFAPPL-02-IPHONE8=1-PXA-02026U9VV5O8AUKEAEO8PUJETCGDD4PQRI9DEB3MDLEMD0EACM4CS78LMD334MN3MQ3NMJ8SU9O9MVGS6BJCURM1PH1MUTGDPF4S4200",
    "x-netflix.context.locales": "en-US",
    "x-netflix.context.top-level-uuid": "90AFE39F-ADF1-4D8A-B33E-528730990FE3",
    "x-netflix.client.iosversion": "15.8.5",
    "accept-language": "en-US;q=1",
    "x-netflix.argo.abtests": "",
    "x-netflix.context.os-version": "15.8.5",
    "x-netflix.request.client.context": '{"appState":"foreground"}',
    "x-netflix.context.ui-flavor": "argo",
    "x-netflix.argo.nfnsm": "9",
    "x-netflix.context.pixel-density": "2.0",
    "x-netflix.request.toplevel.uuid": "90AFE39F-ADF1-4D8A-B33E-528730990FE3",
    "x-netflix.request.client.timezoneid": "Asia/Dhaka",
}

COOKIE_KEYS = ("NetflixId", "SecureNetflixId", "nfvdid", "OptanonConsent")
REQUIRED_COOKIE = "NetflixId"


# -------------------------------------------------------------
# Security & Rate Limiting Helpers
# -------------------------------------------------------------
def cleanup_expired_data():
    global LAST_CLEANUP
    now = time.time()
    if now - LAST_CLEANUP < CLEANUP_INTERVAL:
        return
    LAST_CLEANUP = now

    stale_keys = [k for k, v in RATE_LIMITS.items() if not v or now - max(v) > 120]
    for k in stale_keys:
        del RATE_LIMITS[k]
    stale_global = [k for k, v in GLOBAL_RATE_LIMITS.items() if not v or now - max(v) > 120]
    for k in stale_global:
        del GLOBAL_RATE_LIMITS[k]


def get_client_ip():
    for header in ("CF-Connecting-IP", "X-Real-IP", "True-Client-IP"):
        val = request.headers.get(header)
        if val:
            ip = val.split(",")[0].strip()
            if re.match(r'^[\d\.]+$', ip) or re.match(r'^[\da-fA-F:]+$', ip):
                return ip
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        ip = forwarded.split(",")[0].strip()
        if re.match(r'^[\d\.]+$', ip) or re.match(r'^[\da-fA-F:]+$', ip):
            return ip
    return request.remote_addr or "127.0.0.1"


def check_global_rate_limit(ip):
    now = time.time()
    GLOBAL_RATE_LIMITS[ip] = [t for t in GLOBAL_RATE_LIMITS[ip] if now - t < GLOBAL_RATE_WINDOW]
    if len(GLOBAL_RATE_LIMITS[ip]) >= GLOBAL_RATE_MAX:
        return False
    GLOBAL_RATE_LIMITS[ip].append(now)
    return True


def check_rate_limit(ip, endpoint, max_requests=35, window=60):
    now = time.time()
    key = f"{ip}:{endpoint}"
    RATE_LIMITS[key] = [t for t in RATE_LIMITS[key] if now - t < window]
    if len(RATE_LIMITS[key]) >= max_requests:
        return False
    RATE_LIMITS[key].append(now)
    return True


@app.before_request
def global_security_checks():
    cleanup_expired_data()
    total_header_size = sum(len(k) + len(v) for k, v in request.headers)
    if total_header_size > 16384:
        abort(413)

    if request.path.startswith("/api/"):
        ip = get_client_ip()
        if not check_global_rate_limit(ip):
            return jsonify({"success": False, "error": "Rate limit exceeded. Please wait a moment."}), 429

    if request.method in ("POST", "PUT") and request.content_length and request.content_length > 0:
        content_type = request.content_type or ""
        if not any(ct in content_type for ct in ["application/json", "multipart/form-data", "application/x-www-form-urlencoded"]):
            if request.path.startswith("/api/"):
                return jsonify({"success": False, "error": "Invalid content type"}), 415


def sanitize_input(text, max_length=50000):
    if not isinstance(text, str):
        return ""
    text = text.replace("\x00", "")
    return text[:max_length]


# -------------------------------------------------------------
# Cookie Parser Utilities (Stateless)
# -------------------------------------------------------------
def parse_netscape_cookie_line(line):
    parts = line.strip().split("\t")
    if len(parts) >= 7:
        return {parts[5]: parts[6]}
    return {}


def _decode_cookie_value(value):
    if isinstance(value, str) and "%" in value:
        try:
            return urllib.parse.unquote(value)
        except Exception:
            return value
    return value


def extract_cookie_dict(text):
    if not text:
        return {}
    cookie_dict = {}

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        cookie_dict.update(parse_netscape_cookie_line(line))

    try:
        data = json.loads(text)
    except Exception:
        data = None

    if isinstance(data, list):
        for cookie in data:
            if not isinstance(cookie, dict):
                continue
            name = cookie.get("name")
            value = cookie.get("value")
            if name in COOKIE_KEYS and isinstance(value, str):
                cookie_dict[name] = _decode_cookie_value(value)
    elif isinstance(data, dict):
        if any(key in data for key in COOKIE_KEYS):
            for key in COOKIE_KEYS:
                value = data.get(key)
                if isinstance(value, str):
                    cookie_dict[key] = _decode_cookie_value(value)
        elif isinstance(data.get("cookies"), list):
            for cookie in data["cookies"]:
                if not isinstance(cookie, dict):
                    continue
                name = cookie.get("name")
                value = cookie.get("value")
                if name in COOKIE_KEYS and isinstance(value, str):
                    cookie_dict[name] = _decode_cookie_value(value)

    for key in COOKIE_KEYS:
        if key in cookie_dict:
            continue
        match = re.search(rf"(?<!\w){re.escape(key)}=([^;,\s]+)", text)
        if match:
            cookie_dict[key] = _decode_cookie_value(match.group(1))

    return cookie_dict


def detect_cookie_format(text):
    if not text or not text.strip():
        return "empty"
    stripped = text.strip()
    if (stripped.startswith("{") and stripped.endswith("}")) or (stripped.startswith("[") and stripped.endswith("]")):
        return "json"
    if "\t" in stripped:
        return "netscape"
    if "NetflixId=" in stripped:
        return "raw"
    return "unknown"


# -------------------------------------------------------------
# NFToken & QR Generation (Stateless)
# -------------------------------------------------------------
def generate_qr_base64(data_string):
    try:
        qr = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=8,
            border=3,
        )
        qr.add_data(data_string)
        qr.make(fit=True)
        img = qr.make_image(fill_color="#000000", back_color="#FFFFFF")
        buffer = io.BytesIO()
        img.save(buffer, format="PNG")
        buffer.seek(0)
        return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("utf-8")
    except Exception:
        return None


def fetch_nftoken_api(cookie_dict):
    netflix_id = cookie_dict.get(REQUIRED_COOKIE)
    if not netflix_id:
        return None, None, "Missing required cookie: NetflixId"

    headers = dict(BASE_HEADERS)
    cookie_parts = [f"NetflixId={netflix_id}"]
    if "SecureNetflixId" in cookie_dict:
        cookie_parts.append(f"SecureNetflixId={cookie_dict['SecureNetflixId']}")
    if "nfvdid" in cookie_dict:
        cookie_parts.append(f"nfvdid={cookie_dict['nfvdid']}")
    headers["Cookie"] = "; ".join(cookie_parts)

    try:
        response = requests.get(
            API_URL,
            params=QUERY_PARAMS,
            headers=headers,
            timeout=9,
            verify=False,
        )
    except requests.exceptions.Timeout:
        return None, None, "Connection timed out connecting to Netflix API"
    except requests.exceptions.RequestException as e:
        return None, None, f"Network request error: {str(e)}"

    if response.status_code != 200:
        return None, None, f"Netflix server returned status {response.status_code}: {response.text[:200]}"

    try:
        data = response.json()
    except Exception:
        return None, None, "Invalid JSON response from Netflix API"

    token_data = (
        (((data.get("value") or {}).get("account") or {}).get("token") or {}).get("default")
        or {}
    )
    token = token_data.get("token")
    expires = token_data.get("expires")

    if not token:
        inner_error = data.get("error") or data.get("message")
        if inner_error:
            return None, None, f"Netflix response error: {inner_error}"
        return None, None, "No token found in response. The cookie might be expired or invalid."

    if isinstance(expires, int) and len(str(expires)) == 13:
        expires //= 1000

    return token, expires, None


# -------------------------------------------------------------
# Routes
# -------------------------------------------------------------
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/generate", methods=["POST"])
def generate_custom_token():
    ip = get_client_ip()
    if not check_rate_limit(ip, "/api/generate", max_requests=35, window=60):
        return jsonify({"success": False, "error": "Rate limit exceeded. Please wait one minute."}), 429

    data = request.get_json(silent=True) or {}
    raw_cookie = sanitize_input(data.get("cookie", ""), max_length=50000).strip()

    if not raw_cookie:
        return jsonify({
            "success": False,
            "error": "Please paste your Netflix cookie first."
        }), 400

    cookie_dict = extract_cookie_dict(raw_cookie)
    if not cookie_dict or REQUIRED_COOKIE not in cookie_dict:
        return jsonify({
            "success": False,
            "error": "NetflixId was not found in the cookie. Please ensure you copied the full cookie."
        }), 400

    token, expires, err = fetch_nftoken_api(cookie_dict)
    if err or not token:
        return jsonify({
            "success": False,
            "error": err or "Failed to generate token",
            "details": err
        }), 400

    encoded_token = urllib.parse.quote(token, safe="")
    login_url = f"https://www.netflix.com/youraccount?nftoken={encoded_token}"
    browse_url = f"https://www.netflix.com/browse?nftoken={encoded_token}"
    tv_activation_url = f"https://www.netflix.com/tv8?nftoken={encoded_token}"
    unsupported_url = f"https://www.netflix.com/unsupported?nftoken={encoded_token}"

    formatted_expires = "Unknown"
    if isinstance(expires, (int, float)):
        try:
            formatted_expires = datetime.fromtimestamp(expires).strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            formatted_expires = str(expires)

    return jsonify({
        "success": True,
        "token": token,
        "login_url": login_url,
        "browse_url": browse_url,
        "tv_activation_url": tv_activation_url,
        "unsupported_url": unsupported_url,
        "direct_tv_url": "https://www.netflix.com/tv8",
        "expires_timestamp": expires,
        "expires_formatted": formatted_expires,
        "login_qr": generate_qr_base64(login_url),
        "tv_qr": generate_qr_base64(tv_activation_url),
        "unsupported_qr": generate_qr_base64(unsupported_url),
        "cookie_info": {
            "format": detect_cookie_format(raw_cookie),
            "keys": list(cookie_dict.keys()),
        },
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })


@app.route("/api/activate-tv", methods=["POST"])
def activate_tv():
    ip = get_client_ip()
    if not check_rate_limit(ip, "/api/activate-tv", max_requests=25, window=60):
        return jsonify({"success": False, "error": "Rate limit exceeded. Please wait one minute."}), 429

    data = request.get_json(silent=True) or {}
    tv_code = data.get("code", "").strip().replace("-", "").replace(" ", "").upper()
    token = data.get("token", "").strip()

    if not tv_code or not re.match(r'^[A-Za-z0-9]{8}$', tv_code):
        return jsonify({"success": False, "error": "Please enter a valid 8-character alphanumeric activation code."}), 400

    formatted_code = f"{tv_code[:4]}-{tv_code[4:]}"
    if token:
        encoded_token = urllib.parse.quote(token, safe="")
        auto_activate_url = f"https://www.netflix.com/tv8?nftoken={encoded_token}"
    else:
        auto_activate_url = "https://www.netflix.com/tv8"

    return jsonify({
        "success": True,
        "code": formatted_code,
        "auto_activate_url": auto_activate_url,
        "direct_tv_link": "https://www.netflix.com/tv8",
        "tv_qr": generate_qr_base64(auto_activate_url),
        "message": "Open the activation link to sign in automatically and enter your TV screen code directly.",
    })


@app.route("/api/qr", methods=["GET"])
def get_qr_image():
    ip = get_client_ip()
    if not check_rate_limit(ip, "/api/qr", max_requests=30, window=60):
        return jsonify({"success": False, "error": "Rate limit exceeded"}), 429

    data = sanitize_input(request.args.get("data", ""), max_length=2000).strip()
    if not data:
        return jsonify({"success": False, "error": "Missing data parameter"}), 400
    if not data.startswith("https://www.netflix.com/") and not data.startswith("https://netflix.com/"):
        return jsonify({"success": False, "error": "Invalid data for QR generation"}), 400
    try:
        return jsonify({"success": True, "qr": generate_qr_base64(data)})
    except Exception:
        return jsonify({"success": False, "error": "QR generation failed"}), 500


# -------------------------------------------------------------
# Error Handlers
# -------------------------------------------------------------
@app.errorhandler(404)
def not_found(e):
    if request.path.startswith("/api/"):
        return jsonify({"success": False, "error": "Resource not found"}), 404
    return render_template("index.html"), 404


@app.errorhandler(405)
def method_not_allowed(e):
    return jsonify({"success": False, "error": "Method not allowed"}), 405


@app.errorhandler(413)
def request_too_large(e):
    return jsonify({"success": False, "error": "Request entity too large"}), 413


@app.errorhandler(429)
def too_many_requests(e):
    return jsonify({"success": False, "error": "Too many requests"}), 429


@app.errorhandler(500)
def internal_error(e):
    return jsonify({"success": False, "error": "Internal server error"}), 500


def get_local_network_ip():
    try:
        import socket
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    lan_ip = get_local_network_ip()
    print("=" * 60)
    print("Neflix Token Generator is running:")
    print(f"   Local:   http://127.0.0.1:{port}")
    print(f"   Network: http://{lan_ip}:{port}")
    print("=" * 60)
    app.run(host="0.0.0.0", port=port, debug=False)
