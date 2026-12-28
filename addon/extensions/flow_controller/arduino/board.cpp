// SPDX-License-Identifier: GPL-3.0-or-later
// The other side of Arduino.h: it runs a sketch in step with the simulation. micropython/_board.py describes how the
// two talk with each other.
#include "Arduino.h"
#include "EEPROM.h"
#include "Servo.h"
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#define dup _dup
#define dup2 _dup2
#define fdopen _fdopen
#define NOWHERE "NUL"
#else
#include <unistd.h>
#define NOWHERE "/dev/null"
#endif

typedef int64_t Time;       // microseconds
enum { MOST_PINS = 128, MOST_CALLS = 400000 };

struct State {
    bool there, linked, linked_before;
    char caps[8];
    int mode, level, read, trigger;
    double volts, duty, high;       // duty is below 0 without PWM
    Time at;
    int turns;
    void (*handler)();
    Time quiet;         // when a tone ends, or 0
};
static State pins[MOST_PINS];
static int order[MOST_PINS], count = 0;
static Time now = 0, until = 0, since = 0;
static double logic = 5.0;
static bool avr = false, first = true, quiet = false, busy = false, told_fast = false;
static long calls = 0;
static int read_bits = 10, write_bits = 8;
static FILE *ask, *out;
static char *said = nullptr;
static size_t said_size = 0, said_room = 0;
static char notes[2000] = "";
static char typed[8192];            // what the user has sent to Serial and the program has not read yet
static int typed_size = 0, typed_at = 0;
static bool hungry = false;         // the program looked for text and there was none

static void keep(const char *text, size_t size) {
    if (said_size + size > 60000) return;
    if (said_size + size + 1 > said_room) {
        said_room = (said_size + size + 1) * 2;
        said = (char *)realloc(said, said_room);
    }
    memcpy(said + said_size, text, size);
    said_size += size;
}

static void quote(const char *text, size_t size) {
    fputc('"', out);
    for (size_t k = 0; k < size; k++) {
        unsigned char c = (unsigned char)text[k];
        if (c == '"' || c == '\\') fprintf(out, "\\%c", c);
        else if (c < 32 || c > 126) fprintf(out, "\\u%04x", c);
        else fputc(c, out);
    }
    fputc('"', out);
}

static void note(const char *text) {
    if (strstr(notes, text) || strlen(notes) + strlen(text) + 2 > sizeof notes) return;
    strcat(notes, text);
    strcat(notes, "\n");
}

static double level(const State &p) { return p.duty >= 0 ? p.duty : p.level; }

static void tally(State &p) {
    Time from = p.at > since ? p.at : since;
    p.high += level(p) * (double)(now - from);
    p.at = now;
}

static void put(State &p, int value, double duty) {
    tally(p);
    double old = level(p);
    p.level = value;
    p.duty = duty;
    if (level(p) != old && (old == 0 || old == 1) && (level(p) == 0 || level(p) == 1)) p.turns++;
}

static void look(State &p) {
    int old = p.read;
    if (!p.linked) p.read = p.mode == INPUT_PULLUP || (avr && p.mode == INPUT && p.level);
    else if (p.volts > 0.6 * logic) p.read = 1;
    else if (p.volts < 0.3 * logic) p.read = 0;
    if (p.handler && p.read != old && (p.trigger == CHANGE || p.trigger == (p.read ? RISING : FALLING)) && !quiet && !busy) {
        busy = true;
        p.handler();
        busy = false;
    }
}

