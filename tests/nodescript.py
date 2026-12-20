# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Run a test's Node script from a file instead of `node -e` (GitHub #280).

Windows' command line holds at most 32,767 characters and many tests' scripts are longer, so `node -e <script>` fails
there with WinError 206. run() takes the same command as subprocess.run would ([node, flags..., '-e', script, args...])
and the same keywords, writes the script to a temporary file and runs `node flags... file args...`, so the command line
stays short on every system. The script runs exactly as `node -e` runs it:

- a CommonJS script runs in the global scope through vm.runInThisContext, as `node -e` does (top-level declarations
  are globals, `require` resolves from the current folder, __filename is '[eval]');
- an ES module (--input-type=module) is written to a .mjs file, in cwd when one is given (where `node -e` resolves
  relative imports and 'three' and the like from), else in the temp folder;
- process.argv is the same as under `node -e`: the file's own name is taken out, so argv[1] is the first argument.

Node's output is UTF-8, so text=True decodes it as UTF-8 rather than the system's code page (cp1252 on Windows), unless
the caller gives an encoding of its own."""
import json
import os
import subprocess
import tempfile

# The CommonJS loader: what `node -e` sets up (lib/internal/process/execution.js, evalScript), then the script.
_LOADER = r'''process.argv.splice(1, 1);
{
  const Module = require('module'), path = require('path');
  const name = path.join(process.cwd(), '[eval]'), m = new Module('[eval]');
  m.filename = name;
  m.paths = Module._nodeModulePaths(process.cwd());
  globalThis.module = m;
  globalThis.exports = m.exports;
  globalThis.require = Module.createRequire(name);
  globalThis.__filename = '[eval]';
  globalThis.__dirname = '.';
}
{
  const vm = require('vm'), warn = process.emitWarning;    // import() in the script, as under `node -e`: Node's own
  process.emitWarning = function (w, ...more) {                 // loader, without its "experimental" warning
    return /USE_MAIN_CONTEXT_DEFAULT_LOADER/.test(String(w && w.message || w)) ? undefined : warn.call(this, w, ...more);
  };
  vm.runInThisContext(%s, {filename: '[eval]', displayErrors: true, importModuleDynamically:
    vm.constants && vm.constants.USE_MAIN_CONTEXT_DEFAULT_LOADER || (s => import(s))});
}
'''


def split(cmd):
    """[node, flags..., '-e', script, args...] -> (node, flags, script, args, module)."""
    cmd = [str(c) for c in cmd]
    i = cmd.index('-e')
    flags = [f for f in cmd[1:i] if f != '--input-type=module']
    return cmd[0], flags, cmd[i + 1], cmd[i + 2:], '--input-type=module' in cmd[1:i]


def run(cmd, **kw):
    """subprocess.run(cmd, **kw) for a `node -e` command, with the script in a file (see the module's words)."""
    node, flags, script, args, module = split(cmd)
    if (kw.get('text') or kw.get('universal_newlines')) and not kw.get('encoding'):
        kw['encoding'] = 'utf-8'
    if module:
        source = 'process.argv.splice(1, 1);\n' + script
    else:
        source = _LOADER % json.dumps(script)
    fd, path = tempfile.mkstemp(prefix='sg-node-', suffix='.mjs' if module else '.cjs',
                                dir=(kw.get('cwd') or None) if module else None)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as f:
            f.write(source)
        return subprocess.run([node] + flags + [path] + args, **kw)
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass
