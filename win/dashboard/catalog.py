"""Find profiles and local model files for the dashboard."""

import importlib.util
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote


MODEL_ENTRY = re.compile(r"^ {2}([^\s#][^:]*):\s*(?:#.*)?$")
SETTING = re.compile(r"^ {4}([\w-]+):\s*(.*)$")
FETCH = re.compile(
    r"^[ \t]*#[ \t]*brilliance-fetch(?P<kind>-draft|-template|-sidecar|-adapter)?[ \t]*:"
    r"[ \t]*([\w.-]+/[\w.-]+)[ \t]+([\w./-]+)(?:[ \t]+([\w./-]+))?[ \t]*$", re.M
)
DOCUMENTED_MODEL = re.compile(
    r"^# The model file: ([\w.-]+/[\w.-]+) on Hugging Face"
    r"(?: \(revision ([0-9a-f]{7,40})\))?", re.M
)
# memory: gpu-memory-mib caps what a profile asks of each card (the -16g layouts set 14336).
GPU_MEMORY = re.compile(r"^memory:[ \t]*(?:#.*)?\n(?:(?:[ \t]*#.*|[ \t]*|  .*)\n)*?  gpu-memory-mib:[ \t]*(\d+)", re.M)
# A pipeline stage profile (PP2xTP2): radiance refuses it as a plain server; tools/serve-pipe.ps1 starts it.
PIPELINE = re.compile(r"^[ \t]*#[ \t]*brilliance-env[ \t]*:.*\bRADIANCE_PIPE_REQUIRED=(?!0\b)\S", re.M)
# tools/serve-pipe.ps1 starts a pipeline profile as two stages (RADIANCE_PIPE_STAGE=0/2 and 1/2), each on the
# profile's own tp cards, so it uses stages x tp GPUs.
PIPE_STAGES = 2


def profile_gpus(tp, pipeline):
    """The GPUs a profile uses: its tp, times the stages for a pipeline profile (PP2xTP2: 2 x 2 = 4)."""
    try:
        cards = max(1, int(tp))
    except (TypeError, ValueError):
        cards = 1
    return cards * (PIPE_STAGES if pipeline else 1)
NON_CHAT = {"embeddinggemma2": "Embeddings", "nemotron-rerank": "Reranking", "qwen3-asr": "Speech to text",
            "qwen-image": "Images", "flux3-klein": "Images", "sdxl": "Images", "ltx-2.5": "Video"}


# A profile's first comment line names its model: "# Brilliance profile: Ornith 1.5 9B IQ8R on one ...".
TITLE_LINE = re.compile(r"^#\s*(?:Brilliance(?: starter| preview)? profile(?:\s*\([^)]*\))?:\s*)?(.+)$")
TITLE_END = re.compile(r"\s+(?:on|in|with|for|served|from|as)\s|\s*[(,;#]|[.:](?:\s|$)|'s\s")


def profile_title(source, stem):
    """A readable title from the profile's header comment; the file stem when the header has none."""
    first = next((line for line in source.splitlines() if line.strip()), "")
    match = TITLE_LINE.match(first.strip())
    text = match[1].strip() if match else ""
    if text.casefold().startswith(stem.casefold() + ","):
        text = text[len(stem) + 1:].strip()
    end = TITLE_END.search(text)
    title = (text[:end.start()] if end else text).strip()
    if (not title or not title[0].isupper() or len(title) > 48 or not re.search(r"[A-Za-z]{2}", title)
            or re.search(r"\b(?:profile|variant|EXPERIMENTAL)\b", title, re.I)):
        return stem
    if stem.endswith("-16g") and "16 GB" not in title:
        title += ", 16 GB cards"
    return title


def download_info(kind, repo, rev, filename):
    return {"kind": kind, "repo": repo, "revision": rev, "file": filename,
            "url": f"https://huggingface.co/{repo}/tree/{quote(rev, safe='')}"}


def scalar(value):
    return re.split(r"\s+#", value, 1)[0].strip().strip("\"'")