static void answer() {
    double span = now > since ? (double)(now - since) : 1.0;
    static size_t noted = 0;
    fputs("{\"p\": [", out);
    bool comma = false;
    for (int k = 0; k < count; k++) {
        State &p = pins[order[k]];
        if (p.mode < 0) continue;
        tally(p);
        double share = p.turns < 2 ? level(p) : p.high / span;
        share = share < 0 ? 0 : share > 1 ? 1 : share;
        const char *how = p.mode == OUTPUT || p.duty >= 0 ? "OUT" : p.mode == INPUT_PULLUP || (avr && p.level) ? "UP" : "IN";
        fprintf(out, "%s[%d, \"%s\", %.5g]", comma ? ", " : "", order[k], how, share);
        comma = true;
        p.high = 0;
        p.turns = 0;
    }
    fputs("], \"s\": ", out);
    quote(said ? said : "", said_size);
    said_size = 0;
    fputs(", \"n\": [", out);
    if (strlen(notes) > noted) {
        quote(notes + noted, strlen(notes) - noted - 1);
        noted = strlen(notes);
    }
    fputs(hungry ? "], \"w\": 1}\n" : "]}\n", out);
    hungry = false;
    fflush(out);
}

// Answer, then stand still until the simulation asks for more
static void wait_for_more() {
    if (!first) answer();
    first = false;
    static char line[32768];
    if (!fgets(line, sizeof line, ask)) _Exit(0);
    char *at = line;
    since = now;
    until = strtoll(at, &at, 10);
    calls = 0;
    for (int k = 0; k < count; k++) {
        State &p = pins[order[k]];
        while (*at == ' ') at++;
        p.linked = *at && *at != 'n' && *at != '\n';
        if (p.linked) p.volts = strtod(at, &at);
        else if (*at == 'n') at++;
    }
    if ((at = strchr(at, '>'))) {       // text for Serial, two digits for each byte
        memmove(typed, typed + typed_at, typed_size -= typed_at);
        typed_at = 0;
        unsigned byte;
        for (at++; typed_size < (int)sizeof typed && sscanf(at, "%2x", &byte) == 1; at += 2) typed[typed_size++] = (char)byte;
    }
    for (int k = 0; k < count; k++) look(pins[order[k]]);
}

static void silence(Time end) {
    for (int k = 0; k < count; k++) {
        State &p = pins[order[k]];
        if (p.quiet && p.quiet <= end) {
            p.quiet = 0;
            put(p, 0, -1);
        }
    }
}

static void pass(Time us) {
    if (++calls > MOST_CALLS) {
        if (!told_fast) note("The program uses its pins more often than fits into one step, so its clock jumps ahead. A lower Seconds per "
                             "Second, or a delay in the loop, helps");
        told_fast = true;
        if (now + us < until) us = until - now;
        calls = 0;
    }
    Time end = now + us;
    while (end >= until) {
        if (until > now) now = until;
        silence(now);
        wait_for_more();
    }
    now = end;
}

static State &pin_of(int n) {
    static State none;
    if (n >= 0 && n < MOST_PINS && pins[n].there) return pins[n];
    char text[90];
    snprintf(text, sizeof text, "This board has no pin %d", n);
    note(text);
    none.mode = -1;
    none.duty = -1;
    return none;
}

static bool can(const State &p, char cap) { return strchr(p.caps, cap) != nullptr; }

void pinMode(int n, int mode) {
    State &p = pin_of(n);
    if (!p.there) return;
    tally(p);
    p.mode = mode == INPUT_PULLDOWN ? INPUT : mode;
    if (avr && mode == INPUT_PULLUP) p.level = 1;
    if (avr && mode == INPUT) p.level = 0;
    p.duty = -1;
    look(p);
    pass(4);
}

void digitalWrite(int n, int value) {
    State &p = pin_of(n);
    if (p.there) {
        if (p.mode < 0) p.mode = INPUT;
        if (p.mode != OUTPUT && value) {
            char text[160];
            snprintf(text, sizeof text, "Pin %d is written without pinMode(%d, OUTPUT)%s", n, n,
                     avr ? ", which only turns on its weak pull-up" : ", which does nothing");
            note(text);
        }
        p.quiet = 0;
        put(p, value ? 1 : 0, -1);
    }
    pass(4);
}

