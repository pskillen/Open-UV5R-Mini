/* Open-UV5R-Mini: the FM RADIO module's two screens (the FM screen and all of RDS). They were in ui/screen_apps.c, in
 * the system, until the system image got full; now they are compiled into the FM RADIO module (src/module/modules.def),
 * with their shadows (what is on the screen, to draw only what changed) in the module's RAM. The system's jump-table
 * slots UI_FmDraw and UI_RdsDraw stay for the apps that were built against them and draw nothing. */
#include "ui/screen_apps.h"
#include "driver/st7735s.h"
#include "ui/helper.h"
#include "ui/theme.h"
#include "ui/status.h"

static unsigned text_len(const char *s)
{
	unsigned n = 0;
	while (s && s[n])
		n++;
	return n;
}

static void title_bar(const char *title, const char *right)
{
	UI_TitleBar(title, right);
}

static int differ(const char *a, const char *b)
{
	while (*a && *a == *b)
		a++, b++;
	return *a != *b;
}

/* ------------------------------------------------------------------------------------------- FM radio */
static UiFm_t  s_fm_shown;
static UiRds_t s_rds_shown;

void FMSCR_RdsDraw(const UiRds_t *r, bool full)
{
	if (full) {
		ST7735S_FillRect(0, 0, LCD_WIDTH, LCD_HEIGHT, COLOR_BG);
		title_bar("RDS", r->right);
	} else if (differ(r->right, s_rds_shown.right))
		title_bar("RDS", r->right);
	for (int i = 0; i < UI_RDS_LINES; i++)
		if (full || differ(r->line[i], s_rds_shown.line[i]))
			UI_PrintPadded(r->line[i], 2, (uint8_t)(13 + 9 * i), i >= 8 && i <= 10 ? COLOR_INFO : COLOR_TEXT,
			               COLOR_BG, 21);
	s_rds_shown = *r;
}

void FMSCR_FmDraw(const UiFm_t *f, bool full)
{
	const UiFm_t *o = &s_fm_shown;

	if (full) {
		ST7735S_FillRect(0, 0, LCD_WIDTH, LCD_HEIGHT, COLOR_BG);
		ST7735S_FillRect(0, 112, LCD_WIDTH, 1, COLOR_BAR);
	}
	if (full || f->stereo != o->stereo)
		title_bar("FM RADIO", f->stereo ? "STEREO" : "MONO");
	if (full || differ(f->freq, o->freq)) {
		unsigned n = text_len(f->freq);
		ST7735S_FillRect(0, 16, LCD_WIDTH, 24, COLOR_BG);
		UI_PrintString(f->freq, (uint8_t)(n * 18u < 100u ? (100u - n * 18u) / 2u : 0u), 16, COLOR_TEXT, COLOR_BG, 3);
		UI_PrintString("MHZ", 104, 30, COLOR_DIM, COLOR_BG, 1);
	}
	if (full || f->level != o->level) {
		uint8_t w = (uint8_t)(f->level > 100 ? 120 : f->level * 120u / 100u);
		ST7735S_FillRect(4, 46, 120, 8, COLOR_FAINT);
		if (w)
			ST7735S_FillRect(4, 46, w, 8, COLOR_RX);
	}
	if (full || f->vol != o->vol) {
		char b[8] = "VOL ";
		b[4] = (char)('0' + f->vol / 10u);
		b[5] = (char)('0' + f->vol % 10u);
		b[6] = 0;
		UI_PrintPadded(b, 4, 60, COLOR_INFO, COLOR_BG, 8);
	}
	for (int i = 0; i < 3; i++)
		if (full || differ(f->diag[i], o->diag[i]))
			UI_PrintPadded(f->diag[i], 2, (uint8_t)(74 + 11 * i), COLOR_DIM, COLOR_BG, 21);
	if (!f->diag[0][0] && !f->diag[1][0] && !f->diag[2][0]) {   /* RDS where the diagnostics would be */
		if (full || differ(f->ps, o->ps)) {
			unsigned n = text_len(f->ps);
			while (n && f->ps[n - 1u] == ' ')   /* centred on the name, not its padding */
				n--;
			ST7735S_FillRect(0, 72, LCD_WIDTH, 18, COLOR_BG);
			UI_PrintString(f->ps, (uint8_t)(n * 12u < LCD_WIDTH ? (LCD_WIDTH - n * 12u) / 2u : 0u), 74, COLOR_TEXT,
			               COLOR_BG, 2);
		}
		if (full || differ(f->rt, o->rt))
			UI_PrintPadded(f->rt, 2, 96, COLOR_INFO, COLOR_BG, 21);
	}
	if (full || differ(f->bottom, o->bottom) || f->bottom_warn != o->bottom_warn)
		UI_PrintPadded(f->bottom, 2, 116, f->bottom_warn ? COLOR_WARN : COLOR_DIM, COLOR_BG, 21);
	s_fm_shown = *f;
}
