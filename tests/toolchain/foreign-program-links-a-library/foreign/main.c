/*
    Calls the function of the Huros library, and tells whether SIGPIPE had its default
    disposition when main began and still had this program's own after the call.
*/
#include <signal.h>
#include <stdint.h>
#include <stdio.h>

int32_t counting_difference(int32_t first, int32_t second);

static void handle(int number)
{
    (void)number;
}

int main(void)
{
    /* signal returns the disposition that it replaces. */
    int began_with_default = signal(SIGPIPE, handle) == SIG_DFL;
    int32_t difference = counting_difference(5, 7);
    int kept_own = signal(SIGPIPE, SIG_DFL) == handle;

    printf("difference %d\n", (int)difference);
    printf("disposition when main began: %s\n", began_with_default ? "default" : "changed");
    printf("disposition after the call: %s\n", kept_own ? "kept" : "changed");
    return 0;
}
