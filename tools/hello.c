/* Trivial native executable, shipped as libhello.so to test launching bundled programs. */
#include <stdio.h>
#include <unistd.h>

int main(int argc, char **argv) {
    printf("hello from bundled exe, pid %d, arg %s\n", (int)getpid(), argc > 1 ? argv[1] : "-");
    return 0;
}
