// SPDX-License-Identifier: GPL-3.0-or-later
// The Arduino functions for a simulated board. Time is counted and not measured: it goes on with delay(), and a
// little with every pin that is used. SimBlend Controller compiles this together with a sketch.
#pragma once
#include <ctype.h>
#include <math.h>
#include <stdarg.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef uint8_t byte;
typedef bool boolean;
typedef uint16_t word;

#define HIGH 0x1
#define LOW 0x0
#define INPUT 0x0
#define OUTPUT 0x1
#define INPUT_PULLUP 0x2
#define INPUT_PULLDOWN 0x3
#define CHANGE 1
#define FALLING 2
#define RISING 3
#define LSBFIRST 0
#define MSBFIRST 1
#define DEFAULT 1
#define EXTERNAL 0
#define INTERNAL 3
#define DEC 10
#define HEX 16
#define OCT 8
#define BIN 2
#define PI 3.1415926535897932384626433832795
#define HALF_PI 1.5707963267948966192313216916398
#define TWO_PI 6.283185307179586476925286766559
#define DEG_TO_RAD 0.017453292519943295769236907684886
#define RAD_TO_DEG 57.295779513082320876798154814105
#define PROGMEM
#define PGM_P const char *
#define PSTR(s) (s)
#define IRAM_ATTR
#define ICACHE_RAM_ATTR
#define pgm_read_byte(p) (*(const uint8_t *)(p))
#define pgm_read_word(p) (*(const uint16_t *)(p))
#define pgm_read_dword(p) (*(const uint32_t *)(p))
#define pgm_read_float(p) (*(const float *)(p))
#define pgm_read_ptr(p) (*(const void *const *)(p))
#define strcpy_P strcpy
#define strlen_P strlen
#define sprintf_P sprintf

#define constrain(x, low, high) ((x) < (low) ? (low) : ((x) > (high) ? (high) : (x)))
#define sq(x) ((x) * (x))
#undef abs
#undef round
#define abs(x) ((x) > 0 ? (x) : -(x))
#define round(x) ((x) >= 0 ? (long)((x) + 0.5) : (long)((x)-0.5))
#define radians(deg) ((deg)*DEG_TO_RAD)
#define degrees(rad) ((rad)*RAD_TO_DEG)
#define lowByte(w) ((uint8_t)((w)&0xff))
#define highByte(w) ((uint8_t)((w) >> 8))
#define bitRead(value, bit) (((value) >> (bit)) & 0x01)
#define bitSet(value, bit) ((value) |= (1UL << (bit)))
#define bitClear(value, bit) ((value) &= ~(1UL << (bit)))
#define bitToggle(value, bit) ((value) ^= (1UL << (bit)))
#define bitWrite(value, bit, bitvalue) ((bitvalue) ? bitSet(value, bit) : bitClear(value, bit))
#define bit(b) (1UL << (b))
#define F(text) (reinterpret_cast<const __FlashStringHelper *>(text))
class __FlashStringHelper;

template <class A, class B> auto min(A a, B b) -> decltype(a < b ? a : b) { return a < b ? a : b; }
template <class A, class B> auto max(A a, B b) -> decltype(a > b ? a : b) { return a > b ? a : b; }

void pinMode(int pin, int mode);
void digitalWrite(int pin, int value);
int digitalRead(int pin);
int analogRead(int pin);
void analogWrite(int pin, int value);
void analogReference(int mode);
void analogReadResolution(int bits);
void analogWriteResolution(int bits);
unsigned long millis();
unsigned long micros();
void delay(unsigned long ms);
void delayMicroseconds(unsigned int us);
void yield();
void tone(int pin, unsigned int hertz, unsigned long ms = 0);
void noTone(int pin);
unsigned long pulseIn(int pin, int level, unsigned long timeout = 1000000UL);
unsigned long pulseInLong(int pin, int level, unsigned long timeout = 1000000UL);
void shiftOut(int data, int clock, int order, uint8_t value);
uint8_t shiftIn(int data, int clock, int order);
void attachInterrupt(int number, void (*handler)(), int mode);
void detachInterrupt(int number);
int digitalPinToInterrupt(int pin);
void interrupts();
void noInterrupts();
#define sei() interrupts()
#define cli() noInterrupts()
long random(long high);
long random(long low, long high);
void randomSeed(unsigned long seed);
long map(long x, long in_low, long in_high, long out_low, long out_high);
inline uint16_t makeWord(uint8_t high, uint8_t low) { return (uint16_t)(high << 8 | low); }
inline bool isAlpha(int c) { return isalpha(c); }
inline bool isDigit(int c) { return isdigit(c); }
inline bool isAlphaNumeric(int c) { return isalnum(c); }
inline bool isSpace(int c) { return isspace(c); }
inline bool isWhitespace(int c) { return c == ' ' || c == '\t'; }
inline bool isUpperCase(int c) { return isupper(c); }
inline bool isLowerCase(int c) { return islower(c); }
inline bool isPunct(int c) { return ispunct(c); }
char *itoa(int value, char *text, int base);
char *ltoa(long value, char *text, int base);
char *utoa(unsigned value, char *text, int base);
char *dtostrf(double value, signed char width, unsigned char digits, char *text);

