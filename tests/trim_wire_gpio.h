/* PC-test stand-in for driver/gpio.h that tests/trim_wire_host.c implements: the pins drive a model of the BK4819's bus. */
#ifndef DRIVER_GPIO_H
#define DRIVER_GPIO_H
#include <stdbool.h>
#include <stdint.h>
void GPIO_SetBit(uint8_t pin);
void GPIO_ClearBit(uint8_t pin);
bool GPIO_CheckBit(uint8_t pin);
void GPIO_Write(uint8_t pin, bool on);
void GPIO_SetInput(uint8_t pin);
void GPIO_SetOutput(uint8_t pin);
void GPIO_SetPullUp(uint8_t pin, bool on);
void GPIO_ConfigOutput(uint8_t pin, bool initial);
void GPIO_ConfigInput(uint8_t pin, bool pull_up);
#endif
