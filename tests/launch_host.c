/* PC test of one app opening another (tests/launch_host.py: app/launch.c with a made-up app list).
 *
 * What it asserts: an app asks by name, the system is handed that app once, the opened app reads the message and the
 * sender's name once, and a message never reaches an app it was not for. */
#include <stdio.h>
#include <string.h>
#include "app/launch.h"
#include "module/loader.h"

static const AppDef_t DEF[3];
static const char *const NAME[3] = { "SCANNER", "LOGBOOK", "A SIXTEEN LETTER" };
static int s_gone = -1;                 /* an app removed between the asking and the opening */

const AppDef_t *MODULES_Find(uint8_t id) { return id >= 1 && id <= 3 && id - 1 != s_gone ? &DEF[id - 1] : 0; }
uint8_t MODULES_Id(const AppDef_t *a) { return (uint8_t)(a - DEF + 1); }
bool MODULES_Row(int i, ModRow_t *r)
{
	if (i < 0 || i >= 3)
		return false;
	r->name = NAME[i];
	r->id = (uint8_t)(i + 1);
	return true;
}

static int fails;
static void ok(bool cond, const char *what)
{
	printf("%s %s\n", cond ? "ok  " : "FAIL", what);
	if (!cond)
		fails++;
}

int main(void)
{
	uint8_t buf[LAUNCH_MSG_MAX], big[LAUNCH_MSG_MAX + 1] = { 0 };
	char from[LAUNCH_NAME_LEN];

	LAUNCH_Opening(&DEF[0]);
	ok(LAUNCH_Read(buf, sizeof buf, from) == -1, "an app opened by hand has no message");
	ok(LAUNCH_Next() == 0, "nothing was asked for");
	ok(!LAUNCH_To("NOT THERE", 0, 0), "an app that is not installed is refused");
	ok(!LAUNCH_To("LOGBOOK", big, sizeof big), "a message too long is refused");
	ok(!LAUNCH_To("LOGBOOK", 0, 3), "a length with no message is refused");

	ok(LAUNCH_To("LOGBOOK", "146520", 6), "SCANNER asks for LOGBOOK");
	ok(LAUNCH_Read(buf, sizeof buf, from) == -1, "the sender cannot read its own message");
	ok(LAUNCH_Next() == &DEF[1], "the system is handed LOGBOOK");
	ok(LAUNCH_Next() == 0, "once");
	LAUNCH_Opening(&DEF[1]);
	memset(buf, 0, sizeof buf);
	ok(LAUNCH_Read(buf, sizeof buf, from) == 6 && !memcmp(buf, "146520", 6), "LOGBOOK reads the message");
	ok(!strcmp(from, "SCANNER"), "and who sent it");
	ok(LAUNCH_Read(buf, sizeof buf, from) == -1, "once");

	ok(LAUNCH_To("A SIXTEEN LETTER", 0, 0), "no message is allowed, and a name of 16 letters");
	LAUNCH_Next();
	LAUNCH_Opening(&DEF[2]);
	ok(LAUNCH_Read(0, 0, 0) == 0, "opened by an app: length 0, not -1");

	LAUNCH_To("LOGBOOK", "x", 1);
	LAUNCH_Next();
	LAUNCH_Opening(&DEF[0]);
	ok(LAUNCH_Read(buf, sizeof buf, from) == -1, "another app opened instead does not get it");
	LAUNCH_Opening(&DEF[1]);
	ok(LAUNCH_Read(buf, sizeof buf, from) == -1, "nor does the target, later");

	LAUNCH_To("LOGBOOK", "x", 1);
	s_gone = 1;
	ok(LAUNCH_Next() == 0, "the target removed meanwhile: nothing opens");

	printf(fails ? "FAIL: %d\n" : "all ok\n", fails);
	return fails ? 1 : 0;
}