INTEGRATED_MEMORY = 2 * 1024**3
# AMD's names for integrated graphics: "AMD Radeon(TM) Graphics", "Radeon 890M Graphics", "Radeon Vega 8".
INTEGRATED_NAME = re.compile(r"radeon\s*(?:\(tm\)\s*)?(?:graphics|\d{3,4}m\b|vega\b)", re.I)


def integrated_adapter(name, memory, known=True):
    """Whether an adapter is integrated graphics. Windows records only the dedicated carve-out, and an
    APU's can be exactly 2 GiB, so 2 GiB or less counts as integrated, as does no dedicated memory at all
    (shared system memory only) and an integrated-graphics name. When the driver key couldn't be read
    (known False), a card isn't hidden just because its memory is unknown."""
    if INTEGRATED_NAME.search(name or ""):
        return True
    if memory is None:
        return known
    return memory <= INTEGRATED_MEMORY


def windows_adapters():
    """Read the present PCI display devices from SetupAPI without loading HIP."""
    if os.name != "nt":
        return []
    import ctypes
    import uuid
    import winreg
    from ctypes import wintypes as win

    class Info(ctypes.Structure):
        _fields_ = [("size", win.DWORD), ("guid", ctypes.c_ubyte * 16),
                    ("device", win.DWORD), ("reserved", ctypes.c_void_p)]

    api = ctypes.WinDLL("setupapi")
    guid = (ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID("4d36e968-e325-11ce-bfc1-08002be10318").bytes_le)
    api.SetupDiGetClassDevsW.argtypes = (ctypes.c_void_p, win.LPCWSTR, win.HWND, win.DWORD)
    api.SetupDiGetClassDevsW.restype = win.HANDLE
    api.SetupDiEnumDeviceInfo.argtypes = (win.HANDLE, win.DWORD, ctypes.POINTER(Info))
    api.SetupDiGetDeviceRegistryPropertyW.argtypes = (win.HANDLE, ctypes.POINTER(Info), win.DWORD,
        ctypes.POINTER(win.DWORD), ctypes.c_void_p, win.DWORD, ctypes.POINTER(win.DWORD))
    api.SetupDiDestroyDeviceInfoList.argtypes = (win.HANDLE,)
    group = api.SetupDiGetClassDevsW(guid, None, None, 2)  # DIGCF_PRESENT
    if group == ctypes.c_void_p(-1).value:
        return []

    def prop(info, code):
        buffer = ctypes.create_string_buffer(4096)
        size = win.DWORD()
        if api.SetupDiGetDeviceRegistryPropertyW(group, ctypes.byref(info), code, None,
                                                 buffer, len(buffer), ctypes.byref(size)):
            return buffer.raw[:size.value]
        return b""

    def description(info, code):
        return prop(info, code).decode("utf-16-le", "replace").rstrip("\0")

    devices = []
    try:
        for index in range(256):
            info = Info(size=ctypes.sizeof(Info))
            if not api.SetupDiEnumDeviceInfo(group, index, ctypes.byref(info)):
                break
            hardware = description(info, 1)
            bus = prop(info, 0x15)
            if not hardware.upper().startswith("PCI\\VEN_1002&") or len(bus) != 4:
                continue
            name = description(info, 0xC) or description(info, 0) or "AMD display adapter"
            name = name.rsplit(";", 1)[-1]
            memory = None
            known = False
            driver = description(info, 0x9)
            if driver:
                try:
                    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                        r"SYSTEM\CurrentControlSet\Control\Class" + "\\" + driver) as key:
                        known = True
                        memory, _ = winreg.QueryValueEx(key, "HardwareInformation.qwMemorySize")
                        if isinstance(memory, bytes):
                            memory = int.from_bytes(memory, "little")
                except OSError:
                    pass
            memory = memory if type(memory) is int and memory > 0 else None
            devices.append({"bus": int.from_bytes(bus, "little"), "name": name,
                            "bytes": memory, "integrated": integrated_adapter(name, memory, known)})
    finally:
        api.SetupDiDestroyDeviceInfoList(group)
    return sorted(devices, key=lambda item: item["bus"])


def models_in(lines):
    """The block layout also read by serve.ps1. Leave YAML validation to Radiance."""
    in_models = False
    start = None
    for i, line in enumerate([*lines, "end:"]):
        if re.match(r"^[\w-]+:", line):
            if start is not None:
                yield start, i
                start = None
            in_models = line.split(":", 1)[0] == "models"
        elif in_models and MODEL_ENTRY.fullmatch(line):
            if start is not None:
                yield start, i
            start = i


def local_path(raw, base=None):
    """Accept only local paths. Resolve junctions before accessing files."""
    path = Path(raw)
    if not path.is_absolute():
        if base is None or path.anchor:
            raise ValueError("Enter an absolute local path.")
        path = base / path
    if str(path).startswith("\\\\"):
        raise ValueError("Choose a local drive.")
    if os.name == "nt":
        import ctypes
        if ctypes.windll.kernel32.GetDriveTypeW(str(path.anchor)) == 4:
            raise ValueError("Choose a local drive.")
    path = path.resolve()
    if str(path).startswith("\\\\"):
        raise ValueError("Choose a local drive.")
    if os.name == "nt":
        import ctypes
        if ctypes.windll.kernel32.GetDriveTypeW(str(path.anchor)) == 4:
            raise ValueError("Choose a local drive.")
    return path


LOOPER_ADAPTER = re.compile(r"^ {4,}looper-adapter:[ \t]*(\S[^#\n]*?)[ \t]*(?:#.*)?$", re.M)


def missing_adapters(text, downloads, roots, win):
    """The download entries (a .safetensors and its .json) of each Looper adapter the profile declares
    that is neither at its looper-adapter: path nor at <root>/<owner>/<repo>/<file> in a model folder:
    serve.ps1's adapter check (THE LOOPER ADAPTER) in short. Without a declared source there is nothing
    to offer, so such an adapter is left to the launcher's message."""
    configured = [scalar(m[1]) for m in LOOPER_ADAPTER.finditer(text)]
    sources = [d for d in downloads if d["kind"] == "adapter" and (d["file"] or "").endswith(".safetensors")]
    missing = []
    for source in sources:
        def whole(path):
            try:
                return path.is_file() and path.with_suffix(".json").is_file()
            except OSError:
                return False
        here = False
        for value in configured:
            try:
                here = here or whole(local_path(value, win))
            except (OSError, ValueError):
                pass
        candidates = [root / source["repo"] / source["file"] for root in roots]
        hf = [value.replace("\\", "/").split("/hf/", 1) for value in configured]
        candidates += [Path(parts[0] + "/hf") / source["repo"] / source["file"] for parts in hf if len(parts) == 2]
        if here or any(whole(path) for path in candidates):
            continue
        json_file = source["file"][:-len(".safetensors")] + ".json"
        missing += [source, *(d for d in downloads if d["kind"] == "adapter" and d["repo"] == source["repo"]
                              and d["file"] == json_file)]
    return missing


# A model entry's own companion files and the fetch kind that declares each one's source.
COMPANIONS = {"draft": "draft-model", "sidecar": "weight-sidecar", "template": "override-chat-template"}


def missing_files(companions, downloads, detected, store, win):
    """The download entry of each drafter, weight sidecar or chat template the profile declares a source
    for that a start of the detected model would not find, in serve.ps1's order (THE DRAFTER, THE SIDECAR,
    THE CHAT TEMPLATE): the profile's path; for a sidecar or template, the same file name beside the model;
    a complete fetch in the store (<store>/<owner>/<repo>/<file> with its .hfget-manifest-<file>). Without a
    declared source there is nothing to offer, and the launcher's message says what to do."""
    def here(path):
        try:
            return path.is_file()
        except OSError:
            return False
    folder = None
    if detected:
        try:
            folder = Path(detected) if Path(detected).is_dir() else Path(detected).parent
        except OSError:
            folder = None
    missing = []
    for kind, configured in companions.items():
        source = next((d for d in downloads if d["kind"] == kind), None)
        if source is None:
            continue
        found = False
        try:
            found = here(local_path(configured, win))
        except (OSError, ValueError):
            pass
        if not found and kind != "draft" and folder is not None:
            found = here(folder / configured.replace("\\", "/").rsplit("/", 1)[-1])
        if not found and store and source["file"]:
            dest = Path(store) / source["repo"]
            found = here(dest / source["file"]) and here(dest / (".hfget-manifest-" + re.sub(r"[\\/]", "_", source["file"])))
        if not found:
            missing.append(source)
    return missing


@dataclass
class Profile:
    path: Path
    title: str
    source: str
    download_gib: float | None

    def info(self, roots, win, source=None):
        lines = (self.path.read_text(encoding="utf-8-sig") if source is None else source).splitlines()
        entries = []
        text = "\n".join(lines)
        downloads = []
        generated_fetch = None
        if self.source != "Custom":
            for match in FETCH.finditer(text):
                kind, repo, rev, name = match.groups()
                downloads.append(download_info((kind or "-model")[1:], repo, rev, name))
                # A Looper adapter is read with its same-stem .json (serve.ps1 fetches both).
                if kind == "-adapter" and name and name.endswith(".safetensors"):
                    downloads.append(download_info("adapter", repo, rev, name[:-len(".safetensors")] + ".json"))
        primary = next((x for x in downloads if x["kind"] == "model"), None)
        for start, end in models_in(lines):
            options = {m[1]: scalar(m[2]) for s in lines[start + 1:end]
                       if (m := SETTING.fullmatch(s))}
            target = options.get("model", "")
            selected = None
            if target.lower().endswith(".rad"):
                filename = target.replace("\\", "/").rsplit("/", 1)[-1]
                if primary is None and self.source == "Built-in":
                    documented = DOCUMENTED_MODEL.search(text)
                    if documented:
                        repo, rev = documented.groups()
                        rev = rev or "main"
                        primary = download_info("model", repo, rev, filename)
                        generated_fetch = f"# brilliance-fetch: {repo} {rev} {filename}"
                        downloads.insert(0, primary)
                elif primary is not None and primary["file"] is None:
                    primary["file"] = filename
                    generated_fetch = f"# brilliance-fetch: {primary['repo']} {primary['revision']} {filename}"
                try:
                    selected = local_path(target, win)
                    if not selected.is_file():
                        selected = None
                except (OSError, ValueError):
                    pass
                if selected is None:
                    candidates = []
                    # The repository layout is more specific than a same-named root file.
                    repo_file = target.replace("\\", "/").split("/hf/", 1)
                    for root in roots:
                        if primary:
                            candidates.append(root / primary["repo"] / (primary["file"] or filename))
                        if len(repo_file) == 2:
                            candidates.append(root / repo_file[1])
                        candidates.append(root / filename)
                    for p in candidates:
                        try:
                            candidate = local_path(p)
                            if candidate.is_file():
                                selected = candidate
                                break
                        except (OSError, ValueError):
                            continue
            model = MODEL_ENTRY.fullmatch(lines[start])[1].strip("\"'")
            try:
                detected_bytes = selected.stat().st_size if selected is not None else None
            except OSError:
                selected, detected_bytes = None, None
            companions = {kind: options[key] for kind, key in COMPANIONS.items()
                          if options.get(key) and options[key] != "none"}
            entries.append({
                "id": model,
                "capability": NON_CHAT.get(model) if self.source == "Built-in" else None,
                "configured": target,
                "detected": str(selected) if selected is not None else None,
                "detected_bytes": detected_bytes,
                "defaults": {k: options[k] for k in ("tp", "max-model-len", "max-num-seqs") if k in options},
                "placement": options.get("placement") or None,
            })
        try:
            host_bytes = self.switch_host_bytes(text) if len(entries) == 1 else None
        except (ValueError, TypeError):
            host_bytes = None
        cap = GPU_MEMORY.search(text + "\n")
        pipeline = bool(PIPELINE.search(text))
        adapter_missing = []
        own = {}
        if len(entries) == 1 and self.source != "Custom":
            adapter_missing = missing_adapters(text, downloads, roots, win)
            own = companions
        return {"title": self.title, "source": self.source, "entries": entries, "host_bytes": host_bytes,
                "download_gib": self.download_gib,
                "gpu_memory_mib": int(cap[1]) if cap else None,
                "pipeline": pipeline,
                # Every card count the dashboard shows or checks (the GPU picker, Discover's fit) reads this.
                "gpus": profile_gpus(entries[0]["defaults"].get("tp", 1) if entries else 1, pipeline),
                "downloads": downloads if primary and len(entries) == 1 else [],
                # A Looper adapter that is not on this PC (serve.ps1 looks for it the same way), then
                # (Catalog.profile_info, once the model is found) a missing drafter, weight sidecar or chat
                # template; the load page offers a download of these files alone when the model is here.
                "missing_companions": adapter_missing,
                "_companions": own,
                "generated_fetch": generated_fetch}

    def switch_host_bytes(self, source):
        """Estimate explicit host tiers and engine allowances, without touching a GPU."""
        lines = source.splitlines()
        (start, end), = models_in(lines)
        options = {match[1]: scalar(match[2]) for line in lines[start + 1:end]
                   if (match := SETTING.fullmatch(line))}
        tiers = sum(int(options.get(key, 0)) for key in ("host-pool-mib", "expert-ram-mib", "prefix-cache-mib"))
        floor = max(6144, int(options.get("host-headroom-mib", 0)))
        ppc = re.search(r"^  process-per-card:\s*(true|yes|on|1)\b", source, re.M | re.I)
        followers = max(0, int(options.get("tp", 1)) - 1) if ppc else 0
        return (floor + tiers + 8192 + followers * 2048) << 20

    def tuned(self, source, context, parallel):
        lines = source.splitlines()
        entries = list(models_in(lines))
        if len(entries) != 1:
            raise ValueError("Model overrides require a single-model profile.")
        start, end = entries[0]
        settings = {"max-model-len": context, "max-num-seqs": parallel}
        for i in range(start + 1, end):
            match = SETTING.fullmatch(lines[i])
            if match and settings.get(match[1]) is not None:
                lines[i] = f"    {match[1]}: {settings.pop(match[1])}"
        lines[start + 1:start + 1] = [f"    {k}: {v}" for k, v in settings.items() if v is not None]
        # Radiance resolves a relative expert-profile against the YAML directory.
        for i, line in enumerate(lines):
            match = SETTING.fullmatch(line)
            if match and match[1] == "expert-profile":
                p = local_path(scalar(match[2]), self.path.parent)
                lines[i] = f"    expert-profile: {json.dumps(p.as_posix(), ensure_ascii=False)}"
        return "\n".join(lines) + "\n"


