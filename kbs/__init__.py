from dotenv import load_dotenv
from flask import Flask, jsonify, redirect, render_template, request, url_for
from flask_wtf.csrf import CSRFError
from werkzeug.exceptions import HTTPException

from .extensions import csrf, db, login_manager

CDN = "https://cdn.jsdelivr.net"
CSP = "; ".join([
    "default-src 'self'",
    f"script-src 'self' {CDN}",
    f"style-src 'self' 'unsafe-inline' {CDN}",
    "img-src 'self' data: https:",
    f"connect-src 'self' {CDN}",
    "object-src 'none'",
    "frame-src 'none'",
    "frame-ancestors 'none'",
    "base-uri 'none'",
    "form-action 'self'",
])


def create_app(overrides=None):
    load_dotenv()
    from .config import load_config

    app = Flask(__name__)
    app.config.update(load_config())
    app.config.update(overrides or {})

    db.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)

    from . import accounts, admin, documents, knowledge_bases
    from .cli import register_cli

    for module in (accounts, admin, knowledge_bases, documents):
        app.register_blueprint(module.bp)
    register_cli(app)

    @login_manager.unauthorized_handler
    def unauthorized():
        if request.is_json:
            return jsonify(error="Your session has ended. Sign in again."), 401
        target = request.full_path.rstrip("?") if request.method == "GET" else None
        return redirect(url_for("accounts.login", next=target))

    @app.errorhandler(HTTPException)
    def http_error(error):
        message = error.description
        if isinstance(error, CSRFError):
            message = "This page has expired. Reload it and try again."
        elif error.code == 404:
            message = "This page does not exist, or you do not have access to it."
        elif error.code == 403:
            message = "You do not have permission to do that."
        elif error.code == 413:
            message = "This document is too large to save (the limit is 16 MB)."
        if request.is_json:
            return jsonify(error=message), error.code
        return render_template("error.html", code=error.code, message=message), error.code

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("Content-Security-Policy", CSP)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        return response

    return app