int digitalRead(int n) {
    State &p = pin_of(n);
    if (p.there && p.mode < 0) p.mode = INPUT;
    pass(4);
    if (p.mode == OUTPUT) return p.duty >= 0 ? p.duty > 0.5 : p.level;
    look(p);
    return p.read;
}

static int analog(int n) {
#if defined(FLOW_UNO) || defined(FLOW_NANO) || defined(FLOW_MEGA)
    if (n >= 0 && n < 16 && n + A0 < MOST_PINS && pins[n + A0].there && n < A0) return n + A0;      // analogRead(0) is A0
#elif defined(FLOW_ESP8266)
    if (n == 0) return A0;
#endif
    return n;
}

int analogRead(int n) {
    n = analog(n);
    State &p = pin_of(n);
    if (p.there && p.mode < 0) p.mode = INPUT;
    pass(avr ? 112 : 50);
    if (!p.there) return 0;
    if (!can(p, 'A')) {
        char text[90];
        snprintf(text, sizeof text, "Pin %d can't measure volts", n);
        note(text);
        return 0;
    }
    double share = p.linked ? p.volts / logic : 0;
    share = share < 0 ? 0 : share > 1 ? 1 : share;
    return (int)(share * ((1 << read_bits) - 1) + 0.5);
}

int analogReadMilliVolts(int n) { return (int)(analogRead(n) * logic * 1000 / ((1 << read_bits) - 1)); }

void analogWrite(int n, int value) {
    State &p = pin_of(n);
    if (p.there) {
        double share = (double)value / ((1 << write_bits) - 1);
        share = share < 0 ? 0 : share > 1 ? 1 : share;
        p.mode = OUTPUT;
        if (can(p, 'P')) put(p, share >= 0.5, share);
        else {
            put(p, value >= 128, -1);
            if (share > 0 && share < 1) {
                char text[100];
                snprintf(text, sizeof text, "Pin %d has no PWM, so analogWrite only turns it on or off", n);
                note(text);
            }
        }
    }
    pass(6);
}

void analogReference(int) {}
void analogReadResolution(int bits) { read_bits = bits; }
void analogWriteResolution(int bits) { write_bits = bits; }
// A board counts in 32 bits, also where the computer has more
unsigned long millis() { pass(1); return (uint32_t)(now / 1000); }
unsigned long micros() { pass(1); return (uint32_t)now; }
void delay(unsigned long ms) { pass((Time)ms * 1000); }
void delayMicroseconds(unsigned int us) { pass(us); }
void yield() { pass(1); }

void tone(int n, unsigned int hertz, unsigned long ms) {
    State &p = pin_of(n);
    if (p.there) {
        p.mode = OUTPUT;
        put(p, 0, hertz ? 0.5 : -1);
        p.quiet = ms ? now + (Time)ms * 1000 : 0;
    }
    pass(6);
}

void noTone(int n) {
    State &p = pin_of(n);
    if (p.there) {
        p.quiet = 0;
        put(p, 0, -1);
    }
    pass(4);
}

unsigned long pulseIn(int n, int, unsigned long timeout) {
    pin_of(n);
    note("pulseIn finds no pulses here, because the sensors of the simulation give a steady voltage. Use analogRead");
    pass((Time)timeout);
    return 0;
}
unsigned long pulseInLong(int n, int level, unsigned long timeout) { return pulseIn(n, level, timeout); }

void shiftOut(int data, int clock, int order, uint8_t value) {
    for (int k = 0; k < 8; k++) {
        digitalWrite(data, order == LSBFIRST ? value >> k & 1 : value >> (7 - k) & 1);
        digitalWrite(clock, HIGH);
        digitalWrite(clock, LOW);
    }
}

