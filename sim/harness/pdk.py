"""Generic PDK discovery.

GENERIC CORE. No PDK path is ever hardcoded into a netlist or a testbench;
everything resolves through this module so the harness runs unchanged on a
developer box, a CI runner, or a fresh agent container. Unlike a
single-PDK harness, this module does not know the PDK's name, model file
names, or variant scheme in advance — those live in ``sim/pdk.json``, a
config file the block author writes once when bootstrapping (see
"EXTENSION POINT" below).

Resolution order (first hit wins):

1. ``<PDK_NAME_UPPER>_PDK_PATH`` -- absolute path to the *variant* directory
   itself, e.g. ``GF180_PDK_PATH=~/.volare/gf180mcuD`` when
   ``sim/pdk.json``'s ``"name"`` is ``"gf180"``.
2. ``PDK_ROOT`` (+ ``PDK``, default from config) -- the conventional
   open_pdks / volare / ciel / OpenLane environment.
3. ``sim/pdk.local.json`` -- machine-local override, git-ignored.
4. ``sim/pdk.json`` -- committed defaults: name, variant, search roots, and
   the relative paths to the files that make a variant directory "valid".
5. Built-in search roots -- volare store, ciel store, common install
   prefixes.

EXTENSION POINT -- ``sim/pdk.json`` (block-authored, not part of this core):

    {
      "name": "gf180",                          // required; drives the
                                                  // <NAME>_PDK_PATH env var
      "default_variant": "gf180mcuD",            // required
      "model_lib": "libs.tech/ngspice/sm141064.ngspice",   // required,
                                                  // relative to the variant
                                                  // dir -- the file
                                                  // corners.py's ``.lib``
                                                  // sections are read from
      "design_include": "libs.tech/ngspice/design.ngspice", // optional --
                                                  // global switches/params
                                                  // included ahead of the
                                                  // model library, if the
                                                  // PDK ships one
      "search_roots": ["/extra/pdk/store"]       // optional, prepended to
                                                  // the built-in roots
    }

A block with PDK-specific derived properties -- gf180-sar-adc's
``Pdk.mim_stack`` / ``Pdk.mim_subckt()``, which map a variant to the metal
pair its MIM capacitor model sits between -- adds them by subclassing
:class:`Pdk` or wrapping :func:`find_pdk`'s result, not by editing this
module. That is exactly the kind of block-specific derived data this core
has no way to know in advance.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

HARNESS_DIR = Path(__file__).resolve().parent
SIM_DIR = HARNESS_DIR.parent
REPO_ROOT = SIM_DIR.parent

CONFIG_FILENAME = "pdk.json"
LOCAL_CONFIG_FILENAME = "pdk.local.json"

# Search roots used when nothing else pins the PDK down. Each is a directory
# expected to *contain* variant directories.
BUILTIN_SEARCH_ROOTS: tuple[str, ...] = (
    "~/.volare",
    "~/.ciel",
    "/usr/share/pdk",
    "/usr/local/share/pdk",
    "~/share/pdk",
    "/opt/pdk",
)

INSTALL_HINT = """\
PDK not found (or sim/pdk.json is not configured yet).

sim/pdk.json must name the PDK and the model file this harness resolves
paths against, e.g.:

    {
      "name": "<pdk-name>",
      "default_variant": "<variant>",
      "model_lib": "path/relative/to/the/variant/dir/models.ngspice"
    }

Once configured, point the harness at an install with one of:

    export <NAME>_PDK_PATH=/path/to/<variant>       # exact variant dir
    # or the conventional pair:
    export PDK_ROOT=/path/to/pdk-root
    export PDK=<variant>

