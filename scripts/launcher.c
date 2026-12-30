/* Native macOS Mach-O launcher embedding Python in-process so macOS TCC
 * attributes kTCCServiceMicrophone directly to Vocal Studio.app.
 * Works whether Vocal Studio.app stays in the project folder OR is dragged to /Applications.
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

#ifndef DEFAULT_PROJECT_DIR
#define DEFAULT_PROJECT_DIR ""
#endif

static int has_backend(const char *dir) {
    if (!dir || dir[0] == '\0') return 0;
    char probe[PATH_MAX];
    snprintf(probe, sizeof(probe), "%s/backend/native_app.py", dir);
    return access(probe, R_OK) == 0;
}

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

    /* Try sibling folder first (up 4 levels from .../Vocal Studio.app/Contents/MacOS/VocalStudio) */
    char app_dir[PATH_MAX];
    strncpy(app_dir, exe_real, sizeof(app_dir) - 1);
    app_dir[sizeof(app_dir) - 1] = '\0';
    for (int i = 0; i < 4; i++) {
        char *d = dirname(app_dir);
        memmove(app_dir, d, strlen(d) + 1);
    }

    /* Fallback 1: compile-time project path (when dragged to /Applications or Desktop) */
    if (!has_backend(app_dir) && has_backend(DEFAULT_PROJECT_DIR)) {
        strncpy(app_dir, DEFAULT_PROJECT_DIR, sizeof(app_dir) - 1);
        app_dir[sizeof(app_dir) - 1] = '\0';
    }

    /* Fallback 2: ~/Desktop/vocal-studio-dashboard */
    if (!has_backend(app_dir)) {
        const char *home = getenv("HOME");
        if (home) {
            char desk[PATH_MAX];
            snprintf(desk, sizeof(desk), "%s/Desktop/vocal-studio-dashboard", home);
            if (has_backend(desk)) {
                strncpy(app_dir, desk, sizeof(app_dir) - 1);
                app_dir[sizeof(app_dir) - 1] = '\0';
            }
        }
    }

    if (!has_backend(app_dir)) {
        fprintf(stderr, "Cannot locate vocal-studio-dashboard/backend directory\n");
        return 1;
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
    config.parse_argv = 0;
    PyStatus status;

    status = PyConfig_SetBytesString(&config, &config.executable, venv_py);
    if (PyStatus_Exception(status)) goto fail;

    status = PyConfig_SetBytesString(&config, &config.run_filename, script_path);
    if (PyStatus_Exception(status)) goto fail;

    char *py_argv[] = { script_path };
    status = PyConfig_SetBytesArgv(&config, 1, py_argv);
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
