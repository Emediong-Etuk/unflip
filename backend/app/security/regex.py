"""Agent-written patterns run only in RE2, which cannot hang."""
import re2

_opts = re2.Options()
_opts.log_errors = False
_opts.max_mem = 8 << 20


def re2_finditer(pattern, text):
    # RE2 only turns on multi-line anchors through the flag inside the pattern.
    rx = re2.compile("(?m)" + pattern, _opts)
    return [m.group(rx.groups) for m in rx.finditer(text)]
