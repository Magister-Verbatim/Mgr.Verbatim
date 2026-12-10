#include <limits.h>
#include <mach-o/dyld.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

int main(int argc, char **argv) {
    char executable[PATH_MAX], location[PATH_MAX], python[PATH_MAX];
    uint32_t size = sizeof executable;
    if (_NSGetExecutablePath(executable, &size) != 0 || !realpath(executable, location))
        return EXIT_FAILURE;
    *strrchr(location, '/') = '\0';
    if (chdir(location) != 0 || chdir("../Resources") != 0 || !getcwd(location, sizeof location))
        return EXIT_FAILURE;
    if (snprintf(python, sizeof python, "%s/python/bin/python3.12", location) >= sizeof python)
        return EXIT_FAILURE;

    unsetenv("PYTHONHOME");
    unsetenv("PYTHONPATH");
    setenv("PYTHONNOUSERSITE", "1", 1);
    setenv("PYTHONDONTWRITEBYTECODE", "1", 1);
    char *command[argc + 4];
    command[0] = python;
    command[1] = "-s";
    command[2] = "app_main.py";
    for (int i = 1; i < argc; ++i)
        command[i + 2] = argv[i];
    command[argc + 2] = NULL;
    execv(python, command);
    perror("Magister Verbatim");
    return EXIT_FAILURE;
}
