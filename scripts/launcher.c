/* Native macOS Mach-O launcher embedding Python in-process so macOS TCC
 * attributes kTCCServiceMicrophone directly to Vocal Studio.app.
 */
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <libgen.h>
#include <limits.h>
#include <mach-o/dyld.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

int main(int argc, char *argv[]) {
    char exe_raw[PATH_MAX];
    uint32_t sz = sizeof(exe_raw);
    if (_NSGetExecutablePath(exe_raw, &sz) != 0) {
        fprintf(stderr, "Failed to resolve executable path\n");
        return 1;
    }
    char exe_real[PATH_MAX];
    if (!realpath(exe_raw, exe_real)) {
        strncpy(exe_real, exe_raw, sizeof(exe_real) - 1);
        exe_real[sizeof(exe_real) - 1] = '\0';
    }

    /* .../vocal-studio-dashboard/Vocal Studio.app/Contents/MacOS/VocalStudio
     * -> go up 4 levels to vocal-studio-dashboard
     */
    char app_dir[PATH_MAX];
    strncpy(app_dir, exe_real, sizeof(app_dir) - 1);
    app_dir[sizeof(app_dir) - 1] = '\0';
    for (int i = 0; i < 4; i++) {
        char *d = dirname(app_dir);
        memmove(app_dir, d, strlen(d) + 1);
    }

    /* Ensure Homebrew & system tools (ffmpeg, node) are in PATH */
    const char *old_path = getenv("PATH");
    char new_path[4096];
    snprintf(new_path, sizeof(new_path),
             "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:%s",
             old_path ? old_path : "");
    setenv("PATH", new_path, 1);

    char backend_dir[PATH_MAX];
    char venv_py[PATH_MAX];
    char script_path[PATH_MAX];
    snprintf(backend_dir, sizeof(backend_dir), "%s/backend", app_dir);
    snprintf(venv_py, sizeof(venv_py), "%s/backend/.venv/bin/python", app_dir);
    snprintf(script_path, sizeof(script_path), "%s/backend/native_app.py", app_dir);

    if (chdir(backend_dir) != 0) {
        fprintf(stderr, "Cannot chdir to %s\n", backend_dir);
        return 1;
    }

    PyConfig config;
    PyConfig_InitPythonConfig(&config);
    PyStatus status;

    status = PyConfig_SetBytesString(&config, &config.executable, venv_py);
    if (PyStatus_Exception(status)) goto fail;

    char *py_argv[] = { venv_py, script_path };
    status = PyConfig_SetBytesArgv(&config, 2, py_argv);
    if (PyStatus_Exception(status)) goto fail;

    status = Py_InitializeFromConfig(&config);
    if (PyStatus_Exception(status)) goto fail;
    PyConfig_Clear(&config);

    return Py_RunMain();

fail:
    PyConfig_Clear(&config);
    Py_ExitStatusException(status);
    return 1;
}