class Catalog:
    def __init__(self, win, user, configured_dirs=(), desktop=False):
        self.win = win
        self.model_scan = None
        settings = {}
        try:
            value = json.loads((user / "settings.json").read_text(encoding="utf-8-sig"))
            if isinstance(value, dict):
                settings = value
        except (OSError, ValueError):
            pass
        profile = settings.get("profile_default")
        self.default_profile = profile if isinstance(profile, str) else None
        default = os.environ.get("LOCALAPPDATA")
        default = str(Path(default) / "radiance" / "hf") if default else ""
        xdg = os.environ.get("XDG_CACHE_HOME")
        cache = str(Path(xdg) / "radiance" / "hf") if xdg else default
        self.download_root = (os.environ.get("BRILLIANCE_HF_CACHE") or settings.get("model_dir")
                              or (str(user / "models") if desktop else cache))
        self.configured_dirs = (*configured_dirs, self.download_root, cache,
                                str(user / "models"), str(win / "models"))
        self.user = user

    def roots(self):
        found = []
        for raw in self.configured_dirs:
            if not isinstance(raw, str) or not raw:
                continue
            try:
                path = local_path(raw, self.win)
                if path.is_dir() and path not in found:
                    found.append(path)
            except (OSError, ValueError):
                continue
        return found

    def recommendations(self):
        path = self.win / "libexec/brilliance/recommended.json"
        if path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8-sig"))
            except (OSError, ValueError):
                return {}
        elif (self.win / "tools/recommended_quants.py").is_file():
            # The checkout uses the same generator that creates the ZIP's recommended.json.
            spec = importlib.util.spec_from_file_location(
                "recommended_quants", self.win / "tools/recommended_quants.py")
            generator = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(generator)
            data, _ = generator.setup_list(self.win.parent)
        else:
            return {}
        entries = {item["profile"]: item for item in data.get("recommended", [])}
        first = data.get("first_test")
        if isinstance(first, dict) and isinstance(first.get("profile"), str):
            entries.setdefault(first["profile"], first)
        return entries

    def profiles(self, recommendations=None):
        if recommendations is None:
            recommendations = self.recommendations()
        items = {}
        sources = (
            (self.win / "profiles", "", "Built-in"),
            (self.win / "profiles" / "experimental", "experimental/", "Experimental"),
            (self.win / "profiles" / "red", "red/", "Local test"),
            (self.user / "profiles", "custom/", "Custom"),
        )
        for directory, prefix, source in sources:
            for path in sorted(directory.glob("*.yaml")):
                name = prefix + path.stem
                recommendation = recommendations.get(name, {})
                title = recommendation.get("family")
                if not title:
                    try:
                        title = profile_title(path.read_text(encoding="utf-8-sig"), path.stem)
                    except (OSError, UnicodeError):
                        title = path.stem
                items[name] = Profile(path, title, source, recommendation.get("download_gib"))
        return items

    def profile_info(self, profile, roots, source=None, local_models=None):
        info = profile.info(roots, self.win, source)
        if local_models is None:
            local_models = self.model_scan.catalog() if self.model_scan else []
        for entry in info["entries"]:
            if entry["detected"] or not entry["configured"].casefold().endswith(".rad"):
                continue
            name = entry["configured"].replace("\\", "/").split("/")[-1].casefold()
            matches = [item for item in local_models if item["name"].casefold() == name]
            if len(matches) == 1:
                entry["detected"] = matches[0]["path"]
                entry["detected_bytes"] = matches[0]["bytes"]
        companions = info.pop("_companions", {})
        if companions and info["downloads"]:
            # Plain loads pass the detected model with -Model and no -ModelDir: serve.ps1's store is then
            # BRILLIANCE_HF_CACHE or the settings' model folder, the download root.
            info["missing_companions"] = info["missing_companions"] + missing_files(
                companions, info["downloads"], info["entries"][0]["detected"], self.download_root, self.win)
        return info

    def list(self):
        roots = self.roots()
        models = self.model_scan.catalog() if self.model_scan else []
        recommendations = self.recommendations()
        entries = []
        for name, profile in self.profiles(recommendations).items():
            if name == "sandbox":
                continue
            try:
                info = self.profile_info(profile, roots, local_models=models)
            except (OSError, ValueError):
                continue
            if len(info["entries"]) == 1:
                del info["generated_fetch"]
                entries.append({"profile": name, "recommended": name in recommendations, **info})
        drives = []
        if os.name == "nt":
            import ctypes
            drives = [d for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
                      if ctypes.windll.kernel32.GetDriveTypeW(d := f"{letter}:\\") in (2, 3)]
        names = {e["profile"] for e in entries}
        custom = f"custom/{self.default_profile}"
        default = custom if custom in names else self.default_profile
        return {"profiles": entries, "local_models": models, "roots": [str(r) for r in roots], "drives": drives,
                "default_profile": default, "download_root": self.download_root}


def browse(raw):
    folder = local_path(raw)
    if not folder.is_dir():
        raise ValueError("Choose an existing local folder.")
    entries = []
    for p in folder.iterdir():
        try:
            if p.is_dir():
                entries.append({"name": p.name, "path": str(p), "directory": True})
            elif p.suffix.lower() == ".rad" and p.is_file():
                entries.append({"name": p.name, "path": str(p), "directory": False,
                                "bytes": p.stat().st_size})
        except OSError:
            continue
    entries.sort(key=lambda x: (not x["directory"], x["name"].casefold()))
    return {"folder": str(folder), "parent": str(folder.parent), "entries": entries[:500],
            "more": len(entries) > 500}
