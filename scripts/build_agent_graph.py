import ast
import json
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
OUT_FILE = BASE_DIR / "docs" / "app-graph.json"
OUT_FILE.parent.mkdir(exist_ok=True)

IGNORE_DIRS = {".git", "venv", ".venv", "__pycache__", "migrations", "node_modules"}

def build_django_graph(root: Path) -> dict:
    nodes = {}
    edges = []

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in IGNORE_DIRS]
        rel_dir = Path(dirpath).relative_to(root)

        for filename in filenames:
            if not filename.endswith(".py"):
                continue

            file_path = Path(dirpath) / filename
            rel_file = str(rel_dir / filename)
            app = rel_dir.parts[0] if rel_dir.parts else "root"

            try:
                tree = ast.parse(file_path.read_text(encoding="utf-8"))
            except SyntaxError:
                continue

            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef):
                    bases = [ast.unparse(b) for b in node.bases]
                    node_id = f"{app}.{node.name}"

                    # Models
                    if filename == "models.py" or any("Model" in b for b in bases):
                        fields = [
                            t.targets[0].id
                            for t in node.body
                            if isinstance(t, ast.Assign) and isinstance(t.targets[0], ast.Name)
                        ]
                        nodes[node_id] = {"type": "model", "file": rel_file, "fields": fields}

                        for stmt in node.body:
                            if isinstance(stmt, ast.Assign) and isinstance(stmt.value, ast.Call):
                                call_str = ast.unparse(stmt.value)
                                if any(r in call_str for r in ("ForeignKey", "OneToOneField", "ManyToManyField")):
                                    edges.append({"from": node_id, "rel": "fk", "target_expr": call_str})

                    # Serializers
                    elif filename == "serializers.py" or any("Serializer" in b for b in bases):
                        nodes[node_id] = {"type": "serializer", "file": rel_file}
                        for stmt in ast.walk(node):
                            if isinstance(stmt, ast.Assign) and isinstance(stmt.targets[0], ast.Name):
                                if stmt.targets[0].id == "model":
                                    edges.append({"from": node_id, "rel": "serializes", "to": f"{app}.{ast.unparse(stmt.value)}"})

                    # Views / ViewSets
                    elif filename == "views.py" or any("View" in b for b in bases):
                        nodes[node_id] = {"type": "view", "file": rel_file}
                        for stmt in ast.walk(node):
                            if isinstance(stmt, ast.Assign) and isinstance(stmt.targets[0], ast.Name):
                                if stmt.targets[0].id == "serializer_class":
                                    edges.append({"from": node_id, "rel": "uses_serializer", "to": f"{app}.{ast.unparse(stmt.value)}"})

                # URLs
                if filename == "urls.py" and isinstance(node, ast.Call):
                    if ast.unparse(node.func) in ("path", "re_path") and len(node.args) >= 2:
                        route = ast.unparse(node.args[0]).strip("'\"")
                        target = ast.unparse(node.args[1])
                        route_id = f"endpoint:{route}"
                        nodes[route_id] = {"type": "endpoint", "file": rel_file, "handler": target}
                        edges.append({"from": route_id, "rel": "routes_to", "target_expr": target})

    return {"backend": {"nodes": nodes, "edges": edges}}

if __name__ == "__main__":
    graph = build_django_graph(BASE_DIR)
    OUT_FILE.write_text(json.dumps(graph, indent=2), encoding="utf-8")