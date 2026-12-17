from flask import Response, abort, request
from jinja2 import BaseLoader, TemplateNotFound
from pyodide.ffi import run_sync
from workers import wsgi

from app import create_app
from cloudflare_session import CloudflareSessionInterface


class CloudflareTemplateLoader(BaseLoader):
    def get_source(self, environment, template):
        if template.startswith("/") or ".." in template.split("/"):
            raise TemplateNotFound(template)
        assets = request.environ["workers.env"].ASSETS
        path = f"templates/{template}"
        response = run_sync(assets.fetch(f"https://assets.local/{path}"))
        if response.status != 200:
            raise TemplateNotFound(template)
        return run_sync(response.text()), path, lambda: True


app = create_app({"CLOUDFLARE_WORKER": True})
app.jinja_loader = CloudflareTemplateLoader()
app.session_interface = CloudflareSessionInterface()
app.config["SESSION_COOKIE_SECURE"] = True


@app.get("/static/<path:filename>", endpoint="static")
def cloudflare_static_asset(filename):
    if filename.startswith("/") or ".." in filename.split("/"):
        abort(404)
    assets = request.environ["workers.env"].ASSETS
    response = run_sync(assets.fetch(f"https://assets.local/static/{filename}"))
    if response.status != 200:
        abort(response.status)
    return Response(
        run_sync(response.bytes()),
        status=response.status,
        headers=response.headers,
    )


@app.get("/templates/<path:template>")
def hide_template_source(template):
    abort(404)


Default = wsgi.entrypoint(app)
