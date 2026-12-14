// Minimal stand-in for the Arduino API so the real sketch can run on a PC.
#include <cstdio>
#include <cstdlib>
#define A0 0
#define F(x) x
static unsigned long fake_ms = 0;
inline unsigned long millis() { return fake_ms; }
inline void delay(unsigned long ms) { fake_ms += ms; }
inline int analogRead(int) { static int n = 0; return 300 + (n++ % 40); }
struct FakeSerial {
  const char* tag;
  void begin(unsigned long) {}
  void println(const char* s) { std::printf("%s %s\n", tag, s); }
};
static FakeSerial Serial{"USB"};
static FakeSerial Serial1{"BT"};