uint8_t shiftIn(int data, int clock, int order) {
    uint8_t value = 0;
    for (int k = 0; k < 8; k++) {
        digitalWrite(clock, HIGH);
        value |= (uint8_t)(digitalRead(data) << (order == LSBFIRST ? k : 7 - k));
        digitalWrite(clock, LOW);
    }
    return value;
}

int digitalPinToInterrupt(int n) {
#if defined(FLOW_UNO) || defined(FLOW_NANO)
    return n == 2 ? 0 : n == 3 ? 1 : -1;
#elif defined(FLOW_MEGA)
    return n == 2 ? 0 : n == 3 ? 1 : n >= 18 && n <= 21 ? 23 - n : -1;
#else
    return n;
#endif
}

static int wakes(int number) {
#if defined(FLOW_UNO) || defined(FLOW_NANO)
    return number == 0 ? 2 : number == 1 ? 3 : -1;
#elif defined(FLOW_MEGA)
    return number == 0 ? 2 : number == 1 ? 3 : number >= 2 && number <= 5 ? 23 - number : -1;
#else
    return number;
#endif
}

void attachInterrupt(int number, void (*handler)(), int mode) {
    int n = wakes(number);
    if (n < 0) {
        note("attachInterrupt got a pin that can't wake the program. Use digitalPinToInterrupt with pin 2 or 3");
        return;
    }
    State &p = pin_of(n);
    p.handler = handler;
    p.trigger = mode;
}
void detachInterrupt(int number) {
    int n = wakes(number);
    if (n >= 0) pin_of(n).handler = nullptr;
}
void interrupts() { quiet = false; }
void noInterrupts() { quiet = true; }

static uint32_t seed = 1;
long random(long high) {
    if (high <= 0) return 0;
    seed = seed * 1103515245u + 12345u;
    uint32_t a = seed >> 16;
    seed = seed * 1103515245u + 12345u;
    return (long)((a << 15 ^ seed >> 16) % (uint32_t)high);
}
long random(long low, long high) { return low >= high ? low : low + random(high - low); }
void randomSeed(unsigned long value) { if (value) seed = (uint32_t)value; }
long map(long x, long a, long b, long c, long d) { return b == a ? c : (x - a) * (d - c) / (b - a) + c; }

static char *digits(unsigned long value, bool minus, char *text, int base) {
    char back[70];
    int size = 0, k = 0;
    do {
        int d = (int)(value % (unsigned long)base);
        back[size++] = (char)(d < 10 ? '0' + d : 'a' + d - 10);
        value /= (unsigned long)base;
    } while (value);
    if (minus) text[k++] = '-';
    while (size) text[k++] = back[--size];
    text[k] = 0;
    return text;
}
char *ltoa(long value, char *text, int base) {
    bool minus = value < 0 && base == 10;
    return digits(minus ? 0UL - (unsigned long)value : base == 10 ? (unsigned long)value : (unsigned long)(uint32_t)value, minus, text, base);
}
#ifndef _WIN32
char *itoa(int value, char *text, int base) { return ltoa(value, text, base); }
char *utoa(unsigned value, char *text, int base) { return digits(value, false, text, base); }
#endif
char *dtostrf(double value, signed char width, unsigned char digits_, char *text) {
    sprintf(text, "%*.*f", width, digits_, value);
    return text;
}

// ---- ESP32 PWM