...or commit-free machine-local config in sim/pdk.local.json (same shape as
sim/pdk.json; local wins on every key).
"""


class PdkConfigError(RuntimeError):
    """``sim/pdk.json`` is missing a key this module cannot proceed without."""


class PdkNotFound(RuntimeError):
    """Raised when no usable PDK install can be located."""


class PdkRefused(PdkNotFound):
    """An install was found but is not the one ``sim/pdk.json`` pins."""


#: Install marker the fleet PDK store writes into the variant directory.
STORE_MARKER = ".pdk-store.json"


@dataclass(frozen=True)
class Pdk:
    """A located PDK install."""

    name: str            # e.g. "gf180" -- from sim/pdk.json's "name"
    path: Path            # the resolved variant directory
    variant: str          # e.g. "gf180mcuD"
    source: str           # how it was found (for provenance)
    model_lib_rel: str    # relative path to the model .lib file, from config
    design_include_rel: str | None = None
    #: Compiled (OSDI) device models the harness loads, relative to the variant.
    osdi_rel: tuple[str, ...] = ()

    @property
    def osdi(self) -> tuple[Path, ...]:
        return tuple(self.path / rel for rel in self.osdi_rel)

    @property
    def model_lib(self) -> Path:
        """Model ``.lib`` file. ``corners.py`` sections are read from here."""
        return self.path / self.model_lib_rel

    @property
    def design_include(self) -> Path | None:
        """Global switches/params include, if the PDK config names one."""
        return (self.path / self.design_include_rel) if self.design_include_rel else None

    @property
    def version(self) -> str:
        """Best-effort install revision.

        First hit wins: ``<variant>/SOURCES``, ``<root>/.pdk-revision``, the
        root's own git HEAD, then the fleet store marker (which must name this
        variant). Same order as ``sim/env.sh`` after ``SOURCES``.
        """
        sources = self.path / "SOURCES"
        if sources.is_file():
            text = sources.read_text().strip()
            if text:
                return text.splitlines()[0].strip()
        root = self.path.parent
        marker = root / ".pdk-revision"
        if marker.is_file():
            lines = marker.read_text().strip().splitlines()
            return lines[0].strip() if lines else "unknown"
        if (root / ".git").exists():  # never an ancestor repo's HEAD
            proc = subprocess.run(
                ["git", "-C", str(root), "rev-parse", "HEAD"],
                capture_output=True, text=True, check=False,
            )
            if proc.returncode == 0:
                return proc.stdout.strip()
        try:
            store = json.loads((self.path / STORE_MARKER).read_text())
            if str(store["name"]).strip() == self.path.name:
                return str(store["version"]).strip()
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return "unknown"

    def provenance(self) -> dict:
        return {
            "name": self.name,
            "path": str(self.path),
            "variant": self.variant,
            "version": self.version,
            "discovered_via": self.source,
        }


def _expand(path: str) -> Path:
    """Expand ``~``/``$VAR``, then anchor to an absolute, lexically normalized path.

    The result is relative to the cwd at discovery time, never the cwd of a
    later simulator subprocess (which runs in its own workdir). Uses
    ``os.path.abspath`` semantics: ``..``/``.`` are collapsed textually and
    symlinks are NOT resolved, so a symlinked install keeps its spelling.
    """
    return Path(os.path.abspath(os.path.expandvars(os.path.expanduser(path))))


def _load_config(sim_dir: Path) -> dict:
    """Merge ``sim/pdk.json`` with ``sim/pdk.local.json`` (local wins)."""
    config: dict = {}
    for name in (CONFIG_FILENAME, LOCAL_CONFIG_FILENAME):
        candidate = sim_dir / name
        if candidate.is_file():
            try:
                config.update(json.loads(candidate.read_text()))
            except json.JSONDecodeError as exc:  # pragma: no cover - config typo
                raise PdkConfigError(f"{candidate} is not valid JSON: {exc}") from exc
    return config


def _require_config(config: dict, key: str, path_hint: Path) -> str:
    value = config.get(key)
    if not value:
        raise PdkConfigError(
            f"{path_hint / CONFIG_FILENAME}: missing required key {key!r}.\n\n" + INSTALL_HINT
        )
    return value


def _is_valid_variant_dir(path: Path, model_lib_rel: str) -> bool:
    return (path / model_lib_rel).is_file()


_INCLUDE_RE = re.compile(
    r"""^\s*\.(include|inc|lib)\s+(?:"([^"]+)"|'([^']+)'|(\S+))(\s+\S+)?""", re.IGNORECASE
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def file_hashes(pdk: Pdk) -> dict:
    """SHA-256 of every model file the deck can reach, and of each OSDI object.

    Follows ``.include`` / ``.lib <file> <section>`` from the model library and
    design include across all their sections. Keys are relative to the PDK
    root, so a record carries no machine path.
    """
    def key(path: Path) -> str:
        return Path(os.path.relpath(path, pdk.path.parent)).as_posix()

    models: dict[str, str] = {}
    queue = [pdk.model_lib] + ([pdk.design_include] if pdk.design_include else [])
    while queue:
        path = Path(os.path.abspath(queue.pop()))
        if key(path) in models:
            continue
        models[key(path)] = _sha256(path)
        for line in path.read_text(errors="replace").splitlines():
            match = _INCLUDE_RE.match(line)
            # ``.lib <name>`` (one token) opens a section; it includes nothing.
            if not match or (match.group(1).lower() == "lib" and not match.group(5)):
                continue
            queue.append(path.parent / next(g for g in match.group(2, 3, 4) if g))
    return {
        "models": dict(sorted(models.items())),
        "osdi": {key(path): _sha256(path) for path in pdk.osdi},
    }


