#!/usr/bin/env python3
"""Static & structural repository validator for waqf-odoo-docker (Odoo 17-20)."""

import ast
import csv
import glob
import os
import py_compile
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODULES = [
    "waqf_core",
    "l10n_id_waqf_psak112",
    "waqf_distribution",
    "waqf_asset_management",
    "waqf_cash",
    "waqf_property",
]
INTERNAL_SET = set(MODULES)
PNG_SIG = b"\x89PNG\r\n\x1a\n"
EXPECTED_CSV_HEADER = [
    "id",
    "name",
    "model_id:id",
    "group_id:id",
    "perm_read",
    "perm_write",
    "perm_create",
    "perm_unlink",
]


def collect_defined_models_and_xmlids():
    """Collect all _name models and XML IDs defined inside internal modules."""
    defined_models = set()
    xmlids_by_module = {m: set() for m in MODULES}

    for mod in MODULES:
        mod_dir = ROOT / mod
        for py_path in sorted(mod_dir.rglob("*.py")):
            tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Assign):
                    for target in node.targets:
                        if isinstance(target, ast.Name) and target.id == "_name":
                            if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                                model_name = node.value.value
                                defined_models.add(model_name)
                                xmlids_by_module[mod].add(f"model_{model_name.replace('.', '_')}")

        for xml_path in sorted(mod_dir.rglob("*.xml")):
            root = ET.parse(xml_path).getroot()
            for elem in root.iter():
                xml_id = elem.attrib.get("id")
                if xml_id and elem.tag in ("record", "menuitem", "template", "report"):
                    short_id = xml_id.split(".", 1)[-1] if "." in xml_id else xml_id
                    target_mod = xml_id.split(".", 1)[0] if "." in xml_id else mod
                    if target_mod in xmlids_by_module:
                        xmlids_by_module[target_mod].add(short_id)
                        # Inherited/report model references
                if elem.tag == "record" and elem.attrib.get("model") == "ir.actions.report":
                    pass

    return defined_models, xmlids_by_module


def check_modules_present(errors):
    for mod in MODULES:
        if not (ROOT / mod / "__manifest__.py").is_file():
            errors.append(f"Missing module directory or __manifest__.py: {mod}")


def check_python_files(errors):
    py_count = 0
    with tempfile.TemporaryDirectory() as tmpdir:
        for mod in MODULES:
            mod_dir = ROOT / mod
            test_files = list((mod_dir / "tests").glob("test_*.py")) if (mod_dir / "tests").is_dir() else []
            if not test_files:
                errors.append(f"Module {mod} has no tests/test_*.py suite")
            for py_path in sorted(mod_dir.rglob("*.py")):
                py_count += 1
                rel = py_path.relative_to(ROOT)
                src = py_path.read_text(encoding="utf-8")
                try:
                    tree = ast.parse(src, filename=str(rel))
                    cfile = os.path.join(tmpdir, f"{py_count}.pyc")
                    py_compile.compile(str(py_path), cfile=cfile, doraise=True)
                except Exception as exc:
                    errors.append(f"Python compile error in {rel}: {exc}")
                    continue
                for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
                    fn_src = ast.get_source_segment(src, fn) or ""
                    if 'env["account.account"]' in fn_src or "env['account.account']" in fn_src:
                        if '("company_id",' in fn_src and "company_ids" not in fn_src:
                            errors.append(
                                f"Unguarded company_id domain on account.account in {rel}:{fn.name} "
                                "(must check company_ids first)"
                            )
    return py_count