#ifdef ESP32
static int channel_pin[64], channel_bits[64];
static double channel_share[64];
double ledcSetup(int channel, double hertz, int bits) {
    if (channel >= 0 && channel < 16) channel_bits[channel] = bits;
    return hertz;
}
static void ledc(int n, double share) {
    State &p = pin_of(n);
    if (!p.there) return;
    p.mode = OUTPUT;
    put(p, share >= 0.5, share < 0 ? 0 : share > 1 ? 1 : share);
}
void ledcAttachPin(int pin, int channel) {
    if (channel < 0 || channel >= 16) return;
    channel_pin[channel] = pin + 1;
    ledc(pin, channel_share[channel]);
}
bool ledcAttach(int pin, unsigned, int bits) {
    if (pin < 0 || pin > 47) return false;
    channel_pin[16 + pin] = pin + 1;
    channel_bits[16 + pin] = bits;
    ledc(pin, 0);
    return true;
}
void ledcWrite(int which, unsigned value) {
    // The newer calls name the pin and the older ones a channel
    int k = which >= 0 && which < 48 && channel_pin[16 + which] ? 16 + which : which;
    if (k >= 0 && k < 64 && channel_bits[k]) {
        channel_share[k] = (double)value / ((1 << channel_bits[k]) - 1);
        if (channel_pin[k]) ledc(channel_pin[k] - 1, channel_share[k]);
    } else note("ledcWrite came before ledcAttach");
    pass(4);
}
double ledcWriteTone(int which, double hertz) {
    int k = which >= 0 && which < 48 && channel_pin[16 + which] ? 16 + which : which;
    if (k >= 0 && k < 64 && channel_pin[k]) ledc(channel_pin[k] - 1, hertz > 0 ? 0.5 : 0);
    return hertz;
}
void ledcDetachPin(int pin) { noTone(pin); }
#endif

// ---- Servo and memory

EEPROMClass EEPROM;
uint8_t Servo::attach(int pin, int low, int high) {
    pin_ = pin;
    low_ = low;
    high_ = high;
    writeMicroseconds(us_);
    return 1;
}
void Servo::detach() {
    if (pin_ >= 0) noTone(pin_);
    pin_ = -1;
}
void Servo::write(int angle) {
    if (angle >= 200) return writeMicroseconds(angle);      // the library reads large values as microseconds
    angle = angle < 0 ? 0 : angle > 180 ? 180 : angle;
    writeMicroseconds(low_ + (high_ - low_) * angle / 180);
}
void Servo::writeMicroseconds(int us) {
    us_ = us < low_ ? low_ : us > high_ ? high_ : us;
    if (pin_ < 0) return;
    State &p = pin_of(pin_);
    if (p.there) {
        p.mode = OUTPUT;
        put(p, 0, us_ / 20000.0);
    }
    pass(4);
}

// ---- text