def _check_pin(pdk: Pdk, sim_dir: Path) -> None:
    """Refuse an install that is not what the committed ``sim/pdk.json`` pins.

    Reads the committed file only, so ``pdk.local.json`` can say where the
    PDK is but cannot move the pin.
    """
    path = sim_dir / CONFIG_FILENAME
    pin = json.loads(path.read_text()) if path.is_file() else {}
    name, revision, sibling = pin.get("pdk"), pin.get("revision"), pin.get("sibling")
    if name and pdk.path.name != name:
        raise PdkRefused(f"PDK_NAME_MISMATCH: resolved {pdk.path}, sim/pdk.json pins {name!r}")
    if sibling and not (pdk.path.parent / sibling / "libs.tech/ngspice/models").is_dir():
        raise PdkRefused(
            f"SIBLING_MISSING: {sibling} is not installed next to {pdk.path}; "
            "the SG13CMOS5L model files depend on it"
        )
    if revision and pdk.version != revision:
        raise PdkRefused(
            f"PDK_REVISION_MISMATCH: installed {pdk.version} at {pdk.path}, "
            f"sim/pdk.json pins {revision}"
        )
    missing = [str(p) for p in pdk.osdi if not p.is_file()]
    if missing:
        raise PdkRefused(
            "OSDI_MISSING: " + ", ".join(missing) + " (sim/README.md 'OSDI build')"
        )


def find_pdk(sim_dir: Path | None = None) -> Pdk:
    """Locate the pinned PDK install, or raise :class:`PdkNotFound` (including
    :class:`PdkRefused`) / :class:`PdkConfigError`."""
    sim_dir = sim_dir or SIM_DIR
    pdk = _locate_pdk(sim_dir)
    _check_pin(pdk, sim_dir)
    return pdk


def _locate_pdk(sim_dir: Path) -> Pdk:
    config = _load_config(sim_dir)

    name = _require_config(config, "name", sim_dir)
    model_lib_rel = _require_config(config, "model_lib", sim_dir)
    design_include_rel = config.get("design_include")
    osdi_rel = tuple(config.get("osdi_preload") or ())
    variant = os.environ.get("PDK") or config.get("variant") or config.get("default_variant")
    if not variant:
        raise PdkConfigError(
            f"{sim_dir / CONFIG_FILENAME}: missing 'default_variant' (or set $PDK)."
        )

    env_var = f"{name.upper()}_PDK_PATH"
    direct = os.environ.get(env_var)
    if direct:
        path = _expand(direct)
        if not _is_valid_variant_dir(path, model_lib_rel):
            raise PdkNotFound(
                f"${env_var}={direct} does not look like a {name} variant directory "
                f"(expected {path / model_lib_rel}).\n\n" + INSTALL_HINT
            )
        return Pdk(
            name=name, path=path, variant=path.name, source=env_var,
            model_lib_rel=model_lib_rel, design_include_rel=design_include_rel,
            osdi_rel=osdi_rel,
        )

    tried: list[str] = []

    pdk_root = os.environ.get("PDK_ROOT")
    if pdk_root:
        path = _expand(pdk_root) / variant
        tried.append(str(path))
        if _is_valid_variant_dir(path, model_lib_rel):
            return Pdk(
                name=name, path=path, variant=variant, source="PDK_ROOT",
                model_lib_rel=model_lib_rel, design_include_rel=design_include_rel,
                osdi_rel=osdi_rel,
            )

    roots = list(config.get("search_roots") or ()) + list(BUILTIN_SEARCH_ROOTS)
    for root in roots:
        path = _expand(root) / variant
        tried.append(str(path))
        if _is_valid_variant_dir(path, model_lib_rel):
            return Pdk(
                name=name, path=path, variant=variant, source=f"search_root:{root}",
                model_lib_rel=model_lib_rel, design_include_rel=design_include_rel,
                osdi_rel=osdi_rel,
            )

    raise PdkNotFound(
        "Looked for %s variant %r in:\n  %s\n\n%s"
        % (name, variant, "\n  ".join(tried), INSTALL_HINT)
    )

