#pragma once
#include <stdbool.h>

/*
 * Who may change the node (OTA, register writes, reboot, sleep).
 *
 * This file and access.c use nothing but the C library, so the decision can
 * be compiled and tested on any machine: see firmware/test/test_access.c.
 */

typedef enum {
    ACCESS_OK,
    ACCESS_CROSS_SITE,   /* the request came from a web page in a browser */
    ACCESS_BAD_TOKEN,    /* a token is configured and the request's is missing or wrong */
} access_t;

/* The longest token the firmware reads from a request, terminator excluded. */
#define ACCESS_TOKEN_MAX 127

/*
 * has_origin  the request carries an Origin header. Browsers add one to any
 *             POST a page makes to another site, even when the page cannot
 *             read the answer; the host tools and curl never send one.
 * configured  the token the node was built with; "" or NULL means none.
 * presented   the request's X-CC-Token value; NULL if the header is absent
 *             or longer than ACCESS_TOKEN_MAX.
 */
access_t access_check(bool has_origin, const char *configured, const char *presented);
