/* PC radio for tests/studio_host.mjs: src/app/program.c built for the PC, behind a byte stream like a serial port.
 *
 *   stdin  = bytes the PC sends (what Studio writes), stdout = bytes the radio sends back.
 *   fd 3   = control, one line a command, one line an answer (the test's own channel, not the radio's):
 *              dump PATH   write the 2 MB external flash to PATH
 *              counts      nothing else
 *            Both answer "erases programs refused bad_programs sessions".
 *   argv   = [--flash FILE] [--seed]: load the external flash from FILE; with --seed also write the two logs
 *            (settings and VFOs) as chirp_host.c does. Then the settings are loaded from the flash.
 *
 * The fake hardware is chirp_host.c's (NOR flash that refuses what the real driver refuses, fake UART), included
 * as it is. Time is real: program.c's session ends after 3 s without a byte, counted in 50 ms waits. */
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include "chirp_host.c"

static volatile int g_sessions;

static void *poll_thread(void *arg)
{
	(void)arg;
	for (;;) {
		if (test_poll())
			g_sessions++;
		SLEEP_MS(10);
	}
	return NULL;
}

static void *stdin_thread(void *arg)
{
	uint8_t b[4096];
	ssize_t n;

	(void)arg;
	while ((n = read(0, b, sizeof b)) > 0)
		test_feed(b, (int)n);
	exit(0);                                      /* the test closed the line */
	return NULL;
}

static void counts(char *out, size_t max)
{
	snprintf(out, max, "%u %u %u %u %d", (unsigned)erases, (unsigned)programs, (unsigned)refused,
	         (unsigned)bad_program, g_sessions);
}

static void *control_thread(void *arg)
{
	char line[512], ans[128];
	FILE *in = fdopen(3, "r");
	FILE *out = fdopen(dup(3), "w");

	(void)arg;
	while (in && fgets(line, sizeof line, in)) {
		if (!strncmp(line, "dump ", 5)) {
			char *p = line + 5;
			p[strcspn(p, "\r\n")] = 0;
			FILE *f = fopen(p, "wb");
			if (f) {
				fwrite(flash, 1, sizeof flash, f);
				fclose(f);
			}
		}
		counts(ans, sizeof ans);
		fprintf(out, "%s\n", ans);
		fflush(out);
	}
	return NULL;
}

int main(int argc, char **argv)
{
	const char *path = NULL;
	int seed = 0;
	pthread_t t;

	memset(flash, 0xFF, sizeof flash);
	for (int i = 1; i < argc; i++) {
		if (!strcmp(argv[i], "--flash") && i + 1 < argc)
			path = argv[++i];
		else if (!strcmp(argv[i], "--seed"))
			seed = 1;
	}
	if (path) {
		FILE *f = fopen(path, "rb");
		if (!f || fread(flash, 1, sizeof flash, f) == 0) {
			fprintf(stderr, "studio_host: cannot read %s\n", path);
			return 2;
		}
		fclose(f);
	}
	if (seed && test_seed()) {
		fprintf(stderr, "studio_host: seeding failed\n");
		return 2;
	}
	if (!test_load()) {
		fprintf(stderr, "studio_host: settings logs not readable\n");
		return 2;
	}
	erases = programs = refused = bad_program = 0;
	pthread_create(&t, NULL, poll_thread, NULL);
	pthread_create(&t, NULL, stdin_thread, NULL);
	pthread_create(&t, NULL, control_thread, NULL);
	for (;;) {
		uint8_t b[4096];
		int n = test_take(b, sizeof b);

		if (n > 0) {
			for (int off = 0; off < n;) {
				ssize_t w = write(1, b + off, (size_t)(n - off));
				if (w <= 0)
					return 0;
				off += (int)w;
			}
		} else {
			SLEEP_MS(1);
		}
	}
}
