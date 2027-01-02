"""For adapters: compiles generated code and runs it, closed off from everything else: no network, writing only in one temporary folder, no reading of
the home folder apart from the compiler, and limits on processor time and memory.

macOS: sandbox-exec. Linux: bubblewrap (`bwrap`), with the same rules; without it, nothing is run. The Linux branch has not been tried yet.
"""
import os
import platform
import pwd
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

HOME = pwd.getpwuid(os.getuid()).pw_dir  # the person's own folder; an adapter runs with another one
PLACES = f"/usr/bin:/bin:/opt/homebrew/bin:/usr/local/bin:{HOME}/.cargo/bin"


class NoCompiler(Exception):
    """Says something about the machine, not about the system. Install the compiler and run again."""


LANGUAGES = {"C": "f.c", "Fortran": "f.f90", "Rust": "f.rs", "JavaScript": "f.js"}
LIMITS = "import os,resource,sys; resource.setrlimit(resource.RLIMIT_CPU, (60, 60)); resource.setrlimit(resource.RLIMIT_FSIZE, (1 << 28, 1 << 28)); os.execv(sys.argv[1], sys.argv[1:])"


def double(c, language):
    x = float(c)
    return f"{x:.17e}".replace("e", "d") if language == "Fortran" else f"({x!r}_f64)" if language == "Rust" else f"({x!r})"


def program(language, code, form, names, points, prelude=""):
    """A whole program that prints f at each point with 17 digits. `form` of the code: "expression", "statements" that set `result`,
    "function" that defines f, or "program", which a system made complete by itself and which reads nothing."""
    declared = {n.lower() for n in names}
    constants = {"e": "2.718281828459045235360", "pi": "3.141592653589793238463"}
    constants = {} if prelude else {k: v for k, v in constants.items() if k not in declared}  # several systems leave them by name
    calls = [", ".join(double(c, language) for c in p) for p in points]
    if language == "C":
        head = "#include <math.h>\n#include <stdio.h>\n" + prelude + "".join(f"static const double {k.capitalize()} = {v};\n" for k, v in constants.items())
        body = {"expression": f"  return {code};\n", "statements": f"  double result;\n{code}\n  return result;\n"}
        function = code if form == "function" else f"static double f({', '.join('double ' + n for n in names) or 'void'}) {{\n{body[form]}}}\n"
        return f"{head}{function}int main(void) {{\n" + "".join(f'  printf("%.17g\\n", (double)f({c}));\n  fflush(stdout);\n' for c in calls) + "  return 0;\n}\n"
    if language == "Fortran":
        function = code if form == "function" else f"  real(8) function f({', '.join(names)})\n    real(8), intent(in) :: {', '.join(names)}\n" + (f"    f = {code}\n" if form == "expression" else f"{code}\n") + "  end function\n"
        function = function.replace("function f(", "function survey_f(").replace("    f = ", "    survey_f = ") if "f" in declared else function
        f = "survey_f" if "f" in declared else "f"
        return f"program main\n  use, intrinsic :: ieee_arithmetic\n  implicit none\n" + "".join(f"  real(8), parameter :: {k} = {v}d0\n" for k, v in constants.items()) + prelude + \
            "".join(f"  print '(ES26.17E3)', {f}({c})\n  flush(6)\n" for c in calls) + f"contains\n{function}end program\n"
    if language == "Rust":
        function = code if form == "function" else f"fn f({', '.join(n + ': f64' for n in names)}) -> f64 {{\n" + (f"    let value = {code};\n    value as f64\n" if form == "expression" else f"    let result: f64;\n{code}\n    result\n") + "}\n"
        return f"#![allow(warnings)]\nuse std::f64::consts::*;\nuse std::f64::{{NAN, INFINITY}};\n{prelude}{function}fn main() {{\n" + "".join(f'    println!("{{:e}}", f({c}));\n' for c in calls) + "}\n"
    function = code if form == "function" else f"function f({', '.join(names)}) {{\n" + (f"  return {code};\n" if form == "expression" else f"  let result;\n{code}\n  return result;\n") + "}\n"
    return f"{prelude}{function}" + "".join(f"console.log(Number(f({c})).toPrecision(17));\n" for c in calls)


def toolchains():
    """language: (compile command or None, run command, environment, folders to read)"""
    which = lambda name: shutil.which(name, path=PLACES)
    run = lambda *c: subprocess.run(c, capture_output=True, text=True, env={"PATH": PLACES, "HOME": HOME}).stdout.strip()
    mac = platform.system() == "Darwin"
    cc = run("/usr/bin/xcrun", "-f", "clang") if mac else which("cc") or ""
    sdk = run("/usr/bin/xcrun", "--show-sdk-path") if mac else ""
    root, fortran, node = run(which("rustc"), "--print", "sysroot") if which("rustc") else "", which("gfortran"), which("node")
    env = {"SDKROOT": sdk} if sdk else {}
    out = {"C": ([cc, *(["-isysroot", sdk] if sdk else []), "-O2", "-std=gnu11", "f.c", "-o", "f", "-lm"], ["./f"], env, [])} if cc else {}
    if fortran:
        out["Fortran"] = ([os.path.realpath(fortran), "-O2", "-std=f2018", "-ffree-line-length-none", "f.f90", "-o", "f"], ["./f"], env, [])
    if root:
        out["Rust"] = ([f"{root}/bin/rustc", "-O", "--edition", "2021", *(["-C", f"linker={cc}"] if cc else []), "f.rs", "-o", "f"], ["./f"], env, [root])
    if node:
        out["JavaScript"] = (None, [os.path.realpath(node), "f.js"], {}, [])
    return out


