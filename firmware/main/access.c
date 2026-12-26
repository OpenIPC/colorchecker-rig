#include "access.h"

#include <stddef.h>
#include <string.h>

access_t access_check(bool has_origin, const char *configured, const char *presented)
{
    if (has_origin) return ACCESS_CROSS_SITE;
    if (configured == NULL || configured[0] == '\0') return ACCESS_OK;
    if (presented == NULL) return ACCESS_BAD_TOKEN;

    size_t want = strlen(configured), got = strlen(presented);
    /* Look at every byte of the configured token whatever the outcome, so
     * the time taken does not tell how much of a guess was right. */
    unsigned char diff = want != got;
    for (size_t i = 0; i < want; i++)
        diff |= (unsigned char)configured[i] ^ (unsigned char)(i < got ? presented[i] : 0);
    return diff ? ACCESS_BAD_TOKEN : ACCESS_OK;
}
