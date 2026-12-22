/* <MAC_NAME>.app/Contents/MacOS/<INSTALL_SLUG>: starts the app's own Python on lyricards.pyw.
   The Python lives in Contents/MacOS (with its library in Contents/lib), so macOS treats it as part of
   the app: the Dock shows the app's name and icon. The app's files are in Contents/Resources; what it
   writes (songs, decks, models, settings) goes to ~/Library/Application Support/<DATA_FOLDER> (a permanent
   name, so nothing ever moves). APP_NAME and DATA_FOLDER come from app/appname.py: build/make_mac.sh passes
   them with -D (build/names.py). */
#include <libgen.h>
#include <limits.h>
#include <mach-o/dyld.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#ifndef APP_NAME
#error "build with -DAPP_NAME=... (build/make_mac.sh)"
#endif
#ifndef DATA_FOLDER
#error "build with -DDATA_FOLDER=... (build/make_mac.sh)"
#endif

int main(int argc, char **argv) {
    char exe[PATH_MAX], real[PATH_MAX], macos[PATH_MAX], res[PATH_MAX], py[PATH_MAX], script[PATH_MAX], sup[PATH_MAX], v[PATH_MAX];
    uint32_t size = sizeof(exe);
    if (_NSGetExecutablePath(exe, &size) != 0 || !realpath(exe, real)) return 1;
    strncpy(macos, dirname(real), sizeof(macos) - 1);
    macos[sizeof(macos) - 1] = 0;
    snprintf(res, sizeof(res), "%s/../Resources", macos);
    snprintf(py, sizeof(py), "%s/python3", macos);
    snprintf(script, sizeof(script), "%s/app/lyricards.pyw", res);
    const char *home = getenv("HOME");
    if (!home) return 1;
    snprintf(sup, sizeof(sup), "%s/Library/Application Support/%s", home, DATA_FOLDER);
    setenv("LYRICARDS_ROOT", res, 1);
    snprintf(v, sizeof(v), "%s/data", sup);   setenv("LYRICARDS_DATA", v, 1);
    snprintf(v, sizeof(v), "%s/models", sup); setenv("LYRICARDS_MODELS", v, 1);
    snprintf(v, sizeof(v), "%s/tools", sup);  setenv("LYRICARDS_USER_TOOLS", v, 1);
    /* compiled Python files go to the user's caches, so nothing is ever written inside the (signed) app */
    snprintf(v, sizeof(v), "%s/Library/Caches/%s/pycache", home, DATA_FOLDER); setenv("PYTHONPYCACHEPREFIX", v, 1);
    setenv("PYTHONNOUSERSITE", "1", 1);
    unsetenv("PYTHONHOME");
    unsetenv("PYTHONPATH");
    char *args[] = {py, "-s", script, NULL};
    execv(py, args);
    perror(APP_NAME ": couldn't start Python");
    return 1;
}