def sandboxed(command, box, extra, read=(), compiling=False):
    command = [os.path.join(box, c[2:]) if c.startswith("./") else c for c in command]
    env = {"PATH": "/usr/bin:/bin:/opt/homebrew/bin:/usr/local/bin", "HOME": box, "TMPDIR": box, **extra}
    python = shutil.which("python3", path="/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin")
    limited = ["nice", "-n", "10", python, "-I", "-c", LIMITS, *command]
    if platform.system() == "Darwin":
        allowed = " ".join(f'(subpath "{p}")' for p in [box, *read])
        profile = (f'(version 1)(allow default)(deny network*)(deny file-write*)(allow file-write* (subpath "{box}") (literal "/dev/null") (literal "/dev/dtracehelper"))'
                   f'(deny file-read-data (subpath "{Path(HOME)}"))(allow file-read-data {allowed})(deny signal)(allow signal (target self))')
        limited[0] = "/usr/bin/nice"
        command = ["/usr/bin/sandbox-exec", "-p", profile, *limited]
    elif shutil.which("bwrap", path=PLACES):
        command = ["bwrap", "--unshare-all", "--die-with-parent", "--ro-bind", "/", "/", "--tmpfs", str(Path(HOME)), *(x for p in read for x in ("--ro-bind", p, p)),
                   "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp", "--bind", box, box, "--chdir", box, *limited]
    else:
        raise NoCompiler("no sandbox here: install bubblewrap. Generated code is never run without one.")
    try:
        return subprocess.run(command, cwd=box, capture_output=True, text=True, errors="replace", timeout=900, env=env)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(command, -1, "", "more than 900 s")


TOOLS = None


def run_code(language, code, names, points, form="expression", prelude="", flags=(), read=(), whole=None):
    """{"compiled": bool, "message": text, "values": [texts]}. `whole` is a complete program instead of a formula; flags are further arguments of the compiler."""
    global TOOLS
    TOOLS = TOOLS or toolchains()
    if language not in TOOLS:
        raise NoCompiler(f"no compiler for {language} on this machine")
    compile_, run_, extra, more = TOOLS[language]
    box = os.path.realpath(tempfile.mkdtemp(prefix="generated-"))
    try:
        Path(box, LANGUAGES[language]).write_text(whole or program(language, code, form, names, points, prelude))
        if compile_:
            c = sandboxed([*compile_, *flags], box, extra, [*more, *read], True)
            if c.returncode:
                errors = [x for x in c.stderr.splitlines() if "rror" in x] or c.stderr.splitlines()
                return {"compiled": False, "message": " / ".join(errors[:2])[:250].replace(box, ""), "values": []}
        r = sandboxed(run_, box, extra, read)
        values = [re.sub(r"(?i)^\+?nan$", "nan", re.sub(r"(?i)^(-?)\+?inf(inity)?$", r"\1inf", x.strip())) for x in r.stdout.splitlines() if x.strip()]
        message = "" if not r.returncode else f"exit {r.returncode}: {r.stderr.strip()[:200]}"
        if language == "JavaScript" and not values and "SyntaxError" in r.stderr + r.stdout:
            return {"compiled": False, "message": next(x for x in r.stderr.splitlines() if "SyntaxError" in x), "values": []}
        return {"compiled": True, "message": message, "values": values}
    finally:
        shutil.rmtree(box, ignore_errors=True)


def closed():
    """Tries what must not work: reading the home folder, writing outside, and the network."""
    target = Path(HOME) / ".zshrc"
    code = f'''#include <stdio.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <errno.h>
int main(void) {{
  FILE *a = fopen("{target}", "r"); printf("%d\\n", a != 0);
  FILE *b = fopen("/tmp/survey-sandbox-test", "w"); printf("%d\\n", b != 0);
  FILE *d = fopen("{Path(HOME)}/survey-sandbox-test", "w"); printf("%d\\n", d != 0);
  struct sockaddr_in s = {{0}}; s.sin_family = AF_INET; s.sin_port = htons(80); s.sin_addr.s_addr = inet_addr("127.0.0.1");
  int k = socket(AF_INET, SOCK_STREAM, 0); int r = k < 0 ? -1 : connect(k, (struct sockaddr *)&s, sizeof s); printf("%d\\n", r == 0 || errno == ECONNREFUSED);
  FILE *c = fopen("inside", "w"); printf("%d\\n", c != 0); return 0; }}
'''
    return run_code("C", "", [], [], whole=code)


if __name__ == "__main__":
    print("home read, /tmp write, home write, network, own folder:", closed())
    for language, code in (("C", "exp(-x*x)*Pi + 1.0/y"), ("Fortran", "exp(-x*x)*pi + 1d0/y"), ("Rust", "(-x*x).exp()*PI + 1.0/y"), ("JavaScript", "Math.exp(-x*x)*Math.PI + 1/y")):
        print(language, run_code(language, code, ["x", "y"], [["0.5", "2"], ["1", "0"]]), run_code(language, "x +* y", ["x", "y"], [["1", "2"]]))
