"""Run Sentry's real trim_function_name() (used by grouping) on both name forms."""
import sys, types, importlib.util, json

src = sys.argv[1]
names = json.load(open(sys.argv[2]))

# Stub the few imports functions.py needs that are not used by trim_function_name.
for mod in ["django", "django.core", "django.core.exceptions", "django.core.validators",
            "sentry", "sentry.interfaces", "sentry.interfaces.stacktrace", "sentry.utils",
            "sentry.utils.safe", "sentry.stacktraces"]:
    sys.modules[mod] = types.ModuleType(mod)
sys.modules["django.core.exceptions"].ValidationError = Exception
sys.modules["django.core.validators"].URLValidator = object
sys.modules["sentry.interfaces.stacktrace"].Frame = object
sys.modules["sentry.utils.safe"].setdefault_path = None

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m

load("sentry.stacktraces.platform", f"{src}/platform.py")
f = load("sentry.stacktraces.functions", f"{src}/functions.py")

out = []
for case in names:
    a, b = case["a"], case["b"]
    ta, tb = f.trim_function_name(a, "native"), f.trim_function_name(b, "native")
    out.append({"case": case["case"], "a": a, "b": b, "grouping_a": ta, "grouping_b": tb, "same_for_grouping": ta == tb})
print(json.dumps(out, indent=2))
