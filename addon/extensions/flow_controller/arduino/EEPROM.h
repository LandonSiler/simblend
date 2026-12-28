// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "Arduino.h"
// Keeps its bytes until the program starts over
class EEPROMClass {
public:
    void begin(int = 0) {}
    bool commit() { return true; }
    uint8_t read(int k) { return data_[k & 4095]; }
    void write(int k, uint8_t value) { data_[k & 4095] = value; }
    void update(int k, uint8_t value) { write(k, value); }
    int length() { return 1024; }
    uint8_t &operator[](int k) { return data_[k & 4095]; }
    template <class T> T &get(int k, T &out) { memcpy(&out, data_ + (k & 4095), sizeof(T)); return out; }
    template <class T> const T &put(int k, const T &in) { memcpy(data_ + (k & 4095), &in, sizeof(T)); return in; }

private:
    uint8_t data_[4096 + 64] = {};
};
extern EEPROMClass EEPROM;
