"""
Minimal stand-in for the `streamlit` module so that app.py can be executed
top-to-bottom in an automated test (each page rendered once) on machines
where Streamlit is not installed. It checks that every page runs without
Python errors; it does NOT test the visual layout - that is covered by the
user acceptance checklist on a real Streamlit installation.
"""
import sys
import types


class _SessionState(dict):
    def __getattr__(self, k):
        try:
            return self[k]
        except KeyError:
            raise AttributeError(k)

    def __setattr__(self, k, v):
        self[k] = v


class _Ctx:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def __getattr__(self, name):
        return getattr(_st, name)


class _Stub(types.ModuleType):
    def __init__(self, page_index=0, buttons=()):
        super().__init__("streamlit")
        self.session_state = _SessionState()
        self.page_index = page_index
        self.pressed = set(buttons)
        self.calls = []
        self.sidebar = _Ctx()

    # --- layout
    def columns(self, spec, **k):
        n = spec if isinstance(spec, int) else len(spec)
        return [_Ctx() for _ in range(n)]

    def tabs(self, labels):
        return [_Ctx() for _ in labels]

    def expander(self, *a, **k):
        return _Ctx()

    def form(self, *a, **k):
        return _Ctx()

    def container(self, *a, **k):
        return _Ctx()

    def spinner(self, *a, **k):
        return _Ctx()

    def progress(self, *a, **k):
        return _Ctx()

    # --- inputs
    def radio(self, label, options, **k):
        return options[self.page_index] if label == "Navigate" else options[0]

    def selectbox(self, label, options, index=0, **k):
        return options[index]

    def text_input(self, label, value="", **k):
        return value

    def text_area(self, label, value="", **k):
        return value

    def checkbox(self, label, value=False, **k):
        return True if any(p in label for p in self.pressed) else value

    def toggle(self, label, value=False, **k):
        return value

    def button(self, label, **k):
        hit = any(p in label for p in self.pressed)
        self.calls.append(("button", label, hit))
        return hit and not k.get("disabled")

    def form_submit_button(self, label, **k):
        return self.button(label, **k)

    def file_uploader(self, *a, **k):
        return None

    def download_button(self, label, data, *a, **k):
        assert data, f"download '{label}' has no data"
        self.calls.append(("download", label, len(data)))
        return False

    def cache_resource(self, fn=None, **k):
        return fn if fn else (lambda f: f)

    def rerun(self):
        raise _Rerun()

    def __getattr__(self, name):  # markdown, write, info, error, dataframe, plotly_chart ...
        def f(*a, **k):
            self.calls.append((name, a[:1], None))
            return None
        return f


class _Rerun(Exception):
    pass


_st = None


def install(page_index=0, buttons=()):
    global _st
    _st = _Stub(page_index, buttons)
    sys.modules["streamlit"] = _st
    return _st