def check_manifests_and_dag(errors):
    graph = {}
    manifests = {}
    for mod in MODULES:
        mpath = ROOT / mod / "__manifest__.py"
        rel = mpath.relative_to(ROOT)
        try:
            manifest = ast.literal_eval(mpath.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"Failed parsing {rel}: {exc}")
            continue
        manifests[mod] = manifest
        if not manifest.get("name"):
            errors.append(f"Missing 'name' in {rel}")
        if not manifest.get("version"):
            errors.append(f"Missing 'version' in {rel}")
        if manifest.get("license") != "LGPL-3":
            errors.append(f"License must be 'LGPL-3' in {rel}")
        if manifest.get("installable") is not True:
            errors.append(f"'installable' must be True in {rel}")

        deps = manifest.get("depends", [])
        graph[mod] = [d for d in deps if d in INTERNAL_SET]

        for key in ("data", "images"):
            for item in manifest.get(key, []):
                fp = ROOT / mod / item
                if not fp.is_file():
                    errors.append(f"{rel} references missing {key} file: {item}")
                elif item.endswith(".png"):
                    sig = fp.read_bytes()[:8]
                    if sig != PNG_SIG:
                        errors.append(f"{mod}/{item} does not have a valid PNG signature")

    # Cycle detection via DFS
    state = {}  # 0=visiting, 1=visited

    def dfs(node, trail):
        if state.get(node) == 1:
            return
        if state.get(node) == 0:
            errors.append(f"Circular module dependency detected: {' -> '.join(trail + [node])}")
            return
        state[node] = 0
        for dep in graph.get(node, []):
            dfs(dep, trail + [node])
        state[node] = 1

    for mod in MODULES:
        dfs(mod, [])
    return manifests


def check_xml_and_refs(errors, xmlids_by_module):
    xml_count = 0
    for mod in MODULES:
        mod_dir = ROOT / mod
        for xml_path in sorted(mod_dir.rglob("*.xml")):
            xml_count += 1
            rel = xml_path.relative_to(ROOT)
            raw = xml_path.read_text(encoding="utf-8")
            try:
                tree = ET.fromstring(raw)
            except ET.ParseError as exc:
                errors.append(f"XML syntax error in {rel}: {exc}")
                continue

            # Odoo 19/20 RelaxNG & schema checks
            if re.search(r"<tree[\s>]", raw):
                errors.append(f"Odoo 19+ incompatible <tree> tag in {rel}")
            if "<group expand=" in raw:
                errors.append(f"Odoo 19+ incompatible <group expand=...> in {rel}")
            if re.search(r"\b(?:attrs|states)\s*=", raw):
                errors.append(f"Deprecated attrs=/states= attribute in {rel}")

            for rec in tree.iter("record"):
                rec_model = rec.attrib.get("model")
                if rec_model == "res.groups":
                    for fld in rec.findall("field"):
                        fname = fld.attrib.get("name")
                        if fname in ("category_id", "users"):
                            errors.append(f"Odoo 19+ incompatible field '{fname}' on res.groups in {rel}")
                if rec_model == "account.report.expression":
                    engine = None
                    formula = None
                    for fld in rec.findall("field"):
                        if fld.attrib.get("name") == "engine":
                            engine = (fld.text or "").strip()
                        elif fld.attrib.get("name") == "formula":
                            formula = (fld.text or "").strip()
                    if engine == "account_codes" and formula and formula.endswith("%"):
                        errors.append(f"Odoo 19+ invalid trailing '%' in account_codes formula '{formula}' in {rel}")

                # Check ref="..." attributes pointing to internal modules
                for fld in rec.findall(".//field"):
                    ref_val = fld.attrib.get("ref")
                    if ref_val:
                        check_internal_xmlid(ref_val, mod, rel, xmlids_by_module, errors)

            for elem in tree.iter():
                for attr in ("parent", "action"):
                    val = elem.attrib.get(attr)
                    if val:
                        check_internal_xmlid(val, mod, rel, xmlids_by_module, errors)
    return xml_count


def check_internal_xmlid(ref_val, current_mod, rel, xmlids_by_module, errors):
    if "." in ref_val:
        target_mod, target_id = ref_val.split(".", 1)
        if target_mod in INTERNAL_SET and target_id not in xmlids_by_module[target_mod]:
            errors.append(f"Unresolved internal XML ID '{ref_val}' referenced in {rel}")
    else:
        # Unqualified ref in model_... or local record check
        if ref_val not in xmlids_by_module[current_mod] and not ref_val.startswith("model_"):
            # Some action/parent refs could be defined locally; check if defined in current module
            if ref_val not in xmlids_by_module[current_mod]:
                errors.append(f"Unresolved local XML ID '{ref_val}' referenced in {rel}")