HardwareSerial Serial, Serial1, Serial2, Serial3;
size_t Print::write(const uint8_t *data, size_t size) {
    for (size_t k = 0; k < size; k++) write(data[k]);
    return size;
}
size_t HardwareSerial::write(uint8_t c) {
    char text = (char)c;
    if (this == &Serial && c != '\r') keep(&text, 1);
    pass(2);
    return 1;
}
int HardwareSerial::available() {
    pass(2);
    int left = this == &Serial ? typed_size - typed_at : 0;
    if (!left && this == &Serial) hungry = true;
    return left;
}
int HardwareSerial::peek() { return available() ? (unsigned char)typed[typed_at] : -1; }
int HardwareSerial::read() { return available() ? (unsigned char)typed[typed_at++] : -1; }
int Stream::next(bool take) {
    Time end = now + (Time)patience_ * 1000;
    while (!available()) {
        if (now >= end) return -1;
        pass(500);
    }
    return take ? read() : peek();
}
String Stream::readString() {
    String text;
    for (int c; (c = next()) >= 0;) text += (char)c;
    return text;
}
String Stream::readStringUntil(char end) {
    String text;
    for (int c; (c = next()) >= 0 && c != end;) text += (char)c;
    return text;
}
size_t Stream::readBytesUntil(char end, char *into, size_t size) {
    size_t k = 0;
    for (int c; k < size && (c = next()) >= 0 && c != end;) into[k++] = (char)c;
    return k;
}
size_t Stream::readBytes(char *into, size_t size) {
    size_t k = 0;
    for (int c; k < size && (c = next()) >= 0;) into[k++] = (char)c;
    return k;
}
static double number(Stream &from, int (*next)(Stream &), bool dot) {
    char text[40];
    int k = 0, c = next(from);
    while (c >= 0 && !isdigit(c) && c != '-') { from.read(); c = next(from); }
    while (c >= 0 && (isdigit(c) || (c == '-' && !k) || (c == '.' && !dot))) {
        dot |= c == '.';
        if (k < 39) text[k++] = (char)c;
        from.read();
        c = next(from);
    }
    text[k] = 0;
    return atof(text);
}
struct Reader : Stream {
    static int look(Stream &from) { return ((Reader &)from).next(false); }
};
float Stream::parseFloat() { return (float)number(*this, Reader::look, false); }
long Stream::parseInt() { return (long)number(*this, Reader::look, true); }
bool Stream::find(const char *text) {
    size_t at = 0;
    for (int c; text[at] && (c = next()) >= 0;) at = c == text[at] ? at + 1 : c == text[0] ? 1 : 0;
    return !text[at];
}
static void upper(char *text) { for (; *text; text++) *text = (char)toupper(*text); }
size_t Print::print(long value, int base) {
    char text[70];
    upper(ltoa(value, text, base < 2 ? 10 : base));
    return write(text);
}
size_t Print::print(unsigned long value, int base) {
    char text[70];
    digits(value, false, text, base < 2 ? 10 : base);
    upper(text);
    return write(text);
}
size_t Print::print(double value, int digits_) {
    char text[400];
    if (isnan(value)) return write("nan");
    if (isinf(value)) return write("inf");
    snprintf(text, sizeof text, "%.*f", digits_, value);
    return write(text);
}
size_t Print::printf(const char *form, ...) {
    char text[1024];
    va_list more;
    va_start(more, form);
    vsnprintf(text, sizeof text, form, more);
    va_end(more);
    return write(text);
}

