/* What textcore.c links against and rx_arm does not use (tests/trim_wire_host.c). No headers: the definitions need
 * not match the real prototypes to link. */
#include <stdint.h>

char gVfo[512];                    /* larger than Vfo_t */
uint32_t gAppsUptimeMs;
uint16_t gAppTickMs;
char gRadioName[64];
void APP_Notify() {}
void APP_OwnSide() {}
void APPS_FormatMhz() {}
void APPS_PutInt() {}
void RADIO_Apply() {}
void RADIO_Beep() {}
void RADIO_EndTx() {}
void RADIO_StartTx() {}
void RADIO_State() {}
void RADIO_TxRefusal() {}
void RADIO_TxTone() {}
void RADIO_TxToneOff() {}
void RADIO_TxToneSilence() {}
void ST7735S_FillRect() {}
void SYSTEM_DelayMs() {}
uint32_t SYSTEM_Raw() { return 0; }
void SYSTEM_WatchdogClear() {}
void TEXT_End() {}
void TEXT_Key() {}
void TEXT_Line() {}
void TEXT_ModeName() {}
void TEXT_Start() {}
void UI_PrintPadded() {}
void UI_TitleBar() {}