def check_access_csvs(errors, xmlids_by_module):
    for mod in MODULES:
        csv_path = ROOT / mod / "security" / "ir.model.access.csv"
        rel = csv_path.relative_to(ROOT)
        if not csv_path.is_file():
            errors.append(f"Missing {rel}")
            continue
        with csv_path.open(encoding="utf-8", newline="") as fh:
            rows = list(csv.reader(fh))
        if not rows or rows[0] != EXPECTED_CSV_HEADER:
            errors.append(f"Invalid CSV header in {rel}: {rows[0] if rows else 'empty'}")
            continue
        for idx, row in enumerate(rows[1:], start=2):
            if len(row) != 8:
                errors.append(f"Invalid column count in {rel}:{idx}")
                continue
            model_ref = row[2]
            group_ref = row[3]
            # Validate internal model_id:id
            if ":" in model_ref:
                m_mod, m_id = model_ref.split(":", 1)
            else:
                m_mod, m_id = mod, model_ref
            if m_mod in INTERNAL_SET and m_id not in xmlids_by_module[m_mod]:
                errors.append(f"Unknown model_id '{model_ref}' in {rel}:{idx}")
            # Validate internal group_id:id
            if group_ref:
                if "." in group_ref:
                    g_mod, g_id = group_ref.split(".", 1)
                else:
                    g_mod, g_id = mod, group_ref
                if g_mod in INTERNAL_SET and g_id not in xmlids_by_module[g_mod]:
                    errors.append(f"Unknown group_id '{group_ref}' in {rel}:{idx}")


def check_docker_and_configs(errors):
    dc_path = ROOT / "docker-compose.yml"
    dc_text = dc_path.read_text(encoding="utf-8")
    for mod in MODULES:
        expected_mount = f"./{mod}:/mnt/waqf-addons/{mod}:ro"
        if expected_mount not in dc_text:
            errors.append(f"docker-compose.yml missing mount: {expected_mount}")

    for conf_rel in ("config/odoo.conf", "config/odoo.conf.template"):
        conf_text = (ROOT / conf_rel).read_text(encoding="utf-8")
        if "/mnt/waqf-addons" not in conf_text or "/mnt/extra-addons" not in conf_text:
            errors.append(f"{conf_rel} addons_path must include both /mnt/extra-addons and /mnt/waqf-addons")

    extra_dir = ROOT / "extra-addons"
    for entry in extra_dir.iterdir():
        if entry.is_symlink() and not entry.exists():
            errors.append(f"Broken symlink in extra-addons/: {entry.name}")
        elif entry.is_symlink():
            errors.append(f"Unexpected relative symlink in extra-addons/: {entry.name}")


def check_shell_scripts(errors):
    sh_files = [ROOT / "init-setup.sh"] + sorted((ROOT / "scripts").glob("*.sh"))
    for sh in sh_files:
        res = subprocess.run(["bash", "-n", str(sh)], capture_output=True, text=True)
        if res.returncode != 0:
            errors.append(f"Shell syntax error in {sh.relative_to(ROOT)}: {res.stderr.strip()}")
    return len(sh_files)


def main():
    errors = []
    check_modules_present(errors)
    _, xmlids_by_module = collect_defined_models_and_xmlids()
    py_count = check_python_files(errors)
    check_manifests_and_dag(errors)
    xml_count = check_xml_and_refs(errors, xmlids_by_module)
    check_access_csvs(errors, xmlids_by_module)
    check_docker_and_configs(errors)
    sh_count = check_shell_scripts(errors)

    if errors:
        print("VALIDATION FAILED:")
        for err in errors:
            print(f"  - {err}")
        sys.exit(1)

    print(
        f"VALIDATION PASSED: {len(MODULES)} modules, {py_count} Python files, "
        f"{xml_count} XML files, {sh_count} shell scripts, manifests, CSVs, and Docker configs OK."
    )


if __name__ == "__main__":
    main()