bool String::concat(const char *text, unsigned int size) {
    char *room = (char *)malloc(length_ + size + 1);
    if (!room) return false;
    if (length_) memcpy(room, text_, length_);
    if (size) memcpy(room + length_, text, size);
    room[length_ + size] = 0;
    free(text_);
    text_ = room;
    length_ += size;
    return true;
}
String::String(const char *text) { concat(text ? text : "", text ? (unsigned)strlen(text) : 0); }
String::String(const __FlashStringHelper *text) : String((const char *)text) {}
String::String(const String &other) { concat(other); }
String::String(char c) { concat(&c, 1); }
void String::number(unsigned long value, bool minus, int base) {
    char text[70];
    digits(value, minus, text, base < 2 ? 10 : base);
    concat(text, (unsigned)strlen(text));
}
String::String(unsigned char value, unsigned char base) { number(value, false, base); }
String::String(unsigned int value, unsigned char base) { number(value, false, base); }
String::String(unsigned long value, unsigned char base) { number(value, false, base); }
String::String(int value, unsigned char base) : String((long)value, base) {}
String::String(long value, unsigned char base) {
    char text[70];
    ltoa(value, text, base < 2 ? 10 : base);
    concat(text, (unsigned)strlen(text));
}
String::String(float value, unsigned char digits_) : String((double)value, digits_) {}
String::String(double value, unsigned char digits_) {
    char text[400];
    snprintf(text, sizeof text, "%.*f", digits_, value);
    concat(text, (unsigned)strlen(text));
}
String &String::operator=(const String &other) {
    if (this != &other) {
        free(text_);
        text_ = nullptr;
        length_ = 0;
        concat(other);
    }
    return *this;
}
String &String::operator=(const char *text) { return *this = String(text); }
bool String::equalsIgnoreCase(const String &other) const {
    if (length_ != other.length_) return false;
    for (unsigned k = 0; k < length_; k++)
        if (tolower((unsigned char)text_[k]) != tolower((unsigned char)other.text_[k])) return false;
    return true;
}
bool String::endsWith(const String &other) const {
    return length_ >= other.length_ && strcmp(c_str() + length_ - other.length_, other.c_str()) == 0;
}
char &String::operator[](unsigned int k) {
    static char none;
    none = 0;
    return k < length_ ? text_[k] : none;
}
int String::indexOf(char c, unsigned int from) const {
    for (unsigned k = from; k < length_; k++)
        if (text_[k] == c) return (int)k;
    return -1;
}
int String::indexOf(const String &other, unsigned int from) const {
    if (from > length_) return -1;
    const char *found = strstr(c_str() + from, other.c_str());
    return found ? (int)(found - c_str()) : -1;
}
int String::lastIndexOf(char c) const {
    for (int k = (int)length_ - 1; k >= 0; k--)
        if (text_[k] == c) return k;
    return -1;
}
String String::substring(unsigned int from, unsigned int to) const {
    if (from > to) { unsigned t = from; from = to; to = t; }
    if (to > length_) to = length_;
    String result;
    if (from < to) result.concat(text_ + from, to - from);
    return result;
}
void String::replace(const String &find, const String &with) {
    if (!find.length_) return;
    String result;
    const char *at = c_str(), *hit;
    while ((hit = strstr(at, find.c_str()))) {
        result.concat(at, (unsigned)(hit - at));
        result.concat(with);
        at = hit + find.length_;
    }
    result.concat(at, (unsigned)strlen(at));
    *this = result;
}
void String::remove(unsigned int from, unsigned int size) {
    if (from >= length_) return;
    if (size > length_ - from) size = length_ - from;
    memmove(text_ + from, text_ + from + size, length_ - from - size + 1);
    length_ -= size;
}
void String::toLowerCase() { for (unsigned k = 0; k < length_; k++) text_[k] = (char)tolower((unsigned char)text_[k]); }
void String::toUpperCase() { for (unsigned k = 0; k < length_; k++) text_[k] = (char)toupper((unsigned char)text_[k]); }
void String::trim() {
    unsigned a = 0, b = length_;
    while (a < b && isspace((unsigned char)text_[a])) a++;
    while (b > a && isspace((unsigned char)text_[b - 1])) b--;
    *this = substring(a, b);
}
void String::toCharArray(char *into, unsigned int size) const {
    if (!size) return;
    strncpy(into, c_str(), size - 1);
    into[size - 1] = 0;
}

void *operator new(size_t size) { return malloc(size ? size : 1); }
void *operator new[](size_t size) { return malloc(size ? size : 1); }
void operator delete(void *p) noexcept { free(p); }
void operator delete[](void *p) noexcept { free(p); }
void operator delete(void *p, size_t) noexcept { free(p); }
void operator delete[](void *p, size_t) noexcept { free(p); }
extern "C" void __cxa_pure_virtual() { abort(); }

// Called with the volts of the logic, whether it is an AVR, and "number:caps" for every pin
int main(int argc, char **argv) {
    ask = fdopen(dup(0), "r");
    out = fdopen(dup(1), "w");
    freopen(NOWHERE, "r", stdin);
    freopen(NOWHERE, "w", stdout);
#ifdef _WIN32
    _setmode(_fileno(out), _O_BINARY);
#endif
    logic = atof(argv[1]);
    avr = atoi(argv[2]) != 0;
#ifdef ESP32
    read_bits = 12;
#endif
    for (int k = 3; k < argc && count < MOST_PINS; k++) {
        int n = atoi(argv[k]);
        const char *caps = strchr(argv[k], ':');
        if (n < 0 || n >= MOST_PINS || pins[n].there) continue;
        State &p = pins[n];
        p.there = true;
        p.mode = -1;
        p.duty = -1;
        if (caps) strncpy(p.caps, caps + 1, sizeof p.caps - 1);
        order[count++] = n;
    }
    wait_for_more();
    setup();
    for (;;) {
        loop();
        pass(1);
    }
}
