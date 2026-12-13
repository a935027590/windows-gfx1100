"""Plain-language causes for a model load that failed, read from the launcher and server logs.

Only error-looking lines are matched (an engine "E " line, a launcher "stopped:" line, or a line that
says error, failed, cannot or could not), so informational lines that mention memory or files don't
decide the cause. The first cause in CAUSES that matches wins. Nothing here is a promise: when no
pattern matches, the Dashboard keeps "See the server log".
"""
import re

ERROR_LINE = re.compile(r"^\s*(?:E\s|\[?error\]?|fatal)|\b(?:error|errors|failed|fails|failure|cannot|can't|could not|"
                        r"refus\w*|stopped:|throw|exception|out of memory|no such|not there|is missing|not enough|"
                        r"does not fit|already in use|invalid)\b", re.I)

PS_AT = re.compile(r"^At .+:\d+ char:\d+$")
PS_SCRIPT = re.compile(r"^\S+\.ps1 : ")

# (key, pattern, what happened, what to do next)
CAUSES = (
    ("port", re.compile(r"port is already in use|cannot bind [^\s:]+:\d+|only one usage of each socket address|"
                        r"address already in use|WSAEADDRINUSE", re.I),
     "Another program is already using the engine port.",
     "Stop the other server, or choose another Engine port under Advanced load settings."),
    ("key", re.compile(r"invalid api key|API mode needs a user-managed key|-ApiKey takes|The API key must be|"
                       r"API key file could not be read|is not set in this shell, so there is no key", re.I),
     "The local API key couldn't be used.",
     "Check the API key reference under Advanced load settings, or turn the local API off."),
    ("architecture", re.compile(r"no architecture plugin claims|architecture plugin '[^']*' is not loaded|"
                                r"no plugin named", re.I),
     "This Brilliance has no architecture plugin for this model.",
     "Choose a model from the Recommended list, or check Updates for a newer Brilliance."),
    ("missing-file", re.compile(r"-Model .*: no such|directio: cannot open|tokenizer: cannot open|"
                                r"\bis not there\b|stopped: .* is missing|cannot open as safetensors|"
                                r"no such file", re.I),
     "A model file is missing or can't be opened.",
     "Download the model again from its review, or choose the file under Choose a different model file."),
    ("host-ram", re.compile(r"pinned host memory|needs the host memory it pins|"
                            r"not enough (?:system |host )?(?:RAM|memory to pin)|host memory .*(?:short|not enough)", re.I),
     "This PC doesn't have enough free system RAM for this model.",
     "Close other programs and try again, or choose a smaller model."),
    ("vram", re.compile(r"out of memory|OutOfMemory|does not fit|not enough (?:VRAM|GPU memory)|"
                        r"vram alone would not be enough", re.I),
     "The model doesn't fit in the GPU memory of the chosen card.",
     "Choose a smaller model or a profile that uses more GPUs, or lower Context tokens under Advanced load settings."),
)


def explain(log_text, limit=400):
    """The likely cause of a failed load: {cause, summary, next, line}, or None when no known pattern
    matches. Reads only the last `limit` lines."""
    if not isinstance(log_text, str) or not log_text:
        return None
    lines = [line.strip() for line in log_text.splitlines()[-limit:] if line.strip()]
    # A PowerShell exception prints its message, then "At <script>:<line> char:<n>".
    errors = [line for n, line in enumerate(lines) if ERROR_LINE.search(line) or PS_SCRIPT.match(line)
              or (n + 1 < len(lines) and PS_AT.match(lines[n + 1]))]
    for key, pattern, summary, step in CAUSES:
        for line in reversed(errors):
            if pattern.search(line):
                return {"cause": key, "summary": summary, "next": step, "line": line[:300]}
    return None
