// Re-exec Wine under a Mac app bundle identity for selected Windows executables.
// Only argv[0] changes; HOST, BASE and WIN_EXES are quoted macros set by host.py.
#include <stdio.h>
#include <string.h>
#include <strings.h>
#include <unistd.h>

static const char *const names[] = { WIN_EXES };

static int wanted(int argc, char **argv)
{
    if (argc < 2) return 0;
    const char *name = argv[1];
    for (const char *p = name; *p; ++p)
        if (*p == '/' || *p == '\\') name = p + 1;
    for (size_t i = 0; i < sizeof names / sizeof *names; ++i)
        if (!strcasecmp(name, names[i])) return 1;
    return 0;
}

int main(int argc, char **argv)
{
    if (argc < 1) return 1;
    if (wanted(argc, argv)) {
        argv[0] = HOST;
        execv(HOST, argv);
        perror("Host bundle unavailable, using the original loader");
    }
    argv[0] = BASE;
    execv(BASE, argv);
    perror("Wine loader");
    return 127;
}
