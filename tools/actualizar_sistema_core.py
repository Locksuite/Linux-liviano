#!/usr/bin/env python3
"""Motor puro para actualizaciones in-place de Linux-liviano (0 MB en reposo).

Soporta:
- Lectura/escritura atómica de la versión instalada (/etc/linux-liviano/version.json).
- Consulta de actualizaciones desde GitHub (bypasseando http_proxy local como root).
- Extracción segura de paquetes offline (.tar.gz / .tgz / .tar / .zip) contra path traversal.
- Validación de estructura, JSON y compilación Python del paquete antes de aplicar.
- Generación de paquetes offline (.tar.gz) limpios para actualizar por pendrive USB.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, field
import datetime
import json
import os
from pathlib import Path, PurePosixPath
import py_compile
import re
import shutil
import sys
import tarfile
import urllib.error
import urllib.request
import zipfile

DEFAULT_REPO = "Locksuite/Linux-liviano"
DEFAULT_BRANCH = "main"
VERSION_STATE_PATH = Path("/etc/linux-liviano/version.json")
UPDATE_LOG_PATH = Path("/var/log/linux-liviano-update.log")

VALID_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
VALID_BRANCH_RE = re.compile(r"^[A-Za-z0-9_./-]+$")
VALID_COMMIT_RE = re.compile(r"^[0-9a-fA-F]{7,40}$")

CRITICAL_FILES = (
    "VERSION",
    "install.sh",
    "panel-whitelist/whitelist_presets.py",
    "panel-whitelist/whitelist_core.py",
    "panel-whitelist/whitelist_manager.py",
    "config/squid.conf",
    "config/nftables.conf",
    "config/firefox-policies.json",
    "config/timeshift-manual.json",
    "tools/actualizar_sistema_core.py",
    "tools/linux_liviano_update.sh",
)

COMPILE_CHECK_FILES = (
    "panel-whitelist/whitelist_presets.py",
    "panel-whitelist/whitelist_core.py",
    "tools/actualizar_sistema_core.py",
)

JSON_CHECK_FILES = (
    "config/firefox-policies.json",
    "config/timeshift-manual.json",
)

BUNDLE_EXCLUDED_DIRS = {".git", "__pycache__", ".pytest_cache", ".mypy_cache"}
BUNDLE_EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".img", ".iso", ".vdi"}


@dataclass(frozen=True)
class InstalledVersion:
    version: str = "0.0.0"
    commit: str = ""
    updated_at: str = ""
    source: str = ""
    repo: str = DEFAULT_REPO
    branch: str = DEFAULT_BRANCH


@dataclass(frozen=True)
class RemoteReleaseInfo:
    version: str
    commit: str
    tarball_url: str
    commits: list[str] = field(default_factory=list)
    repo: str = DEFAULT_REPO
    branch: str = DEFAULT_BRANCH


@dataclass(frozen=True)
class UpdateCheckResult:
    ok: bool
    has_update: bool
    reason: str
    installed: InstalledVersion
    remote: RemoteReleaseInfo | None = None
    error: str = ""


def validate_repo_and_branch(repo: str, branch: str) -> tuple[bool, str]:
    r = (repo or "").strip()
    b = (branch or "").strip()
    if not VALID_REPO_RE.match(r) or ".." in r:
        return False, f"Repositorio inválido: {r!r}"
    if not VALID_BRANCH_RE.match(b) or ".." in b or b.startswith("/") or b.endswith("/"):
        return False, f"Rama inválida: {b!r}"
    return True, ""


def parse_semver(version_str: str) -> tuple[int, ...]:
    raw = (version_str or "").strip().lstrip("vV")
    if not raw:
        return (0, 0, 0)
    parts: list[int] = []
    for token in raw.split("."):
        digits = re.match(r"^(\d+)", token.strip())
        parts.append(int(digits.group(1)) if digits else 0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts)


def read_repo_version(repo_dir: Path) -> str:
    vf = Path(repo_dir) / "VERSION"
    if not vf.is_file():
        return "0.0.0"
    try:
        text = vf.read_text(encoding="utf-8", errors="replace").strip().splitlines()[0].strip()
        return text or "0.0.0"
    except (OSError, IndexError):
        return "0.0.0"


def read_installed_version(state_path: Path = VERSION_STATE_PATH) -> InstalledVersion:
    path = Path(state_path)
    if not path.is_file():
        return InstalledVersion()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return InstalledVersion()
        return InstalledVersion(
            version=str(data.get("version") or "0.0.0").strip(),
            commit=str(data.get("commit") or "").strip(),
            updated_at=str(data.get("updated_at") or "").strip(),
            source=str(data.get("source") or "").strip(),
            repo=str(data.get("repo") or DEFAULT_REPO).strip(),
            branch=str(data.get("branch") or DEFAULT_BRANCH).strip(),
        )
    except (OSError, json.JSONDecodeError):
        return InstalledVersion()


def write_installed_version(info: InstalledVersion, state_path: Path = VERSION_STATE_PATH) -> None:
    path = Path(state_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    payload = asdict(info)
    if not payload["updated_at"]:
        payload["updated_at"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    tmp_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.chmod(tmp_path, 0o644)
    os.replace(tmp_path, path)


def _short_commit(sha: str) -> str:
    return (sha or "").strip().lower()[:12]


def compare_versions(installed: InstalledVersion, remote: RemoteReleaseInfo) -> tuple[bool, str]:
    inst_ver = parse_semver(installed.version)
    rem_ver = parse_semver(remote.version)
    if rem_ver > inst_ver:
        return True, f"Nueva versión disponible: {remote.version} (actual: {installed.version})"

    inst_sha = _short_commit(installed.commit)
    rem_sha = _short_commit(remote.commit)
    if rem_ver == inst_ver and rem_sha and inst_sha:
        if rem_sha.startswith(inst_sha) or inst_sha.startswith(rem_sha):
            return False, f"El sistema ya está actualizado ({installed.version} • {inst_sha[:7]})"
        return True, f"Nuevas mejoras disponibles en {remote.version} (commit {rem_sha[:7]}, actual {inst_sha[:7]})"

    if rem_ver == inst_ver and rem_sha and not inst_sha:
        return True, f"Actualización disponible para sincronizar con {remote.version} ({rem_sha[:7]})"

    return False, f"El sistema está al día ({installed.version})"


def _http_get_text(url: str, timeout: float = 15.0) -> str:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Linux-liviano-updater/1.0",
            "Accept": "application/vnd.github+json, text/plain;q=0.9",
        },
    )
    with opener.open(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def check_github_update(
    repo: str = DEFAULT_REPO,
    branch: str = DEFAULT_BRANCH,
    state_path: Path = VERSION_STATE_PATH,
    timeout: float = 15.0,
) -> UpdateCheckResult:
    installed = read_installed_version(state_path)
    ok_rb, err_rb = validate_repo_and_branch(repo, branch)
    if not ok_rb:
        return UpdateCheckResult(ok=False, has_update=False, reason="", installed=installed, error=err_rb)

    commits_url = f"https://api.github.com/repos/{repo}/commits?sha={branch}&per_page=5"
    version_url = f"https://raw.githubusercontent.com/{repo}/{branch}/VERSION"
    try:
        commits_raw = _http_get_text(commits_url, timeout=timeout)
        commits_data = json.loads(commits_raw)
        if not isinstance(commits_data, list) or not commits_data:
            return UpdateCheckResult(
                ok=False,
                has_update=False,
                reason="",
                installed=installed,
                error="GitHub devolvió una lista vacía de commits.",
            )
        top = commits_data[0]
        top_sha = str(top.get("sha") or "").strip()
        if not VALID_COMMIT_RE.match(top_sha):
            return UpdateCheckResult(
                ok=False,
                has_update=False,
                reason="",
                installed=installed,
                error="No se pudo validar el hash del último commit en GitHub.",
            )

        commit_msgs: list[str] = []
        for item in commits_data[:5]:
            if not isinstance(item, dict):
                continue
            sha7 = str(item.get("sha") or "")[:7]
            msg_full = str((item.get("commit") or {}).get("message") or "").strip()
            first_line = msg_full.splitlines()[0].strip() if msg_full else "(sin mensaje)"
            commit_msgs.append(f"{sha7} — {first_line}")

        remote_ver = installed.version
        try:
            ver_txt = _http_get_text(version_url, timeout=timeout).strip().splitlines()[0].strip()
            if ver_txt:
                remote_ver = ver_txt
        except (urllib.error.URLError, urllib.error.HTTPError, OSError, IndexError):
            pass

        remote = RemoteReleaseInfo(
            version=remote_ver,
            commit=top_sha,
            tarball_url=f"https://github.com/{repo}/archive/{top_sha}.tar.gz",
            commits=commit_msgs,
            repo=repo,
            branch=branch,
        )
        has_upd, reason = compare_versions(installed, remote)
        return UpdateCheckResult(ok=True, has_update=has_upd, reason=reason, installed=installed, remote=remote)
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        return UpdateCheckResult(
            ok=False,
            has_update=False,
            reason="",
            installed=installed,
            error=f"No se pudo conectar con GitHub ({exc}). Verificá tu conexión o usá un paquete USB offline.",
        )


def _is_safe_rel_path(member_name: str) -> tuple[bool, PurePosixPath | None]:
    normalized = member_name.replace("\\", "/")
    if not normalized or normalized.startswith("/"):
        return False, None
    p = PurePosixPath(normalized)
    if p.is_absolute():
        return False, None
    if any(part == ".." for part in p.parts):
        return False, None
    return True, p


def _unwrap_extracted_root(dest_dir: Path) -> Path:
    entries = [p for p in dest_dir.iterdir() if p.name != "__MACOSX"]
    if len(entries) == 1 and entries[0].is_dir():
        return entries[0]
    return dest_dir


def safe_extract_archive(archive_path: Path, dest_dir: Path) -> Path:
    """Extrae .tar.gz/.tgz/.tar/.zip validando que no existan escapes ni enlaces maliciosos."""
    archive = Path(archive_path)
    dest = Path(dest_dir).resolve()
    if not archive.is_file():
        raise ValueError(f"No existe el archivo de actualización: {archive}")

    dest.mkdir(parents=True, exist_ok=True)
    name_low = archive.name.lower()

    if name_low.endswith((".tar.gz", ".tgz", ".tar")):
        with tarfile.open(archive, mode="r:*") as tf:
            members = tf.getmembers()
            for m in members:
                ok_name, rel = _is_safe_rel_path(m.name)
                if not ok_name or rel is None:
                    raise ValueError(f"Ruta insegura en archivo tar: {m.name!r}")
                if m.isdev() or m.isfifo():
                    raise ValueError(f"Entrada no permitida (dispositivo/FIFO) en tar: {m.name!r}")
                target = (dest / Path(*rel.parts)).resolve()
                if target != dest and dest not in target.parents:
                    raise ValueError(f"Intento de extracción fuera de destino: {m.name!r}")
                if m.issym() or m.islnk():
                    link_target = m.linkname.replace("\\", "/")
                    if link_target.startswith("/"):
                        raise ValueError(f"Enlace simbólico absoluto bloqueado: {m.name!r} -> {m.linkname!r}")
                    base_dir = dest if m.islnk() else target.parent
                    resolved_link = (base_dir / link_target).resolve()
                    if resolved_link != dest and dest not in resolved_link.parents:
                        raise ValueError(f"Enlace fuera de destino bloqueado: {m.name!r} -> {m.linkname!r}")
            for m in members:
                ok_name, rel = _is_safe_rel_path(m.name)
                assert ok_name and rel is not None
                target = dest / Path(*rel.parts)
                if m.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                elif m.isfile():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    src_f = tf.extractfile(m)
                    if src_f is not None:
                        with src_f, open(target, "wb") as out_f:
                            shutil.copyfileobj(src_f, out_f)
                        os.chmod(target, m.mode & 0o755)
                elif m.issym():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    if target.exists() or target.is_symlink():
                        target.unlink()
                    os.symlink(m.linkname, target)
                elif m.islnk():
                    _, link_rel = _is_safe_rel_path(m.linkname)
                    if link_rel is None:
                        raise ValueError(f"Hardlink inseguro en tar: {m.linkname!r}")
                    link_src = dest / Path(*link_rel.parts)
                    if link_src.exists():
                        target.parent.mkdir(parents=True, exist_ok=True)
                        if target.exists():
                            target.unlink()
                        os.link(link_src, target)
        return _unwrap_extracted_root(dest)

    if name_low.endswith(".zip"):
        with zipfile.ZipFile(archive, mode="r") as zf:
            for info in zf.infolist():
                ok_name, rel = _is_safe_rel_path(info.filename)
                if not ok_name or rel is None:
                    raise ValueError(f"Ruta insegura en archivo zip: {info.filename!r}")
                target = (dest / Path(*rel.parts)).resolve()
                if target != dest and dest not in target.parents:
                    raise ValueError(f"Intento de extracción fuera de destino en zip: {info.filename!r}")
                # Bloquear symlinks Unix empaquetados dentro del zip
                unix_mode = (info.external_attr >> 16) & 0o170000
                if unix_mode == 0o120000:
                    raise ValueError(f"Enlace simbólico no permitido en zip: {info.filename!r}")
            for info in zf.infolist():
                ok_name, rel = _is_safe_rel_path(info.filename)
                assert ok_name and rel is not None
                target = dest / Path(*rel.parts)
                if info.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(info, "r") as src_f, open(target, "wb") as out_f:
                        shutil.copyfileobj(src_f, out_f)
                    unix_perm = (info.external_attr >> 16) & 0o755
                    if unix_perm:
                        os.chmod(target, unix_perm)
        return _unwrap_extracted_root(dest)

    raise ValueError("Formato no soportado. Usá un archivo .tar.gz, .tgz, .tar o .zip.")


def validate_update_tree(repo_root: Path) -> tuple[bool, str]:
    root = Path(repo_root)
    if not root.is_dir():
        return False, f"No existe el directorio de actualización: {root}"

    for rel in CRITICAL_FILES:
        if not (root / rel).is_file():
            return False, f"Falta archivo crítico en el paquete de actualización: {rel}"

    for rel in JSON_CHECK_FILES:
        jf = root / rel
        try:
            data = json.loads(jf.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                return False, f"JSON inválido (no es objeto): {rel}"
        except (OSError, json.JSONDecodeError) as exc:
            return False, f"JSON inválido en {rel}: {exc}"

    for rel in COMPILE_CHECK_FILES:
        pf = root / rel
        try:
            py_compile.compile(str(pf), doraise=True)
        except py_compile.PyCompileError as exc:
            return False, f"Error de sintaxis Python en {rel}: {exc}"

    ver = read_repo_version(root)
    if not re.match(r"^\d+\.\d+\.\d+", ver):
        return False, f"Versión inválida en VERSION: {ver!r}"

    return True, ""


def create_offline_bundle(repo_root: Path, output_path: Path) -> Path:
    src = Path(repo_root).resolve()
    out = Path(output_path).resolve()
    if not src.is_dir():
        raise ValueError(f"No existe el repositorio origen: {src}")
    out.parent.mkdir(parents=True, exist_ok=True)
    prefix = f"Linux-liviano-{read_repo_version(src)}"

    with tarfile.open(out, mode="w:gz") as tf:
        for path in sorted(src.rglob("*")):
            rel = path.relative_to(src)
            if any(part in BUNDLE_EXCLUDED_DIRS for part in rel.parts):
                continue
            if path.is_file():
                if path.suffix.lower() in BUNDLE_EXCLUDED_SUFFIXES:
                    continue
                if path.resolve() == out:
                    continue
                tf.add(path, arcname=f"{prefix}/{rel.as_posix()}", recursive=False)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Motor de actualizaciones in-place de Linux-liviano")
    parser.add_argument("--check-json", action="store_true", help="Consultar GitHub e imprimir JSON")
    parser.add_argument("--repo", default=DEFAULT_REPO)
    parser.add_argument("--branch", default=DEFAULT_BRANCH)
    parser.add_argument("--state", default=str(VERSION_STATE_PATH))
    parser.add_argument("--extract-and-validate", nargs=2, metavar=("ARCHIVE", "DEST"))
    parser.add_argument("--validate-tree", metavar="DIR")
    parser.add_argument("--write-version", metavar="VERSION")
    parser.add_argument("--commit", default="")
    parser.add_argument("--source", default="")
    parser.add_argument("--create-bundle", nargs=2, metavar=("SRC_DIR", "OUT_TAR_GZ"))
    args = parser.parse_args(argv)

    if args.check_json:
        res = check_github_update(repo=args.repo, branch=args.branch, state_path=Path(args.state))
        print(json.dumps(asdict(res), ensure_ascii=False))
        return 0 if res.ok else 1

    if args.extract_and_validate:
        archive_s, dest_s = args.extract_and_validate
        try:
            extracted_root = safe_extract_archive(Path(archive_s), Path(dest_s))
            ok, err = validate_update_tree(extracted_root)
            if not ok:
                print(err, file=sys.stderr)
                return 1
            print(str(extracted_root))
            return 0
        except (ValueError, OSError, tarfile.TarError, zipfile.BadZipFile) as exc:
            print(str(exc), file=sys.stderr)
            return 1

    if args.validate_tree:
        ok, err = validate_update_tree(Path(args.validate_tree))
        if not ok:
            print(err, file=sys.stderr)
            return 1
        print(read_repo_version(Path(args.validate_tree)))
        return 0

    if args.write_version is not None:
        info = InstalledVersion(
            version=args.write_version.strip(),
            commit=args.commit.strip(),
            source=args.source.strip(),
            repo=args.repo,
            branch=args.branch,
        )
        write_installed_version(info, state_path=Path(args.state))
        return 0

    if args.create_bundle:
        src_s, out_s = args.create_bundle
        try:
            out_path = create_offline_bundle(Path(src_s), Path(out_s))
            print(str(out_path))
            return 0
        except (ValueError, OSError, tarfile.TarError) as exc:
            print(str(exc), file=sys.stderr)
            return 1

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