// ---- String

class String {
public:
    String(const char *text = "");
    String(const String &other);
    String(const __FlashStringHelper *text);
    explicit String(char c);
    explicit String(unsigned char value, unsigned char base = 10);
    explicit String(int value, unsigned char base = 10);
    explicit String(unsigned int value, unsigned char base = 10);
    explicit String(long value, unsigned char base = 10);
    explicit String(unsigned long value, unsigned char base = 10);
    explicit String(float value, unsigned char digits = 2);
    explicit String(double value, unsigned char digits = 2);
    ~String() { free(text_); }
    String &operator=(const String &other);
    String &operator=(const char *text);
    unsigned int length() const { return length_; }
    const char *c_str() const { return text_ ? text_ : ""; }
    bool reserve(unsigned int) { return true; }
    bool concat(const char *text, unsigned int count);
    bool concat(const String &other) { return concat(other.c_str(), other.length_); }
    template <class T> String &operator+=(const T &value) { concat(String(value)); return *this; }
    explicit operator bool() const { return text_ != nullptr; }
    bool equals(const String &other) const { return strcmp(c_str(), other.c_str()) == 0; }
    bool equalsIgnoreCase(const String &other) const;
    int compareTo(const String &other) const { return strcmp(c_str(), other.c_str()); }
    bool operator==(const String &other) const { return equals(other); }
    bool operator==(const char *other) const { return strcmp(c_str(), other) == 0; }
    bool operator!=(const String &other) const { return !equals(other); }
    bool operator!=(const char *other) const { return strcmp(c_str(), other) != 0; }
    bool operator<(const String &other) const { return compareTo(other) < 0; }
    bool operator>(const String &other) const { return compareTo(other) > 0; }
    bool startsWith(const String &other) const { return strncmp(c_str(), other.c_str(), other.length_) == 0; }
    bool endsWith(const String &other) const;
    char charAt(unsigned int k) const { return k < length_ ? text_[k] : 0; }
    void setCharAt(unsigned int k, char c) { if (k < length_) text_[k] = c; }
    char operator[](unsigned int k) const { return charAt(k); }
    char &operator[](unsigned int k);
    int indexOf(char c, unsigned int from = 0) const;
    int indexOf(const String &other, unsigned int from = 0) const;
    int lastIndexOf(char c) const;
    String substring(unsigned int from) const { return substring(from, length_); }
    String substring(unsigned int from, unsigned int to) const;
    void replace(const String &find, const String &with);
    void remove(unsigned int from, unsigned int count = 0xffffffff);
    void toLowerCase();
    void toUpperCase();
    void trim();
    long toInt() const { return atol(c_str()); }
    float toFloat() const { return (float)atof(c_str()); }
    double toDouble() const { return atof(c_str()); }
    void toCharArray(char *out, unsigned int size) const;

private:
    void number(unsigned long value, bool minus, int base);
    char *text_ = nullptr;
    unsigned int length_ = 0;
};
template <class T> String operator+(const String &a, const T &b) { String out(a); out += b; return out; }
inline String operator+(const char *a, const String &b) { String out(a); out += b; return out; }
inline String operator+(const __FlashStringHelper *a, const String &b) { String out(a); out += b; return out; }

// ---- Serial

