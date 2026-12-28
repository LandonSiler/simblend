// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "Arduino.h"
// The pulses that a servo motor listens to: 0.544 to 2.4 thousandths of a second, 50 times in each second
class Servo {
public:
    uint8_t attach(int pin, int low = 544, int high = 2400);
    void detach();
    void write(int angle);
    void writeMicroseconds(int us);
    int read() { return (us_ - low_) * 180 / (high_ - low_); }
    int readMicroseconds() { return us_; }
    bool attached() { return pin_ >= 0; }

private:
    int pin_ = -1, low_ = 544, high_ = 2400, us_ = 1500;
};
