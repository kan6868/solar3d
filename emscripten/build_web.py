#!/usr/bin/env python3
"""
Builds plugin.s3d for Solar2D HTML5 (emscripten).

Solar2D's HTML5 engine cannot load native plugins at run time: require() finds a C plugin only when the engine's
wasm exports its luaopen_ function (platform/emscripten/Rtt_EmscriptenCPluginLoader.cpp). So the plugin is built
as a static library and linked into the engine's webtemplate.zip by the Solar2D source tree's
platform/emscripten/build_web.py (its --plugin option).

    python emscripten/build_web.py --corona D:/corona_s2d --emsdk C:/emsdk                  # -> emscripten/build/<config>/libplugin_s3d.a
    python emscripten/build_web.py --corona D:/corona_s2d --emsdk C:/emsdk --template       # + webtemplate.zip with the plugin
    python emscripten/build_web.py --corona D:/corona_s2d --emsdk C:/emsdk --install D:/Solar2D_normal
    python emscripten/build_web.py --corona D:/corona_s2d --emsdk C:/emsdk --app demo --out web/index.html

Several plugins in one engine: build each library, then pass every one to the engine's script with --plugin
(or use --with path/libplugin_x.a here, repeatable).

Options: --config Release|Debug, --jobs N, --verbose, --clean. Without --corona, SOLAR2D_ROOT is used. Without
--emsdk, emcc must be on PATH or EMSDK must be set (same rules as the engine's script, which this one reuses).

s3d.c is compiled as on Android without the NDK (S3D_OWN_GLES2): the gl* functions come from emscripten's WebGL
library, the Corona* functions from the engine (librtt/Corona/CoronaGraphics.cpp), Lua from the engine's liblua.
"""

import argparse
import concurrent.futures
import importlib.util
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, ".."))
SRC = os.path.join(ROOT, "src")
CGLM = os.path.join(ROOT, "third_party", "cglm", "include")
BUILD = os.path.join(HERE, "build")
LIB_NAME = "libplugin_s3d.a"
SOURCES = ["s3d.c"]


def log(msg):
    print("[s3d-web] " + msg, flush=True)


def fail(msg):
    print("[s3d-web] ERROR: " + msg, file=sys.stderr, flush=True)
    sys.exit(1)