class Print;
class Printable {
public:
    virtual size_t printTo(Print &p) const = 0;
};
class Print {
public:
    virtual size_t write(uint8_t c) = 0;
    size_t write(const char *text) { return write((const uint8_t *)text, strlen(text)); }
    virtual size_t write(const uint8_t *data, size_t count);
    size_t print(const String &text) { return write((const uint8_t *)text.c_str(), text.length()); }
    size_t print(const char *text) { return write(text); }
    size_t print(const __FlashStringHelper *text) { return write((const char *)text); }
    size_t print(char c) { return write((uint8_t)c); }
    size_t print(unsigned char value, int base = DEC) { return print((unsigned long)value, base); }
    size_t print(int value, int base = DEC) { return print((long)value, base); }
    size_t print(unsigned int value, int base = DEC) { return print((unsigned long)value, base); }
    size_t print(long value, int base = DEC);
    size_t print(unsigned long value, int base = DEC);
    size_t print(long long value, int base = DEC) { return print((long)value, base); }
    size_t print(unsigned long long value, int base = DEC) { return print((unsigned long)value, base); }
    size_t print(double value, int digits = 2);
    size_t print(const Printable &thing) { return thing.printTo(*this); }
    size_t println() { return write((const uint8_t *)"\r\n", 2); }
    template <class T> size_t println(const T &value) { size_t n = print(value); return n + println(); }
    template <class T> size_t println(const T &value, int more) { size_t n = print(value, more); return n + println(); }
    size_t printf(const char *form, ...);
};
class Stream : public Print {
public:
    virtual int available() { return 0; }
    virtual int read() { return -1; }
    virtual int peek() { return -1; }
    virtual void flush() {}
    void setTimeout(unsigned long ms) { patience_ = ms; }
    String readString();
    String readStringUntil(char end);
    long parseInt();
    float parseFloat();
    bool find(const char *text);
    size_t readBytes(char *into, size_t size);
    size_t readBytes(uint8_t *into, size_t size) { return readBytes((char *)into, size); }
    size_t readBytesUntil(char end, char *into, size_t size);

protected:
    int next(bool take = true);     // waits up to the timeout, then gives -1
    unsigned long patience_ = 1000;
};
class HardwareSerial : public Stream {
public:
    using Print::write;
    void begin(unsigned long, int = 0, int = -1, int = -1) {}
    void end() {}
    int available() override;
    int read() override;
    int peek() override;
    int availableForWrite() { return 63; }
    size_t write(uint8_t c) override;
    operator bool() const { return true; }
};
extern HardwareSerial Serial, Serial1, Serial2, Serial3;

// ---- the pins by their print. The add-on defines which board it is
#if defined(FLOW_UNO) || defined(FLOW_NANO)
enum { A0 = 14, A1, A2, A3, A4, A5, A6, A7, SDA = 18, SCL = 19, SS = 10, MOSI, MISO, SCK, LED_BUILTIN = 13 };
#define NUM_DIGITAL_PINS 20
#elif defined(FLOW_MEGA)
enum { A0 = 54, A1, A2, A3, A4, A5, A6, A7, A8, A9, A10, A11, A12, A13, A14, A15, SDA = 20, SCL = 21, MISO = 50, MOSI, SCK, SS,
       LED_BUILTIN = 13 };
#define NUM_DIGITAL_PINS 70
#elif defined(FLOW_ESP8266)
enum { D0 = 16, D1 = 5, D2 = 4, D3 = 0, D4 = 2, D5 = 14, D6 = 12, D7 = 13, D8 = 15, RX = 3, TX = 1, A0 = 17, LED_BUILTIN = 2,
       SDA = 4, SCL = 5 };
#define ESP8266 1
#elif defined(FLOW_C3)
enum { A0 = 0, A1, A2, A3, A4, A5, SDA = 8, SCL = 9, LED_BUILTIN = 8 };
#define ESP32 1
#else
enum { A0 = 36, A3 = 39, A4 = 32, A5 = 33, A6 = 34, A7 = 35, A10 = 4, A11 = 0, A12 = 2, A13 = 15, A14 = 13, A15 = 12, A16 = 14, A17 = 27,
       A18 = 25, A19 = 26, SDA = 21, SCL = 22, SS = 5, MOSI = 23, MISO = 19, SCK = 18, LED_BUILTIN = 2 };
#define ESP32 1
#endif

#ifdef ESP32
double ledcSetup(int channel, double hertz, int bits);
void ledcAttachPin(int pin, int channel);
bool ledcAttach(int pin, unsigned hertz, int bits);
void ledcWrite(int channel_or_pin, unsigned value);
double ledcWriteTone(int channel_or_pin, double hertz);
void ledcDetachPin(int pin);
int analogReadMilliVolts(int pin);
#endif

void setup();
void loop();
