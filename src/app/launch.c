/* Open-UV5R-Mini: one app opens another. See app/launch.h.
 *
 * Apps are known by their id here, not by their AppDef_t: an app of the external flash has a stand-in until it is
 * copied in (module/loader.h), so the pointer changes on the way. */
#include "app/launch.h"
#include "module/loader.h"

enum { NONE, ASKED, GOING, THERE };

static struct {
	uint8_t state, to, from, cur, len;
	uint8_t msg[LAUNCH_MSG_MAX];
} s;

static bool same(const char *a, const char *b)
{
	while (*a && *a == *b)
		a++, b++;
	return *a == *b;
}

bool LAUNCH_To(const char *name, const void *msg, uint8_t len)
{
	ModRow_t r;

	if (!name || len > LAUNCH_MSG_MAX || (len && !msg))
		return false;
	for (int i = 0; MODULES_Row(i, &r); i++) {
		if (!same(r.name, name))
			continue;
		s.to = r.id;
		s.from = s.cur;
		s.len = len;
		for (unsigned k = 0; k < len; k++)
			s.msg[k] = ((const uint8_t *)msg)[k];
		s.state = ASKED;
		return true;
	}
	return false;
}

void LAUNCH_Shortcut(uint8_t id, uint8_t n)
{
	s.to = id;
	s.from = 0xFF;                       /* no app's id: an empty name */
	s.msg[0] = n;
	s.len = 1;
	s.state = GOING;
}

const AppDef_t *LAUNCH_Next(void)
{
	const AppDef_t *a;

	if (s.state != ASKED)
		return 0;
	a = MODULES_Find(s.to);
	s.state = a ? GOING : NONE;
	return a;
}

void LAUNCH_Opening(const AppDef_t *a)
{
	s.cur = MODULES_Id(a);
	s.state = s.state == GOING && s.cur == s.to ? THERE : NONE;
}

int LAUNCH_Read(void *buf, uint8_t max, char *from)
{
	ModRow_t r;

	if (s.state != THERE)
		return -1;
	s.state = NONE;
	for (unsigned k = 0; buf && k < s.len && k < max; k++)
		((uint8_t *)buf)[k] = s.msg[k];
	if (from) {
		unsigned n = 0;

		for (int i = 0; MODULES_Row(i, &r); i++) {
			if (r.id != s.from)
				continue;
			for (; n < LAUNCH_NAME_LEN - 1u && r.name[n]; n++)
				from[n] = r.name[n];
			break;
		}
		from[n] = 0;
	}
	return s.len;
}
