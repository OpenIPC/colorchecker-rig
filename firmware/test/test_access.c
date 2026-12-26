/* Host test for firmware/main/access.c. No ESP-IDF needed:
 *
 *   cc -std=c11 -Wall -Wextra -Werror -I firmware/main \
 *      firmware/main/access.c firmware/test/test_access.c -o /tmp/test_access && /tmp/test_access
 */
#include <stdio.h>
#include <string.h>

#include "access.h"

static int failures;

static void expect(const char *what, access_t got, access_t want)
{
    if (got != want) {
        printf("FAIL %s: got %d, want %d\n", what, (int)got, (int)want);
        failures++;
    }
}

int main(void)
{
    /* No token configured: anything that is not a browser may proceed. */
    expect("no token, no header", access_check(false, "", NULL), ACCESS_OK);
    expect("no token (NULL), no header", access_check(false, NULL, NULL), ACCESS_OK);
    expect("no token, stray header", access_check(false, "", "whatever"), ACCESS_OK);

    /* A browser is refused whatever else it sends. */
    expect("origin, no token", access_check(true, "", NULL), ACCESS_CROSS_SITE);
    expect("origin, right token", access_check(true, "s3cret", "s3cret"), ACCESS_CROSS_SITE);

    /* Token configured. */
    expect("right token", access_check(false, "s3cret", "s3cret"), ACCESS_OK);
    expect("missing header", access_check(false, "s3cret", NULL), ACCESS_BAD_TOKEN);
    expect("empty header", access_check(false, "s3cret", ""), ACCESS_BAD_TOKEN);
    expect("wrong token", access_check(false, "s3cret", "s3creT"), ACCESS_BAD_TOKEN);
    expect("prefix of the token", access_check(false, "s3cret", "s3cre"), ACCESS_BAD_TOKEN);
    expect("token plus more", access_check(false, "s3cret", "s3cretX"), ACCESS_BAD_TOKEN);
    expect("case matters", access_check(false, "s3cret", "S3CRET"), ACCESS_BAD_TOKEN);

    /* The longest token the firmware can read from a request. */
    char longest[ACCESS_TOKEN_MAX + 1];
    memset(longest, 'a', ACCESS_TOKEN_MAX);
    longest[ACCESS_TOKEN_MAX] = '\0';
    expect("longest token", access_check(false, longest, longest), ACCESS_OK);
    longest[ACCESS_TOKEN_MAX - 1] = 'b';
    char other[ACCESS_TOKEN_MAX + 1];
    memset(other, 'a', ACCESS_TOKEN_MAX);
    other[ACCESS_TOKEN_MAX] = '\0';
    expect("longest token, last byte differs", access_check(false, longest, other), ACCESS_BAD_TOKEN);

    if (failures) return 1;
    puts("access: all checks passed");
    return 0;
}
