"""Build a private workflow-only import tree without modifying console sources."""
from pathlib import Path
import sys

api = Path(sys.argv[1])
overlay = api / "fc_workflow"
controllers = overlay / "controllers"
extensions = overlay / "extensions"
extensions.mkdir(parents=True)

# Common code imports errors and decorators from these packages. Preserve
# those modules, bypassing the implicit registration of every console route.
for name in ("console", "web", "service_api"):
    folder = controllers / name
    folder.mkdir(parents=True)
    init = f'__path__.append("/code/controllers/{name}")\n'
    if name == "service_api":
        source = (api / "controllers/service_api/__init__.py").read_text()
        common, marker, _ = source.partition("def _register_controllers(")
        if not marker or "service_api_ns = Namespace(" not in common:
            raise ValueError("Review upstream Service API registration")
        init += common + "from .app import workflow\napi.add_namespace(service_api_ns)\n"
    (folder / "__init__.py").write_text(init)

(extensions / "ext_blueprints.py").write_text("""def init_app(app):
    from controllers.service_api import bp

    app.register_blueprint(bp)
""")
for name in ("ext_commands", "ext_fastopenapi", "ext_migrate"):
    (extensions / f"{name}.py").write_text("def init_app(app):\n    pass\n")
