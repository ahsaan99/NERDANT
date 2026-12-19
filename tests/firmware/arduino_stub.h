// Minimal stand-in for the Arduino API so the real sketch can run on a PC.
// There is deliberately NO Serial1: the sketch must use USB Serial only.
#include <cstdio>
#include <cstdlib>
#define A0 0
#define F(x) x
static unsigned long fake_ms = 0;
inline unsigned long millis() { return fake_ms; }
inline void delay(unsigned long ms) { fake_ms += ms; }
#ifdef STUB_ANALOG
inline int analogRead(int) { return STUB_ANALOG; }  // a fixed value, to test fault handling
#else
inline int analogRead(int) { static int n = 0; return 300 + (n++ % 40); }
#endif
struct FakeSerial {
  const char* tag;
  void begin(unsigned long baud) { if (baud != 115200UL) { std::fprintf(stderr, "unexpected baud %lu\n", baud); std::exit(3); } }
  void println(const char* s) { std::printf("%s %s\n", tag, s); }
};
static FakeSerial Serial{"USB"};