def load_engine_script(corona):
    """The Solar2D tree's platform/emscripten/build_web.py, imported for its emsdk setup."""
    path = os.path.join(corona, "platform", "emscripten", "build_web.py")
    if not os.path.isfile(path):
        fail("no platform/emscripten/build_web.py in %s (pass --corona <Solar2D source folder>)" % corona)
    with open(path, encoding="utf-8") as f:
        if "--plugin" not in f.read():
            fail("%s has no --plugin option (update it from the box2dv3 project)" % path)
    spec = importlib.util.spec_from_file_location("solar2d_build_web", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod, path


def needs_build(obj, dep):
    if not os.path.isfile(obj) or not os.path.isfile(dep):
        return True
    t = os.path.getmtime(obj)
    text = open(dep, encoding="utf-8", errors="replace").read().replace("\\\r\n", " ").replace("\\\n", " ")
    m = re.search(r"\.o:\s", text)
    for f in re.split(r"(?<!\\)\s+", text[m.end():] if m else text):
        f = f.replace("\\ ", " ").strip()
        if f and os.path.isfile(f) and os.path.getmtime(f) > t:
            return True
    return False


def build_library(engine, corona, emsdk, config, jobs, verbose):
    env, emcc, empp, emar = engine.setup_emsdk(emsdk)
    out_dir = os.path.join(BUILD, config)
    obj_dir = os.path.join(out_dir, "obj")
    os.makedirs(obj_dir, exist_ok=True)

    lua_inc = os.path.join(corona, "external", "lua-5.1.3", "src")
    for d, f in ((lua_inc, "lua.h"), (CGLM, os.path.join("cglm", "cglm.h"))):
        if not os.path.isfile(os.path.join(d, f)):
            fail("missing %s in %s" % (f, d))

    flags = ["-O0", "-g"] if config == "Debug" else ["-O2", "-DNDEBUG"]
    # gnu17: POSIX declarations visible; S3D_OWN_GLES2: the plugin's own GLES2 prototypes (no GLES2/gl2.h needed)
    flags += ["-std=gnu17", "-DS3D_OWN_GLES2", "-I" + SRC, "-I" + CGLM, "-I" + lua_inc]

    tasks, objs = [], []
    for name in SOURCES:
        src = os.path.join(SRC, name)
        if not os.path.isfile(src):
            fail("missing " + src)
        base = os.path.splitext(name)[0]
        obj, dep = os.path.join(obj_dir, base + ".o"), os.path.join(obj_dir, base + ".d")
        objs.append(obj)
        if needs_build(obj, dep):
            tasks.append((src, [emcc] + flags + ["-MMD", "-MF", dep, "-c", src, "-o", obj]))

    if tasks:
        log("compiling %d file(s)" % len(tasks))
        errors = []

        def compile_one(task):
            src, cmd = task
            if verbose:
                log(" ".join(cmd))
            r = subprocess.run(cmd, env=env, capture_output=True, text=True)
            if r.returncode != 0:
                errors.append((src, r.stdout + r.stderr))
            elif r.stderr.strip():
                sys.stderr.write(r.stderr)

        with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
            list(pool.map(compile_one, tasks))
        if errors:
            for src, text in errors[:10]:
                sys.stderr.write("\n=== %s\n%s" % (src, text))
            fail("%d file(s) failed to compile" % len(errors))

    lib = os.path.join(out_dir, LIB_NAME)
    if tasks or not os.path.isfile(lib):
        if os.path.isfile(lib):
            os.remove(lib)
        r = subprocess.run([emar, "rcs", lib] + objs, env=env, capture_output=True, text=True)
        if r.returncode != 0:
            fail("emar failed:\n" + r.stdout + r.stderr)
    log("-> " + lib)
    return lib


def main():
    p = argparse.ArgumentParser(description="Build plugin.s3d for Solar2D HTML5 (emscripten).")
    p.add_argument("--corona", default=os.environ.get("SOLAR2D_ROOT"), help="Solar2D source folder (default: SOLAR2D_ROOT)")
    p.add_argument("--emsdk", help="emsdk folder (default: emcc on PATH or EMSDK)")
    p.add_argument("--config", default="Release", choices=["Release", "Debug"])
    p.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2)))
    p.add_argument("--template", action="store_true", help="also build the engine's webtemplate.zip with the plugin")
    p.add_argument("--install", metavar="SIMULATOR_DIR", help="build webtemplate.zip and copy it into this Simulator")
    p.add_argument("--app", metavar="PROJECT_DIR", help="build one project directly with the plugin (for testing)")
    p.add_argument("--out", default="app/index.html", help="output .html for --app")
    p.add_argument("--with", dest="others", action="append", default=[], metavar="LIB.a",
                   help="another plugin library to link into the same engine (repeatable)")
    p.add_argument("--sdl", type=int, default=2, choices=[2, 3], help="passed to the engine's script")
    p.add_argument("--clean", action="store_true")
    p.add_argument("--verbose", action="store_true")
    a = p.parse_args()

    if a.clean:
        shutil.rmtree(BUILD, ignore_errors=True)
        log("removed " + BUILD)
        return
    if not a.corona:
        fail("pass --corona <Solar2D source folder> or set SOLAR2D_ROOT")
    corona = os.path.abspath(a.corona)
    engine, engine_script = load_engine_script(corona)
    lib = build_library(engine, corona, a.emsdk, a.config, a.jobs, a.verbose)

    if a.template or a.install or a.app:
        cmd = [sys.executable, engine_script, "--config", a.config, "--jobs", str(a.jobs), "--sdl", str(a.sdl),
               "--plugin", lib]
        for other in a.others:
            cmd += ["--plugin", os.path.abspath(other)]
        if a.emsdk:
            cmd += ["--emsdk", a.emsdk]
        if a.verbose:
            cmd.append("--verbose")
        if a.app:
            cmd += ["--app", os.path.abspath(a.app), "--out", os.path.abspath(a.out)]
        elif a.install:
            cmd += ["--install", a.install]
        log("engine: " + " ".join('"%s"' % c if " " in c else c for c in cmd[1:]))
        r = subprocess.run(cmd)
        if r.returncode != 0:
            fail("the engine build failed")


if __name__ == "__main__":
    main()
